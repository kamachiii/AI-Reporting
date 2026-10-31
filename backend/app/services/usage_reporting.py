"""Read-only usage reports with historical prices and UTC+07 calendar bounds."""
from datetime import timedelta, timezone
from app.services.ai_usage import LOCAL_ZONE, local_day_bounds


def usage_period_bounds(period='7_days', now=None):
    start, end = local_day_bounds(now)
    local = start.astimezone(LOCAL_ZONE)
    if period == 'today':
        pass
    elif period == 'month':
        start = local.replace(day=1).astimezone(timezone.utc)
    elif period == 'year':
        start = local.replace(month=1, day=1).astimezone(timezone.utc)
    elif period == 'all':
        start = None
    elif period == '7_days':
        start -= timedelta(days=6)
    else:
        raise ValueError('Periode pemakaian tidak dikenal.')
    return start, end


_WHERE = "($1::text IS NULL OR branch_code=$1) AND ($2::timestamptz IS NULL OR created_at >= $2) AND created_at < $3"
# Prices are the immutable snapshot of each call, never today's model tariff.
# Missing cache/prices are unknown. A more expensive cache tariff is an extra cost.
_CACHE_DELTA = """CASE WHEN estimated_cost IS NOT NULL THEN
    CASE WHEN cached_input_tokens=0 THEN 0::numeric
         WHEN cached_input_tokens>0 AND cache_pricing_mode='discount'
              AND pricing_snapshot->>'input_per_million' IS NOT NULL
              AND pricing_snapshot->>'cached_input_per_million' IS NOT NULL
         THEN cached_input_tokens::numeric *
              ((pricing_snapshot->>'input_per_million')::numeric -
               (pricing_snapshot->>'cached_input_per_million')::numeric) / 1000000
    END END"""


async def usage_report(connection, branch, user_id, period='7_days', offset=0, limit=50, now=None, *, bounds=None, branch_codes=None):
    start, end = bounds if bounds is not None else usage_period_bounds(period, now)
    where = _WHERE
    if branch_codes is not None:
        from app.services.admin_report_scope import BRANCHES_WHERE
        where, branch = BRANCHES_WHERE, branch_codes
    summary = dict(await connection.fetchrow(f"""SELECT
        COALESCE(SUM(total_tokens),0)::bigint AS reported_tokens,
        COALESCE(SUM(input_tokens),0)::bigint AS input_tokens,
        COALESCE(SUM(output_tokens),0)::bigint AS output_tokens,
        COALESCE(SUM(estimated_tokens) FILTER (WHERE total_tokens IS NULL),0)::bigint AS estimated_tokens,
        COALESCE(SUM(total_tokens) FILTER (WHERE user_id=$4),0)::bigint AS user_reported_tokens,
        COALESCE(SUM(cached_input_tokens),0)::bigint AS cached_input_tokens,
        COALESCE(SUM(input_tokens-cached_input_tokens),0)::bigint AS fresh_input_tokens,
        COUNT(*) FILTER (WHERE total_tokens IS NULL) AS unknown_calls,
        COUNT(*) FILTER (WHERE cached_input_tokens IS NULL) AS cache_unknown_calls,
        COUNT(*) FILTER (WHERE cache_pricing_mode='standard_input_fallback') AS cache_fallback_calls,
        COUNT(*) FILTER (WHERE cache_pricing_mode='legacy') AS legacy_calls,
        COUNT(*) AS calls, COUNT(DISTINCT request_id) AS requests,
        COUNT(DISTINCT (created_at AT TIME ZONE 'Asia/Jakarta')::date) AS total_days,
        MIN(created_at) AS first_recorded_at
        FROM ai_usage_calls WHERE {where}""", branch, start, end, user_id))
    costs = await connection.fetch(f"""WITH priced AS (
        SELECT currency, estimated_cost, {_CACHE_DELTA} AS cache_delta
        FROM ai_usage_calls WHERE {where})
        SELECT currency, SUM(estimated_cost)::text AS estimated_cost,
        COUNT(*) FILTER (WHERE estimated_cost IS NULL) AS unpriced_calls,
        COUNT(cache_delta) AS cache_priced_calls,
        SUM(GREATEST(cache_delta,0)) FILTER (WHERE cache_delta IS NOT NULL)::text AS saved_cost,
        SUM(GREATEST(-cache_delta,0)) FILTER (WHERE cache_delta IS NOT NULL)::text AS extra_cache_cost,
        SUM(estimated_cost) FILTER (WHERE cache_delta IS NOT NULL)::text AS cache_eligible_cost,
        SUM(estimated_cost+cache_delta) FILTER (WHERE cache_delta IS NOT NULL)::text AS baseline_cache_cost
        FROM priced GROUP BY currency ORDER BY currency""", branch, start, end)
    rows = await connection.fetch(f"""SELECT
        (created_at AT TIME ZONE 'Asia/Jakarta')::date AS date,
        COALESCE(SUM(total_tokens),0)::bigint AS reported_tokens,
        COALESCE(SUM(estimated_tokens) FILTER (WHERE total_tokens IS NULL),0)::bigint AS estimated_tokens,
        COUNT(*) FILTER (WHERE total_tokens IS NULL) AS unknown_calls
        FROM ai_usage_calls WHERE {where} GROUP BY 1 ORDER BY 1 DESC LIMIT $4 OFFSET $5""",
        branch, start, end, limit, offset)
    daily_costs = await connection.fetch(f"""SELECT
        (created_at AT TIME ZONE 'Asia/Jakarta')::date AS date,
        currency, SUM(estimated_cost)::text AS estimated_cost,
        COUNT(*) FILTER (WHERE estimated_cost IS NULL) AS unpriced_calls
        FROM ai_usage_calls WHERE {where}
        AND (created_at AT TIME ZONE 'Asia/Jakarta')::date = ANY($4::date[])
        GROUP BY 1,2 ORDER BY 1 DESC,2""", branch, start, end, [r['date'] for r in rows]) if rows else []
    return {
        'summary': {**summary, 'costs':[dict(r) for r in costs], 'usage_complete':summary['unknown_calls']==0},
        'daily':[dict(r) for r in rows], 'daily_costs':[dict(r) for r in daily_costs],
        'history':{'period':period, 'start':start, 'end_exclusive':end, 'timezone':'UTC+07:00',
                   'offset':offset, 'limit':limit, 'total_days':summary['total_days'],
                   'has_more':offset+len(rows)<summary['total_days'], 'order':'date_desc'},
    }
