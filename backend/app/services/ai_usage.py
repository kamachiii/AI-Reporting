"""Per physical AI call accounting. No provider billing API or secret storage."""
import asyncio
import json
import math
from contextvars import ContextVar
from datetime import UTC, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_CEILING
from typing import Any, NoReturn, cast
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.services.query_failure import failure

usage_context: ContextVar[Any] = ContextVar('ai_usage_context', default=None)
LOCAL_ZONE = timezone(timedelta(hours=7))
DEFAULT_MAX_OUTPUT_TOKENS = 4096
USD_QUOTA_PRECISION = Decimal('0.00000001')
RESERVATION_INPUT_MARGIN_TOKENS = 128


def local_day_bounds(now=None):
    now = now or datetime.now(UTC)
    start = now.astimezone(LOCAL_ZONE).replace(hour=0, minute=0, second=0, microsecond=0)
    return start.astimezone(UTC), (start + timedelta(days=1)).astimezone(UTC)


def normalize_usage(raw):
    model_dump = getattr(raw, 'model_dump', None)
    if callable(model_dump):
        raw = model_dump()
    if not isinstance(raw, dict):
        return None
    input_tokens = raw.get('prompt_tokens')
    output_tokens = raw.get('completion_tokens')
    if (type(input_tokens) is not int or input_tokens < 0
            or type(output_tokens) is not int or output_tokens < 0):
        return None
    measured_total = input_tokens + output_tokens
    total = raw.get('total_tokens', measured_total)
    if type(total) is not int or total < measured_total:
        return None
    return {'input': input_tokens, 'output': output_tokens, 'total': total}


def normalize_cached_input(raw, input_tokens):
    model_dump = getattr(raw, 'model_dump', None)
    if callable(model_dump):
        raw = model_dump()
    if not isinstance(raw, dict):
        return None
    details = raw.get('prompt_tokens_details')
    details_dump = getattr(details, 'model_dump', None)
    if callable(details_dump):
        details = details_dump()
    values = [v for v in [raw.get('cached_tokens'), details.get('cached_tokens') if isinstance(details,dict) else None] if v is not None]
    if not values or any(type(v) is not int or not 0 <= v <= input_tokens for v in values): return None
    return values[0] if len(set(values)) == 1 else None


# Anthropic menagih penulisan cache (TTL 5 menit) 1,25x tarif input.
CACHE_WRITE_INPUT_MULTIPLIER = Decimal('1.25')


def normalize_cache_write(raw, input_tokens, cached_input):
    """Token tulis-cache yang dilaporkan provider (hanya Anthropic), atau 0."""
    model_dump = getattr(raw, 'model_dump', None)
    if callable(model_dump):
        raw = model_dump()
    value = raw.get('cache_creation_tokens') if isinstance(raw, dict) else None
    if type(value) is not int or value <= 0:
        return 0
    if value > input_tokens - (cached_input or 0):
        return None
    return value


def cache_pricing_mode(tokens, pricing):
    cached=tokens.get('cached_input') if tokens else None
    if cached is None: return 'cache_unknown'
    if cached == 0: return 'no_cache'
    return 'discount' if pricing and pricing.get('cached_input_per_million') is not None else 'standard_input_fallback'


def _request_payload(payload):
    if hasattr(payload, 'model_dump'):
        return payload.model_dump(exclude={'metadata'})
    return payload


def estimate_tokens(payload):
    # Explicit fallback only. Character estimates are not provider measurements.
    return math.ceil(len(json.dumps(_request_payload(payload), ensure_ascii=False, default=str)) / 4)


def output_token_limit(request):
    value = request.get('max_tokens') if isinstance(request, dict) else getattr(request, 'max_tokens', None)
    if value is None:
        return DEFAULT_MAX_OUTPUT_TOKENS
    if type(value) is not int or value < 1:
        raise ValueError('max_tokens must be a positive integer')
    return min(value, DEFAULT_MAX_OUTPUT_TOKENS)


def cap_output_tokens(request):
    limit = output_token_limit(request)
    if isinstance(request, dict):
        return {**request, 'max_tokens': limit}
    model_copy = getattr(request, 'model_copy', None)
    if callable(model_copy):
        return model_copy(update={'max_tokens': limit})
    return request


def reservation_input_tokens(request):
    encoded = json.dumps(_request_payload(request), ensure_ascii=False, default=str).encode('utf-8')
    return len(encoded) + RESERVATION_INPUT_MARGIN_TOKENS


def _round_usd_up(value):
    return Decimal(str(value)).quantize(USD_QUOTA_PRECISION, rounding=ROUND_CEILING)


def manual_cost(tokens, pricing):
    if not tokens or not pricing or not pricing.get('currency'):
        return None
    try:
        rates = [Decimal(str(pricing[k])) for k in ('input_per_million', 'output_per_million')]
    except (KeyError, ValueError, ArithmeticError):
        return None
    if any(not rate.is_finite() or rate < 0 for rate in rates):
        return None
    cached = tokens.get('cached_input')
    cache_rate = pricing.get('cached_input_per_million')
    if cached is not None and cache_rate is not None:
        try: cache_rate = Decimal(str(cache_rate))
        except (ValueError, ArithmeticError): return None
        if not cache_rate.is_finite() or cache_rate < 0 or not 0 <= cached <= tokens['input']: return None
    else:
        cached, cache_rate = 0, rates[0]
    write = tokens.get('cache_write_input') or 0
    write_rate = rates[0]
    if write:
        explicit = pricing.get('cache_write_input_per_million')
        try:
            write_rate = Decimal(str(explicit)) if explicit is not None else rates[0] * CACHE_WRITE_INPUT_MULTIPLIER
        except (ValueError, ArithmeticError):
            return None
        if (type(write) is not int or not write_rate.is_finite() or write_rate < 0
                or not 0 <= write <= tokens['input'] - cached):
            return None
    fresh = tokens['input'] - cached - write
    return (fresh*rates[0] + cached*cache_rate + write*write_rate + tokens['output']*rates[1]) / Decimal(1000000)


def _raise_reservation_error(code, message) -> NoReturn:
    from app.services.chat_pipeline import KuotaTokenHabis

    error = KuotaTokenHabis(message)
    error.failure_info = failure(code, 'quota', 'application', sql_executed=False)
    raise error


async def _reserve_usage_call_on_connection(connection, call):
    from app.services.ai_entitlements import quota_usage, raise_if_quota_exhausted

    branch = call['branch_code']
    now = datetime.now(UTC)
    async with connection.transaction():
        settings = await connection.fetchrow('''
            SELECT branch_code, daily_token_quota, daily_cost_quota_usd,
                   monthly_cost_quota_usd, quota_period, quota_reset_time,
                   quota_timezone, quota_manual_reset_at
            FROM tenants WHERE branch_code=$1 FOR UPDATE
        ''', branch)
        if settings is None:
            _raise_reservation_error(
                'quota_configuration_unavailable',
                f'Konfigurasi kuota tenant {branch} tidak tersedia; panggilan AI dihentikan.')
        settings = cast(dict[str, Any], dict(settings))
        state = await quota_usage(connection, settings, now)
        raise_if_quota_exhausted(state, branch)

        token_cap = settings.get('daily_token_quota')
        token_cap_enabled = token_cap is not None and int(token_cap) > 0
        cycle_cap = settings.get('daily_cost_quota_usd')
        monthly_cap = settings.get('monthly_cost_quota_usd')
        cycle_cap_enabled = cycle_cap is not None
        monthly_cap_enabled = monthly_cap is not None
        cost_cap_enabled = cycle_cap_enabled or monthly_cap_enabled
        reserve_tokens = call['reservation_tokens']
        reserve_cost = None
        pricing = call['pricing']
        currency = str((pricing or {}).get('currency') or '').upper()

        if token_cap is not None and int(token_cap) > 0:
            remaining_tokens = state.get('tokens_remaining')
            if remaining_tokens is None:
                remaining_tokens = max(0, int(token_cap) - int(state.get('tokens_used') or 0))
            if reserve_tokens > int(remaining_tokens):
                _raise_reservation_error(
                    'token_quota_reservation_insufficient',
                    f'Sisa kuota token tenant {branch} tidak cukup untuk mengamankan panggilan AI ini.')

        if cost_cap_enabled:
            if ((cycle_cap_enabled and int(state.get('cycle_unknown_cost_calls') or 0) > 0)
                    or (monthly_cap_enabled and int(state.get('monthly_unknown_cost_calls') or 0) > 0)):
                _raise_reservation_error(
                    'usd_quota_unverifiable',
                    f'Kuota estimasi USD tenant {branch} belum dapat dipastikan karena ada pemakaian tanpa biaya USD yang diketahui.')
            reserve_cost = manual_cost(
                {'input': call['reservation_input_tokens'], 'output': call['max_output_tokens']},
                pricing)
            if currency != 'USD' or reserve_cost is None:
                _raise_reservation_error(
                    'usd_quota_pricing_unavailable',
                    f'Panggilan AI dihentikan karena harga USD model tenant {branch} belum dapat dipastikan.')
            reserve_cost = _round_usd_up(reserve_cost)
            if cycle_cap_enabled and reserve_cost > Decimal(str(state['cycle_cost_remaining_usd'])):
                _raise_reservation_error(
                    'usd_quota_reservation_insufficient',
                    f'Sisa anggaran estimasi USD tenant {branch} pada periode ini tidak cukup untuk panggilan AI.')
            if monthly_cap_enabled and reserve_cost > Decimal(str(state['monthly_cost_remaining_usd'])):
                _raise_reservation_error(
                    'monthly_usd_quota_reservation_insufficient',
                    f'Sisa anggaran estimasi USD bulanan tenant {branch} tidak cukup untuk panggilan AI.')

        charge_estimate = token_cap_enabled or cost_cap_enabled
        estimated_tokens = reserve_tokens if charge_estimate else call['estimated_tokens']
        await connection.execute('''
            INSERT INTO ai_usage_calls(
                id,request_id,user_id,branch_code,provider,model,
                estimated_tokens,pricing_snapshot,estimated_cost,currency)
            VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
        ''', call['id'], call['request_id'], call['user_id'], branch,
            call['provider'], call['model'], estimated_tokens,
            json.dumps(pricing) if pricing else None, reserve_cost,
            'USD' if cost_cap_enabled else (pricing or {}).get('currency'))
        call.update(
            estimated_tokens=estimated_tokens,
            reservation_tokens=reserve_tokens if charge_estimate else None,
            reservation_cost=reserve_cost,
            usd_quota_enforced=cost_cap_enabled,
            cost=reserve_cost,
        )


async def reserve_usage_call(pool, call):
    if hasattr(pool, 'acquire'):
        async with pool.acquire() as connection:
            await _reserve_usage_call_on_connection(connection, call)
        return
    if hasattr(pool, 'transaction'):
        await _reserve_usage_call_on_connection(pool, call)
        return
    raise RuntimeError('Atomic AI quota reservation requires a transactional core database connection')


async def daily_usage(pool, branch, user_id=None):
    from app.services.ai_entitlements import (
        load_entitlement_settings, quota_usage, quota_window, subscription_state,
    )

    def _zona_kuota(q):
        # Baris tenants boleh tidak ada (instalasi tanpa tenant): jangan
        # memanggil .get() pada None — dulu ini membuat /chat/usage 500.
        return (q.get('quota_timezone') if q else None) or 'Asia/Jakarta'

    quotas = await load_entitlement_settings(pool, branch)
    if quotas:
        quotas = dict(quotas)
        zone = quotas.get('quota_timezone') or 'Asia/Jakarta'
        period = quotas.get('quota_period') or 'daily'
        raw_reset_time = quotas.get('quota_reset_time')
        reset_time = raw_reset_time if isinstance(raw_reset_time, time) else time.fromisoformat(str(raw_reset_time or '00:00'))
        start, end = quota_window(datetime.now(UTC), period, reset_time, zone,
                                  quotas.get('quota_manual_reset_at'))
        caps_usage = await quota_usage(pool, quotas)
    else:
        start, end = local_day_bounds()
        quotas = await pool.fetchrow('''
            SELECT daily_token_quota, daily_cost_quota_usd
            FROM tenants WHERE branch_code=$1
        ''', branch)
        caps_usage = {}
    row = await pool.fetchrow('''
        SELECT COALESCE(SUM(total_tokens),0)::bigint AS reported_tokens,
               COALESCE(SUM(estimated_tokens) FILTER (WHERE total_tokens IS NULL),0)::bigint AS estimated_tokens,
               COUNT(*) FILTER (WHERE total_tokens IS NULL) AS unknown_calls,
               COALESCE(SUM(total_tokens) FILTER (WHERE user_id=$4),0)::bigint AS user_reported_tokens,
               COALESCE(SUM(estimated_tokens) FILTER (WHERE user_id=$4 AND total_tokens IS NULL),0)::bigint AS user_estimated_tokens,
               COALESCE(SUM(cached_input_tokens),0)::bigint AS cached_input_tokens,
               COALESCE(SUM(input_tokens-cached_input_tokens),0)::bigint AS fresh_input_tokens,
               COUNT(*) FILTER (WHERE cached_input_tokens IS NULL) AS cache_unknown_calls,
               COUNT(*) FILTER (WHERE cache_pricing_mode='standard_input_fallback') AS cache_fallback_calls,
               COUNT(*) FILTER (WHERE cache_pricing_mode='legacy') AS legacy_calls,
               COUNT(DISTINCT request_id) AS requests, COUNT(*) AS calls
        FROM ai_usage_calls WHERE branch_code=$1 AND created_at >= $2 AND created_at < $3
    ''', branch, start, end, user_id)
    values = dict(row)
    used = values['reported_tokens'] + values['estimated_tokens']
    costs = await pool.fetch('''
        SELECT currency, SUM(estimated_cost)::text AS estimated_cost, COUNT(*) AS calls,
               COUNT(*) FILTER (WHERE estimated_cost IS NULL) AS unpriced_calls
        FROM ai_usage_calls WHERE branch_code=$1 AND created_at >= $2 AND created_at < $3
        GROUP BY currency ORDER BY currency
    ''', branch, start, end)
    usd_cost = Decimal(caps_usage.get('cycle_cost_usd', '0'))
    usd_unknown_calls = caps_usage.get('cycle_unknown_cost_calls', 0)
    quota = quotas['daily_token_quota'] if quotas else None
    usd_quota = quotas['daily_cost_quota_usd'] if quotas else None
    usd_quota = Decimal(str(usd_quota)) if usd_quota is not None else None
    remaining_tokens = caps_usage.get('tokens_remaining')
    if not caps_usage:
        remaining_tokens = max(0, quota-used) if quota is not None and quota > 0 else None
    usd_remaining = caps_usage.get('cycle_cost_remaining_usd')
    if not caps_usage:
        usd_remaining = str(max(Decimal(0), usd_quota-usd_cost)) if usd_quota is not None else None
    subscription_ends_at = quotas.get('subscription_ends_at') if quotas else None
    grace_days = quotas.get('subscription_grace_days') if quotas else 0
    subscription_ends_iso = subscription_ends_at.isoformat() if isinstance(subscription_ends_at, datetime) else None
    grace_ends_iso = (subscription_ends_at + timedelta(days=int(grace_days))).isoformat() if isinstance(subscription_ends_at, datetime) and grace_days else None
    return {**values, 'branch_code': branch, 'quota': quota,
            'remaining_tokens': remaining_tokens,
            'quota_used_tokens': used, 'usage_complete': values['unknown_calls'] == 0,
            'daily_cost_quota_usd': str(usd_quota) if usd_quota is not None else None,
            'daily_cost_used_usd': str(usd_cost),
            'daily_cost_remaining_usd': usd_remaining,
            'monthly_cost_usd': caps_usage.get('monthly_cost_usd'),
            'monthly_cost_remaining_usd': caps_usage.get('monthly_cost_remaining_usd'),
            'monthly_cost_quota_usd': str(quotas.get('monthly_cost_quota_usd')) if quotas and quotas.get('monthly_cost_quota_usd') is not None else None,
            'subscription_state': subscription_state(quotas) if quotas else None,
            'subscription_ends_at': subscription_ends_iso,
            'subscription_grace_ends_at': grace_ends_iso,
            'usd_cost_unknown_calls': usd_unknown_calls,
            'usd_cost_complete': usd_unknown_calls == 0,
            'date': start.astimezone(ZoneInfo(_zona_kuota(quotas))).date().isoformat(),
            'reset_at': end.isoformat(),
            'quota_window_start': start.isoformat(), 'quota_window_end': end.isoformat(),
            'quota_period': quotas.get('quota_period', 'daily') if quotas else 'daily',
            'quota_timezone': _zona_kuota(quotas),
            'timezone': _zona_kuota(quotas),
            'costs': [dict(r) for r in costs], 'cost_kind': 'manual_estimate'}


def raise_if_quota_exhausted(state, branch):
    from app.services.ai_entitlements import raise_if_quota_exhausted as check
    check(state, branch)


class UsageSession:
    def __init__(self, pool, user, branch):
        self.pool, self.user, self.branch = pool, user, branch
        self.id = uuid4()
        self.calls = []
        self.lock = asyncio.Lock()
        self.accepted = False

    async def ensure_quota(self):
        # Check once per chat, including all fanout domains. Accepted requests
        # finish normally. In-flight work can exceed a limit known only afterwards.
        async with self.lock:
            if not self.accepted:
                from app.services.ai_entitlements import (
                    check_ai_entitlement, quota_usage, raise_if_quota_exhausted,
                )
                settings = await check_ai_entitlement(self.pool, self.branch)
                if settings is not None:
                    state = await quota_usage(self.pool, dict(settings))
                    raise_if_quota_exhausted(state, self.branch)
                else:
                    state = await daily_usage(self.pool, self.branch, self.user['user_id'])
                    raise_if_quota_exhausted(state, self.branch)
                self.accepted = True

    async def begin_call(self, config, request):
        await self.ensure_quota()
        pricing = config.get('manual_pricing')
        if isinstance(pricing, str):
            pricing = json.loads(pricing)
        pricing = dict(pricing) if pricing else None
        input_estimate = estimate_tokens(request)
        call = {
            'id': uuid4(), 'request_id': self.id, 'user_id': self.user['user_id'],
            'branch_code': self.branch,
            'provider': config.get('provider') or 'unknown',
            'model': config.get('model') or 'unknown',
            'tokens': None, 'input_estimate': input_estimate,
            'estimated_tokens': input_estimate,
            'reservation_input_tokens': reservation_input_tokens(request),
            'max_output_tokens': output_token_limit(request),
            'reservation_tokens': None, 'reservation_cost': None,
            'usd_quota_enforced': False, 'cost': None,
            'pricing': pricing, 'status': 'pending',
        }
        call['reservation_tokens'] = call['reservation_input_tokens'] + call['max_output_tokens']
        await reserve_usage_call(self.pool, call)
        self.calls.append(call)
        return call

    async def complete_call(self, call, response=None, failed=False):
        raw = getattr(response, 'usage', None)
        tokens = normalize_usage(raw)
        cached = normalize_cached_input(raw,tokens['input']) if tokens else None
        content = getattr(response, 'content', '') or ''
        tools = getattr(response, 'tool_calls', None)
        estimated_output = estimate_tokens({'content':content, 'tools':tools}) if response is not None else 0
        estimated = call['input_estimate'] + estimated_output
        if tokens is None and call['reservation_tokens'] is not None:
            estimated = max(estimated, call['reservation_tokens'])
        cache_write = None
        if tokens:
            cache_write = normalize_cache_write(raw, tokens['input'], cached)
            cost_tokens = {**tokens, 'cached_input':cached, 'cache_write_input':cache_write}
            if cost_tokens['cache_write_input'] is None:
                # Laporan tulis-cache tidak konsisten: pakai biaya reservasi
                # (batas atas yang sudah dicadangkan), bukan menebak.
                cost_tokens = None
        elif call['reservation_cost'] is not None:
            cost_tokens = {
                'input':call['reservation_input_tokens'],
                'output':call['max_output_tokens'],
                'cached_input':None,
            }
        elif response is not None:
            cost_tokens = {
                'input':call['input_estimate'], 'output':estimated_output,
                'cached_input':None,
            }
        else:
            cost_tokens = None
        cost = manual_cost(cost_tokens, call['pricing'])
        if call['usd_quota_enforced'] and cost is not None:
            cost = _round_usd_up(cost)
        if cost is None and (response is None or tokens is None or cost_tokens is None):
            cost = call['reservation_cost']
        mode = cache_pricing_mode(cost_tokens,call['pricing'])
        call.update(tokens=tokens, estimated_tokens=estimated, cost=cost,
                    status='failed' if failed else 'completed',cached_input=cached,cache_pricing_mode=mode)
        await self.pool.execute('''
            UPDATE ai_usage_calls SET input_tokens=$2,output_tokens=$3,total_tokens=$4,
                estimated_tokens=$5,estimated_cost=$6,status=$7,cached_input_tokens=$8,cache_pricing_mode=$9,
                cache_write_input_tokens=$10,completed_at=CURRENT_TIMESTAMP WHERE id=$1
        ''', call['id'], tokens['input'] if tokens else None, tokens['output'] if tokens else None,
            tokens['total'] if tokens else None, estimated, cost, call['status'],cached,mode,cache_write)

    def summary(self):
        confirmed = [c['tokens'] for c in self.calls if c['tokens'] is not None]
        estimated = sum(c['estimated_tokens'] for c in self.calls if c['tokens'] is None)
        totals = {k:sum(t[k] for t in confirmed) for k in ('input', 'output', 'total')}
        costs = {}
        for call in self.calls:
            if call['cost'] is not None:
                currency = call['pricing']['currency']
                costs[currency] = costs.get(currency, Decimal(0)) + call['cost']
        return {'reported_tokens':totals, 'estimated_tokens':estimated,
                'usage_complete':len(confirmed) == len(self.calls),
                'calls':len(self.calls), 'costs':[{'currency':k, 'estimated_cost':str(v)} for k,v in sorted(costs.items())],
                'cost_complete':all(c['cost'] is not None for c in self.calls),
                'cost_kind':'manual_estimate', 'actual_cost_available':False, 'cost_version':2,
                'cached_input_tokens':sum(c.get('cached_input') or 0 for c in self.calls),
                'cache_unknown_calls':sum(c.get('cached_input') is None for c in self.calls),
                'cache_fallback_calls':sum(c.get('cache_pricing_mode') == 'standard_input_fallback' for c in self.calls)}


def attach_usage(response):
    session = usage_context.get()
    if isinstance(response, dict) and session is not None:
        response['usage'] = session.summary()
    return response
