"""Router Admin untuk Analitik Utilisasi AI & Pemantauan Kuota Token Cabang.

Menyajikan metrik performa AI:
- Overview (total query, success rate, pemakaian tercatat)
- Timeline tren kueri & efisiensi token
- Pemantauan utilisasi kuota harian per-cabang
- Pengaturan kuota token cabang oleh Administrator
"""
import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator

from app.core.database import get_core_pool
from app.core.security import require_admin_role
from app.services.admin_audit import audit_admin
from app.services.ai_usage import LOCAL_ZONE

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/ai-metrics", tags=["Admin - AI Metrics & Quotas"])


@router.get('/dashboard')
async def get_dashboard(period: str=Query('month',pattern='^(today|month|year|all|custom)$'),
                        branch_code: str | None=Query(None,max_length=100),
                        branch_codes: list[str] | None=Query(None,max_length=1000),
                        company_code: str | None=Query(None,min_length=1,max_length=100),
                        date_from: date | None=Query(None), date_to: date | None=Query(None),
                        offset: int=Query(0,ge=0),
                        user: dict=Depends(require_admin_role)):
    from app.services.admin_dashboard import dashboard_report
    from app.services.admin_report_scope import report_bounds,resolve_branches
    bounds=report_bounds(period,date_from,date_to)
    pool=await get_core_pool()
    async with pool.acquire() as connection:
        async with connection.transaction(isolation='repeatable_read',readonly=True):
            if company_code or branch_codes is not None or period=='custom':
                selected=await resolve_branches(connection,company_code,branch_codes,branch_code)
                return await dashboard_report(connection,period,branch_code,offset=offset,bounds=bounds,
                                              branch_codes=selected,company_code=company_code,
                                              branch_selection=sorted(set((branch_codes or [])+([branch_code] if branch_code else []))))
            if branch_code is not None and not await connection.fetchval('SELECT 1 FROM tenants WHERE branch_code=$1',branch_code):
                raise HTTPException(404,'Cabang tidak tersedia.')
            return await dashboard_report(connection,period,branch_code,offset=offset)


@router.get('/usage')
async def get_admin_usage(period: str=Query('today',pattern='^(today|month|year|all)$'),
                          branch_code: str | None=Query(None,max_length=100),
                          offset: int=Query(0,ge=0), limit: int=Query(30,ge=1,le=100),
                          user: dict=Depends(require_admin_role)):
    """Same ledger/pricing calculation as user reports, within admin scope."""
    from app.services.usage_reporting import usage_report
    pool=await get_core_pool()
    async with pool.acquire() as connection:
        async with connection.transaction(isolation='repeatable_read',readonly=True):
            if branch_code is not None and not await connection.fetchval('SELECT 1 FROM tenants WHERE branch_code=$1',branch_code):
                raise HTTPException(404,'Cabang tidak tersedia.')
            return await usage_report(connection,branch_code,None,period,offset,limit)


class UpdateQuotaRequest(BaseModel):
    daily_token_quota: int | None = Field(None, ge=1000, le=2_147_483_647)
    daily_cost_quota_usd: Decimal | None = Field(
        None, gt=0, max_digits=20, decimal_places=8)

    @model_validator(mode='before')
    @classmethod
    def require_quota_field(cls, value):
        if not isinstance(value, dict) or not value.keys() & {'daily_token_quota', 'daily_cost_quota_usd'}:
            raise ValueError('At least one quota setting must be provided.')
        return value


@router.get("/overview")
async def get_ai_metrics_overview(user: dict = Depends(require_admin_role)) -> dict[str, Any]:
    """Ringkasan metrik global aktivitas kueri AI dan efisiensi sistem."""
    pool = await get_core_pool()

    row = await pool.fetchrow("""
        SELECT
            COUNT(*) AS total_queries,
            COUNT(*) FILTER (WHERE status = 'success') AS total_success,
            COUNT(*) FILTER (WHERE status = 'error') AS total_error,
            COUNT(*) FILTER (WHERE status = 'rejected') AS total_rejected,
            COUNT(*) FILTER (
                WHERE status = 'success' AND (
                    ai_json_filter->'trace'->>'memory_lookup' = 'HIT'
                    OR ai_json_filter->>'source' = 'memory'
                )
            ) AS memory_hits,
            COUNT(*) FILTER (
                WHERE created_at >= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Jakarta')::date::timestamp AT TIME ZONE 'Asia/Jakarta' AND status = 'success'
            ) AS today_success,
            COUNT(*) FILTER (
                WHERE created_at >= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Jakarta')::date::timestamp AT TIME ZONE 'Asia/Jakarta'
            ) AS today_total,
            COALESCE(AVG(execution_time_ms) FILTER (WHERE execution_time_ms IS NOT NULL AND status = 'success'), 0) AS avg_latency_ms
        FROM audit_logs
    """)

    total_queries = row["total_queries"] if row else 0
    total_success = row["total_success"] if row else 0
    total_error = row["total_error"] if row else 0
    total_rejected = row["total_rejected"] if row else 0
    memory_hits = row["memory_hits"] if row else 0
    today_total = row["today_total"] if row else 0
    today_success = row["today_success"] if row else 0
    avg_latency = round(float(row["avg_latency_ms"]), 1) if row else 0.0

    measured = await pool.fetchrow("""SELECT COALESCE(SUM(total_tokens),0)::bigint AS reported_tokens,
        COALESCE(SUM(estimated_tokens) FILTER (WHERE total_tokens IS NULL),0)::bigint AS fallback_tokens,
        COUNT(*) FILTER (WHERE total_tokens IS NULL) AS unknown_calls FROM ai_usage_calls""")
    llm_queries = max(0, total_success - memory_hits)
    tokens_estimated = (measured or {}).get('reported_tokens',0) + (measured or {}).get('fallback_tokens',0)
    tokens_saved = 0  # Historical memory savings were never measured.

    # Kesehatan penjaga ringkasan & ulangan otomatis (jendela 7 hari terakhir).
    guard = await pool.fetchrow("""
        SELECT
            COUNT(*) AS total,
            COUNT(*) FILTER (WHERE ai_json_filter->'summary_validation'->>'decision' = 'accepted') AS accepted,
            COUNT(*) FILTER (WHERE ai_json_filter->'summary_validation'->>'decision' = 'rejected') AS rejected
        FROM audit_logs
        WHERE created_at >= CURRENT_TIMESTAMP - INTERVAL '7 days'
          AND ai_json_filter->'summary_validation' IS NOT NULL
    """)
    alasan_penolakan = await pool.fetch("""
        SELECT ai_json_filter->'summary_validation'->>'reason' AS reason, COUNT(*) AS jumlah
        FROM audit_logs
        WHERE created_at >= CURRENT_TIMESTAMP - INTERVAL '7 days'
          AND ai_json_filter->'summary_validation'->>'decision' = 'rejected'
        GROUP BY 1 ORDER BY jumlah DESC LIMIT 5
    """)
    ulangan = await pool.fetchrow("""
        SELECT
            COUNT(*) FILTER (WHERE (ai_json_filter->'retry') IS NOT NULL
                             AND ai_json_filter->'retry' <> '{}'::jsonb) AS dicoba,
            COUNT(*) FILTER (WHERE ai_json_filter->'retry'->>'recovered' = 'true') AS berhasil,
            COUNT(*) FILTER (WHERE ai_json_filter ? 'tab_retry') AS fanout_dicoba
        FROM audit_logs
        WHERE created_at >= CURRENT_TIMESTAMP - INTERVAL '7 days'
    """)

    total_dinilai = int((guard or {}).get("total") or 0)
    ringkasan_diterima = int((guard or {}).get("accepted") or 0)
    ringkasan_ditolak = int((guard or {}).get("rejected") or 0)
    retry_dicoba = int((ulangan or {}).get("dicoba") or 0)
    retry_berhasil = int((ulangan or {}).get("berhasil") or 0)

    success_rate = round((total_success / total_queries * 100), 1) if total_queries > 0 else 100.0

    return {
        "total_queries": total_queries,
        "total_success": total_success,
        "total_error": total_error,
        "total_rejected": total_rejected,
        "memory_hits": memory_hits,
        "llm_queries": llm_queries,
        "tokens_estimated": tokens_estimated,
        "reported_tokens": (measured or {}).get("reported_tokens",0),
        "fallback_tokens": (measured or {}).get("fallback_tokens",0),
        "unknown_calls": (measured or {}).get("unknown_calls",0),
        "token_source": "usage_ledger",
        "tokens_saved": tokens_saved,
        "today_total": today_total,
        "today_success": today_success,
        "avg_latency_ms": avg_latency,
        "success_rate": success_rate,
        "summary_validation": {
            "window_days": 7,
            "total": total_dinilai,
            "accepted": ringkasan_diterima,
            "rejected": ringkasan_ditolak,
            "accept_rate": (round(ringkasan_diterima / total_dinilai * 100, 1)
                            if total_dinilai else None),
            "top_rejection_reasons": [
                {"reason": baris["reason"] or "(tanpa alasan)", "count": int(baris["jumlah"])}
                for baris in alasan_penolakan],
        },
        "guard_retries": {
            "window_days": 7,
            "attempted": retry_dicoba,
            "recovered": retry_berhasil,
            "recovery_rate": (round(retry_berhasil / retry_dicoba * 100, 1)
                              if retry_dicoba else None),
            "fanout_queries_with_tab_retry": int((ulangan or {}).get("fanout_dicoba") or 0),
        },
    }


@router.get("/timeline")
async def get_ai_metrics_timeline(
    days: int = Query(7, ge=1, le=90, description="Jumlah hari ke belakang"),
    user: dict = Depends(require_admin_role)
) -> dict[str, Any]:
    """Data deret waktu harian untuk grafik tren kueri dan penggunaan token."""
    pool = await get_core_pool()

    local_today = datetime.now(LOCAL_ZONE).date()
    start_date = local_today - timedelta(days=days - 1)

    rows = await pool.fetch("""
        SELECT
            (created_at AT TIME ZONE 'Asia/Jakarta')::date AS query_date,
            COUNT(*) AS total_queries,
            COUNT(*) FILTER (WHERE status = 'success') AS success_queries,
            COUNT(*) FILTER (
                WHERE status = 'success' AND (
                    ai_json_filter->'trace'->>'memory_lookup' = 'HIT'
                    OR ai_json_filter->>'source' = 'memory'
                )
            ) AS memory_hits,
            COUNT(*) FILTER (
                WHERE status = 'success' AND (
                    ai_json_filter->'trace'->>'memory_lookup' = 'MISS'
                    OR ai_json_filter->'trace'->>'memory_lookup' IS NULL
                )
            ) AS llm_queries
        FROM audit_logs
        WHERE created_at >= $1::date::timestamp AT TIME ZONE 'Asia/Jakarta'
        GROUP BY (created_at AT TIME ZONE 'Asia/Jakarta')::date
        ORDER BY query_date ASC
    """, start_date)

    data_map = {r["query_date"]: r for r in rows}
    usage_rows = await pool.fetch("""SELECT (created_at AT TIME ZONE 'Asia/Jakarta')::date AS query_date,
        COALESCE(SUM(total_tokens),0)::bigint AS reported_tokens,
        COALESCE(SUM(estimated_tokens) FILTER (WHERE total_tokens IS NULL),0)::bigint AS fallback_tokens
        FROM ai_usage_calls WHERE created_at >= $1::date::timestamp AT TIME ZONE 'Asia/Jakarta'
        GROUP BY 1""",start_date)
    usage_map = {r['query_date']:r for r in usage_rows}

    # Generate complete timeline including days with 0 queries
    timeline = []
    curr = start_date
    end = local_today

    while curr <= end:
        r = data_map.get(curr)
        total = r["total_queries"] if r else 0
        success = r["success_queries"] if r else 0
        mem = r["memory_hits"] if r else 0
        llm = r["llm_queries"] if r else 0
        measured_day = usage_map.get(curr,{})
        est_tokens = measured_day.get('reported_tokens',0) + measured_day.get('fallback_tokens',0)
        saved_tokens = 0

        timeline.append({
            "date": curr.isoformat(),
            "formatted_date": curr.strftime("%d %b"),
            "total_queries": total,
            "success_queries": success,
            "memory_hits": mem,
            "llm_queries": llm,
            "estimated_tokens": est_tokens,
            "reported_tokens": measured_day.get('reported_tokens',0),
            "fallback_tokens": measured_day.get('fallback_tokens',0),
            "saved_tokens": saved_tokens,
        })
        curr += timedelta(days=1)

    return {
        "days": days,
        "timeline": timeline,
    }


@router.get("/branch-usage")
async def get_branch_usage(user: dict = Depends(require_admin_role)) -> dict[str, Any]:
    """Status utilisasi kuota token harian per cabang dealer."""
    pool = await get_core_pool()

    rows = await pool.fetch("""
        SELECT
            t.branch_code,
            COALESCE(b.name, t.branch_code) AS branch_name,
            COALESCE(c.name, '-') AS company_name,
            t.daily_token_quota,
            t.daily_cost_quota_usd::text AS daily_cost_quota_usd,
            t.is_active,
            (SELECT COALESCE(SUM(total_tokens),0) FROM ai_usage_calls u
                WHERE u.branch_code=t.branch_code AND u.created_at >= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Jakarta')::date::timestamp AT TIME ZONE 'Asia/Jakarta') AS reported_tokens,
            (SELECT COALESCE(SUM(estimated_tokens),0) FROM ai_usage_calls u
                WHERE u.branch_code=t.branch_code AND u.total_tokens IS NULL AND u.created_at >= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Jakarta')::date::timestamp AT TIME ZONE 'Asia/Jakarta') AS fallback_tokens,
            (SELECT COUNT(*) FROM ai_usage_calls u WHERE u.branch_code=t.branch_code AND u.total_tokens IS NULL
                AND u.created_at >= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Jakarta')::date::timestamp AT TIME ZONE 'Asia/Jakarta') AS unknown_calls,
            (SELECT COALESCE(SUM(estimated_cost),0)::text FROM ai_usage_calls u WHERE u.branch_code=t.branch_code
                AND u.currency='USD' AND u.estimated_cost IS NOT NULL
                AND u.created_at >= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Jakarta')::date::timestamp AT TIME ZONE 'Asia/Jakarta') AS today_cost_usd,
            (SELECT COUNT(*) FROM ai_usage_calls u WHERE u.branch_code=t.branch_code
                AND (u.currency IS DISTINCT FROM 'USD' OR u.estimated_cost IS NULL)
                AND u.created_at >= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Jakarta')::date::timestamp AT TIME ZONE 'Asia/Jakarta') AS usd_unknown_calls,
            (
                SELECT COUNT(*)
                FROM audit_logs al
                WHERE al.branch_code = t.branch_code
                  AND al.created_at >= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Jakarta')::date::timestamp AT TIME ZONE 'Asia/Jakarta'
                  AND al.status = 'success'
                  AND (
                      al.ai_json_filter->'trace'->>'memory_lookup' = 'MISS'
                      OR al.ai_json_filter->'trace'->>'memory_lookup' IS NULL
                  )
            ) AS today_llm_queries,
            (
                SELECT COUNT(*)
                FROM audit_logs al
                WHERE al.branch_code = t.branch_code
                  AND al.created_at >= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Jakarta')::date::timestamp AT TIME ZONE 'Asia/Jakarta'
            ) AS today_total_queries,
            (
                SELECT COUNT(*)
                FROM audit_logs al
                WHERE al.branch_code = t.branch_code
            ) AS all_time_queries,
            (
                SELECT MAX(al.created_at)
                FROM audit_logs al
                WHERE al.branch_code = t.branch_code
            ) AS last_active_at
        FROM tenants t
        LEFT JOIN branches b ON b.code = t.branch_code
        LEFT JOIN companies c ON c.code = b.company_code
        ORDER BY t.branch_code ASC
    """)

    branches = []
    for r in rows:
        quota = r["daily_token_quota"]
        usd_quota = r.get('daily_cost_quota_usd')
        today_llm = r["today_llm_queries"] or 0
        today_tokens_used = r.get('reported_tokens',0) + r.get('fallback_tokens',0)
        today_cost_usd = Decimal(r.get('today_cost_usd') or '0')
        token_pct = round((today_tokens_used / quota * 100), 1) if quota is not None and quota > 0 else None
        usd_pct = round(float(today_cost_usd / Decimal(usd_quota) * 100), 1) if usd_quota is not None and Decimal(usd_quota) > 0 else None
        pct = max((value for value in (token_pct, usd_pct) if value is not None), default=0.0)

        if pct >= 100.0:
            status = "exceeded"
        elif pct >= 85.0:
            status = "critical"
        elif pct >= 65.0:
            status = "warning"
        else:
            status = "ok"

        branches.append({
            "branch_code": r["branch_code"],
            "branch_name": r["branch_name"],
            "company_name": r["company_name"],
            "daily_token_quota": quota,
            "today_tokens_used": today_tokens_used,
            "remaining_tokens": max(0,quota-today_tokens_used) if quota is not None and quota > 0 else None,
            "daily_cost_quota_usd": str(usd_quota) if usd_quota is not None else None,
            "today_cost_usd": str(today_cost_usd),
            "remaining_cost_usd": str(max(Decimal(0), Decimal(usd_quota)-today_cost_usd)) if usd_quota is not None else None,
            "usd_unknown_calls": r.get('usd_unknown_calls',0),
            "usd_cost_complete": r.get('usd_unknown_calls',0) == 0,
            "token_quota_percentage": token_pct,
            "usd_quota_percentage": usd_pct,
            "reported_tokens": r.get("reported_tokens",0),
            "fallback_tokens": r.get("fallback_tokens",0),
            "unknown_calls": r.get("unknown_calls",0),
            "today_llm_queries": today_llm,
            "today_total_queries": r["today_total_queries"] or 0,
            "all_time_queries": r["all_time_queries"] or 0,
            "quota_percentage": pct,
            "status": status,
            "is_active": r["is_active"],
            "last_active_at": r["last_active_at"].isoformat() if r["last_active_at"] else None,
        })

    return {"branches": branches}


@router.patch("/branch-quota/{branch_code}")
@audit_admin("branch-quota", target="branch_code", branch="branch_code")
async def update_branch_quota(
    branch_code: str,
    payload: UpdateQuotaRequest,
    user: dict = Depends(require_admin_role),
) -> dict[str, Any]:
    """Memperbarui batas token dan/atau estimasi USD harian tenant."""
    pool = await get_core_pool()

    existing = await pool.fetchrow(
        "SELECT branch_code FROM tenants WHERE branch_code = $1",
        branch_code
    )
    if not existing:
        raise HTTPException(
            status_code=404,
            detail=f"Cabang/tenant dengan kode '{branch_code}' tidak ditemukan"
        )

    await pool.execute(
        """
        UPDATE tenants
        SET daily_token_quota = CASE WHEN $1 THEN $2 ELSE daily_token_quota END,
            daily_cost_quota_usd = CASE WHEN $3 THEN $4::numeric ELSE daily_cost_quota_usd END,
            updated_at = CURRENT_TIMESTAMP
        WHERE branch_code = $5
        """,
        'daily_token_quota' in payload.model_fields_set, payload.daily_token_quota,
        'daily_cost_quota_usd' in payload.model_fields_set, payload.daily_cost_quota_usd,
        branch_code
    )

    logger.info("Admin %s memperbarui batas pemakaian AI tenant %s",
                user.get("username"), branch_code)

    result = {
        "success": True,
        "branch_code": branch_code,
        "message": f"Batas pemakaian AI harian tenant '{branch_code}' berhasil diperbarui.",
    }
    if 'daily_token_quota' in payload.model_fields_set:
        result['daily_token_quota'] = payload.daily_token_quota
    if 'daily_cost_quota_usd' in payload.model_fields_set:
        result['daily_cost_quota_usd'] = str(payload.daily_cost_quota_usd) if payload.daily_cost_quota_usd is not None else None
    return result
