"""Tenant AI subscription and quota-window policy using core tenant settings."""
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.services.query_failure import failure


class AIEntitlementError(Exception):
    def __init__(self, state: str):
        self.state = state
        self.failure_info = failure(
            f'ai_subscription_{state}', 'entitlement', 'application',
            sql_executed=False)
        super().__init__(self.failure_info['safe_reason'])


def subscription_state(settings, now=None):
    now = now or datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    now = now.astimezone(UTC)
    if settings.get('subscription_suspended'):
        return 'suspended'
    starts = settings.get('subscription_starts_at')
    ends = settings.get('subscription_ends_at')
    if starts and now < _aware(starts):
        return 'scheduled'
    if ends is None or now < _aware(ends):
        return 'active'
    grace_days = int(settings.get('subscription_grace_days') or 0)
    if grace_days and now < _aware(ends) + timedelta(days=grace_days):
        return 'grace'
    return 'expired'


def _aware(value):
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _period_start(local_date: date, period: str) -> date:
    if period == 'weekly':
        return local_date - timedelta(days=local_date.weekday())
    if period == 'monthly':
        return local_date.replace(day=1)
    return local_date


def _next_period(start: date, period: str) -> date:
    if period == 'weekly':
        return start + timedelta(days=7)
    if period == 'monthly':
        return date(start.year + (start.month == 12), 1 if start.month == 12 else start.month + 1, 1)
    return start + timedelta(days=1)


def quota_window(now, period='daily', reset_time=time(0), timezone_name='Asia/Jakarta', manual_reset_at=None):
    """Return the current calendar period bounds, clipped by a reset marker."""
    if period not in {'daily', 'weekly', 'monthly'}:
        raise ValueError('Unsupported quota period')
    zone = ZoneInfo(timezone_name)
    now = _aware(now or datetime.now(UTC))
    if isinstance(reset_time, str):
        reset_time = time.fromisoformat(reset_time)
    local_now = now.astimezone(zone)
    current_date = local_now.date()
    period_start_date = _period_start(current_date, period)
    start_local = datetime.combine(period_start_date, reset_time, zone)
    if local_now < start_local:
        period_start_date = _period_start(current_date - timedelta(days=1), period)
        start_local = datetime.combine(period_start_date, reset_time, zone)
    end_local = datetime.combine(_next_period(period_start_date, period), reset_time, zone)
    start, end = start_local.astimezone(UTC), end_local.astimezone(UTC)
    if manual_reset_at is not None:
        marker = _aware(manual_reset_at)
        if start < marker < now:
            start = marker
    return start, end


async def load_entitlement_settings(pool, branch_code):
    if not hasattr(pool, 'fetchrow'):
        return None
    return await pool.fetchrow('''
        SELECT branch_code, daily_token_quota, daily_cost_quota_usd,
               monthly_cost_quota_usd, quota_period, quota_reset_time,
               quota_timezone, quota_manual_reset_at, subscription_starts_at,
               subscription_ends_at, subscription_grace_days,
               subscription_suspended
        FROM tenants WHERE branch_code=$1
    ''', branch_code)


async def check_ai_entitlement(pool, branch_code, now=None):
    settings = await load_entitlement_settings(pool, branch_code)
    if settings is None:
        return None
    state = subscription_state(settings, now)
    if state in {'expired', 'suspended', 'scheduled'}:
        raise AIEntitlementError(state)
    return settings


async def quota_usage(pool, settings, now=None):
    now = _aware(now or datetime.now(UTC))
    period = settings.get('quota_period') or 'daily'
    zone = settings.get('quota_timezone') or 'Asia/Jakarta'
    reset_time = settings.get('quota_reset_time') or time(0)
    cycle_start, cycle_end = quota_window(
        now, period, reset_time, zone, settings.get('quota_manual_reset_at'))
    month_start, month_end = quota_window(
        now, 'monthly', reset_time, zone, settings.get('quota_manual_reset_at'))
    row = await pool.fetchrow('''
        SELECT
          COALESCE(SUM(total_tokens) FILTER (WHERE created_at >= $2 AND created_at < $3),0)::bigint AS cycle_reported_tokens,
          COALESCE(SUM(estimated_tokens) FILTER (WHERE total_tokens IS NULL AND created_at >= $2 AND created_at < $3),0)::bigint AS cycle_estimated_tokens,
          COALESCE(SUM(estimated_cost) FILTER (WHERE currency='USD' AND estimated_cost IS NOT NULL AND created_at >= $2 AND created_at < $3),0)::numeric(30,8) AS cycle_cost_usd,
          COUNT(*) FILTER (WHERE (currency IS DISTINCT FROM 'USD' OR estimated_cost IS NULL) AND created_at >= $2 AND created_at < $3) AS cycle_unknown_cost_calls,
          COALESCE(SUM(estimated_cost) FILTER (WHERE currency='USD' AND estimated_cost IS NOT NULL AND created_at >= $4 AND created_at < $5),0)::numeric(30,8) AS monthly_cost_usd,
          COUNT(*) FILTER (WHERE (currency IS DISTINCT FROM 'USD' OR estimated_cost IS NULL) AND created_at >= $4 AND created_at < $5) AS monthly_unknown_cost_calls
        FROM ai_usage_calls
        WHERE branch_code=$1 AND created_at >= LEAST($2::timestamptz,$4::timestamptz)
          AND created_at < GREATEST($3::timestamptz,$5::timestamptz)
    ''', settings['branch_code'], cycle_start, cycle_end, month_start, month_end)
    values = dict(row or {})
    tokens = int(values.get('cycle_reported_tokens') or 0) + int(values.get('cycle_estimated_tokens') or 0)
    cycle_cost = values.get('cycle_cost_usd') or 0
    monthly_cost = values.get('monthly_cost_usd') or 0
    token_quota = settings.get('daily_token_quota')
    cycle_cap = settings.get('daily_cost_quota_usd')
    month_cap = settings.get('monthly_cost_quota_usd')
    return {
        'quota_window_start': cycle_start, 'quota_window_end': cycle_end,
        'tokens_used': tokens,
        'tokens_remaining': max(0, int(token_quota) - tokens) if token_quota is not None and token_quota > 0 else None,
        'cycle_cost_usd': str(cycle_cost),
        'cycle_cost_remaining_usd': str(max(0, cycle_cap - cycle_cost)) if cycle_cap is not None else None,
        'monthly_cost_usd': str(monthly_cost),
        'monthly_cost_remaining_usd': str(max(0, month_cap - monthly_cost)) if month_cap is not None else None,
        'cycle_unknown_cost_calls': int(values.get('cycle_unknown_cost_calls') or 0),
        'monthly_unknown_cost_calls': int(values.get('monthly_unknown_cost_calls') or 0),
    }


def raise_if_quota_exhausted(state, branch):
    from app.services.chat_pipeline import KuotaTokenHabis

    checks = (
        ('tokens_remaining', 'token_quota_exhausted', f'Kuota token bersama tenant {branch} hari ini habis. Tunggu reset atau hubungi admin.'),
        ('cycle_cost_remaining_usd', 'usd_quota_exhausted', f'Anggaran estimasi USD tenant {branch} pada periode ini telah habis.'),
        ('daily_cost_remaining_usd', 'usd_quota_exhausted', f'Anggaran USD harian tenant {branch} habis. Tunggu reset pukul 00.00 WIB atau hubungi admin.'),
        ('monthly_cost_remaining_usd', 'monthly_usd_quota_exhausted', f'Anggaran estimasi USD bulanan tenant {branch} telah habis.'),
    )
    for key, code, message in checks:
        value = state.get(key)
        if key == 'tokens_remaining' and key not in state:
            value = state.get('remaining_tokens')
        exhausted = value == 0 if key == 'tokens_remaining' else value is not None and Decimal(str(value)) <= 0
        if exhausted:
            error = KuotaTokenHabis(message)
            error.failure_info = failure(code, 'quota', 'application', sql_executed=False)
            raise error
