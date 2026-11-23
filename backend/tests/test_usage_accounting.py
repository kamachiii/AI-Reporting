import asyncio
import json
from decimal import Decimal
from datetime import datetime, time, timezone
import pytest
from app.services.ai_usage import (
    UsageSession, cap_output_tokens, normalize_usage, manual_cost, local_day_bounds,
    estimate_tokens, reservation_input_tokens, daily_usage,
)


class _FakeTransaction:
    def __init__(self, lock):
        self.lock = lock

    async def __aenter__(self):
        await self.lock.acquire()

    async def __aexit__(self, *_):
        self.lock.release()


class _FakeAcquire:
    def __init__(self, connection):
        self.connection = connection

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, *_):
        return False


class _FakeQuotaConnection:
    def __init__(self, pool):
        self.pool = pool

    def transaction(self):
        return _FakeTransaction(self.pool.lock)

    async def fetchrow(self, sql, *args):
        if 'FROM tenants' in sql:
            return dict(self.pool.settings)
        await asyncio.sleep(0)
        return self.pool.usage_stats()

    async def execute(self, sql, *args):
        if 'INSERT INTO ai_usage_calls' in sql:
            keys = ('id', 'request_id', 'user_id', 'branch_code', 'provider', 'model',
                    'estimated_tokens', 'pricing_snapshot', 'estimated_cost', 'currency')
            row = dict(zip(keys, args))
            row.update(total_tokens=None, status='pending', created_at=datetime.now(timezone.utc))
            self.pool.rows.append(row)
            return 'INSERT 0 1'
        if 'UPDATE ai_usage_calls' in sql:
            row = next(row for row in self.pool.rows if row['id'] == args[0])
            keys = ('input_tokens', 'output_tokens', 'total_tokens', 'estimated_tokens',
                    'estimated_cost', 'status', 'cached_input_tokens', 'cache_pricing_mode',
                    'cache_write_input_tokens')
            row.update(dict(zip(keys, args[1:])))
            return 'UPDATE 1'
        raise AssertionError('unexpected SQL in quota test')


class _FakeQuotaPool:
    def __init__(self, settings):
        self.settings = settings
        self.rows = []
        self.lock = asyncio.Lock()
        self.connection = _FakeQuotaConnection(self)

    def acquire(self):
        return _FakeAcquire(self.connection)

    async def fetchrow(self, sql, *args):
        if 'FROM tenants' in sql:
            return dict(self.settings)
        await asyncio.sleep(0)
        return self.usage_stats()

    async def execute(self, sql, *args):
        return await self.connection.execute(sql, *args)

    def usage_stats(self):
        rows = self.rows
        reported = sum(int(row.get('total_tokens') or 0) for row in rows)
        estimated = sum(int(row['estimated_tokens']) for row in rows if row.get('total_tokens') is None)
        usd_cost = sum((Decimal(str(row['estimated_cost'])) for row in rows
                        if row.get('currency') == 'USD' and row.get('estimated_cost') is not None), Decimal(0))
        unknown = sum(row.get('currency') != 'USD' or row.get('estimated_cost') is None for row in rows)
        return {
            'cycle_reported_tokens':reported, 'cycle_estimated_tokens':estimated,
            'cycle_cost_usd':usd_cost, 'cycle_unknown_cost_calls':unknown,
            'monthly_cost_usd':usd_cost, 'monthly_unknown_cost_calls':unknown,
        }


def _quota_settings(**updates):
    settings = {
        'branch_code':'TST', 'daily_token_quota':5000,
        'daily_cost_quota_usd':None, 'monthly_cost_quota_usd':None,
        'quota_period':'daily', 'quota_reset_time':time(0),
        'quota_timezone':'Asia/Jakarta', 'quota_manual_reset_at':None,
        'subscription_suspended':False, 'subscription_starts_at':None,
        'subscription_ends_at':None, 'subscription_grace_days':0,
    }
    settings.update(updates)
    return settings


def test_usage_uses_provider_counts_including_zero():
    assert normalize_usage({'prompt_tokens': 9, 'completion_tokens': 2, 'total_tokens': 11}) == {'input': 9, 'output': 2, 'total': 11}
    assert normalize_usage({'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0})['total'] == 0


def test_missing_and_invalid_usage_are_not_zero():
    for value in (None, {}, {'prompt_tokens': -1}, {'prompt_tokens': True}, {'prompt_tokens': 'bad'}):
        assert normalize_usage(value) is None


def test_manual_cost_is_estimate_and_decimal():
    assert manual_cost({'input': 1000000, 'output': 2000000}, {'input_per_million': '0.18', 'output_per_million': '0.75', 'currency': 'USD'}) == Decimal('1.68')
    assert manual_cost({'input': 10, 'output': 20}, {}) is None
    assert manual_cost({'input': 10, 'output': 20}, {'input_per_million': '0', 'output_per_million': '0', 'currency': 'USD'}) == 0


def test_day_rollover_uses_utc_plus_seven():
    start, end = local_day_bounds(datetime(2026, 10, 12, 17, tzinfo=timezone.utc))
    assert start.isoformat() == '2026-10-12T17:00:00+00:00'
    assert (end - start).total_seconds() == 86400


@pytest.mark.anyio
async def test_daily_usage_keeps_usd_estimate_separate_from_other_currencies():
    from unittest.mock import AsyncMock
    from types import SimpleNamespace
    pool = SimpleNamespace(
        fetchrow=AsyncMock(side_effect=[
            {'branch_code': 'TST_01', 'daily_token_quota': None,
             'daily_cost_quota_usd': Decimal('2.00000000'), 'monthly_cost_quota_usd': None,
             'quota_period': 'daily', 'quota_reset_time': time(0),
             'quota_timezone': 'Asia/Jakarta', 'quota_manual_reset_at': None},
            {'cycle_reported_tokens': 800, 'cycle_estimated_tokens': 20,
             'cycle_cost_usd': Decimal('1.25'), 'cycle_unknown_cost_calls': 2,
             'monthly_cost_usd': Decimal('1.25'), 'monthly_unknown_cost_calls': 2},
            {'reported_tokens': 800, 'estimated_tokens': 20, 'unknown_calls': 1,
             'user_reported_tokens': 100, 'user_estimated_tokens': 0,
             'cached_input_tokens': 0, 'fresh_input_tokens': 800,
             'cache_unknown_calls': 1, 'cache_fallback_calls': 0,
             'legacy_calls': 0, 'requests': 2, 'calls': 3},
        ]),
        fetch=AsyncMock(return_value=[
            {'currency': 'USD', 'estimated_cost': '1.25', 'calls': 2, 'unpriced_calls': 1},
            {'currency': 'IDR', 'estimated_cost': '1000', 'calls': 1, 'unpriced_calls': 0},
        ]),
    )
    usage = await daily_usage(pool, 'TST_01', 17)
    assert usage['remaining_tokens'] is None
    assert usage['daily_cost_used_usd'] == '1.25'
    assert usage['daily_cost_remaining_usd'] == '0.75000000'
    assert usage['usd_cost_unknown_calls'] == 2
    assert usage['usd_cost_complete'] is False


def test_token_estimate_includes_tools_and_messages():
    assert estimate_tokens({'messages': [{'content': 'halo'}], 'tools': [{'description': 'a' * 1000}]}) > 250


def test_usd_quota_failure_keeps_its_public_identity():
    import json
    from app.routers.chat import _failure_response
    from app.services.chat_pipeline import KuotaTokenHabis
    from app.services.query_failure import failure
    error = KuotaTokenHabis('Anggaran USD harian tenant habis.')
    error.failure_info = failure('usd_quota_exhausted', 'quota', 'application', sql_executed=False)
    response = _failure_response(error, 429, str(error))
    payload = json.loads(response.body)
    assert response.status_code == 429
    assert payload['failure']['code'] == 'usd_quota_exhausted'
    assert 'estimasi USD' in payload['failure']['safe_reason']


def test_timeout_keeps_usage_after_request_context_is_reset():
    import json
    from app.routers.chat import _failure_response
    from app.services.chat_deadline import ChatRequestTimeout
    error = ChatRequestTimeout('timeout')
    error.usage_summary = {'reported_tokens':{'total':50},'calls':1,'usage_complete':False}
    response = _failure_response(error,504,'timeout')
    payload = json.loads(response.body)
    assert response.status_code == 504
    assert payload['usage'] == error.usage_summary
    assert payload['failure']['code'] == 'request_timeout'


def test_output_token_reservation_is_capped_and_input_bound_counts_utf8_bytes():
    request = {'messages':[{'role':'user','content':'é🚗'}], 'max_tokens':9000}
    capped = cap_output_tokens(request)
    assert capped['max_tokens'] == 4096
    assert reservation_input_tokens(capped) == len(json.dumps(
        capped, ensure_ascii=False, default=str).encode('utf-8')) + 128


@pytest.mark.anyio
async def test_concurrent_calls_reserve_token_quota_atomically():
    from app.services.chat_pipeline import KuotaTokenHabis

    pool = _FakeQuotaPool(_quota_settings(daily_token_quota=5000))
    config = {'provider':'test','model':'test'}
    request = {'messages':[{'role':'user','content':'question'}], 'max_tokens':4096}
    sessions = [UsageSession(pool, {'user_id':index}, 'TST') for index in (1, 2)]
    results = await asyncio.gather(
        *(session.begin_call(config, request) for session in sessions),
        return_exceptions=True)

    assert sum(not isinstance(result, BaseException) for result in results) == 1
    rejected = next(result for result in results if isinstance(result, KuotaTokenHabis))
    assert rejected.failure_info['code'] == 'token_quota_reservation_insufficient'
    assert len(pool.rows) == 1
    assert pool.rows[0]['estimated_tokens'] == reservation_input_tokens(request) + 4096


@pytest.mark.anyio
async def test_usd_quota_reserves_worst_case_cost_and_rejects_missing_price():
    from app.services.chat_pipeline import KuotaTokenHabis

    settings = _quota_settings(daily_token_quota=None, daily_cost_quota_usd=Decimal('0.001'))
    pool = _FakeQuotaPool(settings)
    session = UsageSession(pool, {'user_id':1}, 'TST')
    with pytest.raises(KuotaTokenHabis) as caught:
        await session.begin_call({'provider':'test','model':'test'}, {'messages':['question'], 'max_tokens':4096})
    assert caught.value.failure_info['code'] == 'usd_quota_pricing_unavailable'
    assert pool.rows == []

    priced = UsageSession(pool, {'user_id':2}, 'TST')
    with pytest.raises(KuotaTokenHabis) as caught:
        await priced.begin_call({
            'provider':'test','model':'test',
            'manual_pricing':{'input_per_million':'1000','output_per_million':'1000','currency':'USD'},
        }, {'messages':['question'], 'max_tokens':4096})
    assert caught.value.failure_info['code'] == 'usd_quota_reservation_insufficient'
    assert pool.rows == []


@pytest.mark.anyio
async def test_usd_quota_fails_closed_when_existing_usage_has_unknown_cost():
    from app.services.chat_pipeline import KuotaTokenHabis

    pool = _FakeQuotaPool(_quota_settings(
        daily_token_quota=None, daily_cost_quota_usd=Decimal('1.00')))
    pool.rows.append({
        'branch_code':'TST', 'total_tokens':10, 'estimated_tokens':0,
        'estimated_cost':None, 'currency':None, 'created_at':datetime.now(timezone.utc),
    })
    session = UsageSession(pool, {'user_id':1}, 'TST')
    with pytest.raises(KuotaTokenHabis) as caught:
        await session.begin_call({
            'provider':'test','model':'test',
            'manual_pricing':{'input_per_million':'1','output_per_million':'1','currency':'USD'},
        }, {'messages':['question'], 'max_tokens':4096})
    assert caught.value.failure_info['code'] == 'usd_quota_unverifiable'
    assert len(pool.rows) == 1


@pytest.mark.anyio
async def test_unconfirmed_provider_failure_keeps_full_reservation():
    pool = _FakeQuotaPool(_quota_settings(
        daily_token_quota=5000, daily_cost_quota_usd=Decimal('1.00')))
    session = UsageSession(pool, {'user_id':1}, 'TST')
    call = await session.begin_call({
        'provider':'test','model':'test',
        'manual_pricing':{'input_per_million':'1','output_per_million':'1','currency':'USD'},
    }, {'messages':['question'], 'max_tokens':4096})
    reserved_tokens = call['reservation_tokens']
    reserved_cost = call['reservation_cost']

    await session.complete_call(call, failed=True)

    row = pool.rows[0]
    assert row['status'] == 'failed'
    assert row['total_tokens'] is None
    assert row['estimated_tokens'] == reserved_tokens
    assert row['estimated_cost'] == reserved_cost


class _PoolTanpaTenant:
    """Pool tiruan untuk instalasi yang belum punya baris di tabel tenants."""

    def __init__(self):
        self.sql = []

    async def fetchrow(self, sql, *args):
        self.sql.append(sql)
        if 'FROM tenants' in sql:
            return None
        if 'COALESCE(SUM(total_tokens)' in sql:
            return {
                'reported_tokens': 0, 'estimated_tokens': 0, 'unknown_calls': 0,
                'user_reported_tokens': 0, 'user_estimated_tokens': 0,
                'cached_input_tokens': 0, 'fresh_input_tokens': 0,
                'cache_unknown_calls': 0, 'cache_fallback_calls': 0,
                'legacy_calls': 0, 'requests': 0, 'calls': 0,
            }
        return None

    async def fetch(self, sql, *args):
        self.sql.append(sql)
        return []


@pytest.mark.anyio
@pytest.mark.parametrize('usage,harapan', [
    # Anthropic menulis cache: jumlahnya disimpan, bukan hanya dibaca.
    ({'prompt_tokens': 56549, 'completion_tokens': 490, 'total_tokens': 57039,
      'cached_tokens': 0, 'cache_creation_tokens': 56324}, 56324),
    # Pertanyaan berikutnya hanya membaca cache: tidak ada penulisan, nilainya 0.
    ({'prompt_tokens': 57135, 'completion_tokens': 474, 'total_tokens': 57609,
      'cached_tokens': 56324}, 0),
    # Laporan tidak konsisten (menulis lebih banyak dari yang bisa ditulis): NULL,
    # bukan angka tebakan.
    ({'prompt_tokens': 1000, 'completion_tokens': 10, 'total_tokens': 1010,
      'cached_tokens': 200, 'cache_creation_tokens': 900}, None),
])
async def test_token_tulis_cache_disimpan_per_panggilan(usage, harapan):
    from types import SimpleNamespace
    pool = _FakeQuotaPool(_quota_settings())
    session = UsageSession(pool, {'user_id': 1}, 'TST')
    config = {'provider': 'Claude', 'model': 'claude-opus-4-8', 'manual_pricing': {
        'currency': 'USD', 'input_per_million': '5', 'output_per_million': '25',
        'cached_input_per_million': '0.5'}}
    request = {'messages': [{'role': 'user', 'content': 'q'}], 'max_tokens': 1024}
    call = await session.begin_call(config, request)
    await session.complete_call(call, SimpleNamespace(content='ok', tool_calls=None, usage=usage))
    assert pool.rows[0]['cache_write_input_tokens'] == harapan
    assert pool.rows[0]['cached_input_tokens'] == usage.get('cached_tokens')


@pytest.mark.anyio
async def test_daily_usage_tanpa_baris_tenant_tidak_error():
    """/chat/usage tidak boleh 500 saat tabel tenants kosong (bug AttributeError)."""
    state = await daily_usage(_PoolTanpaTenant(), 'JKT_01', user_id=2)
    assert state['quota'] is None
    assert state['quota_used_tokens'] == 0
    assert state['quota_timezone'] == 'Asia/Jakarta'
    assert state['timezone'] == 'Asia/Jakarta'
    assert state['date'] == datetime.now(timezone.utc).astimezone(
        __import__('zoneinfo').ZoneInfo('Asia/Jakarta')).date().isoformat()
