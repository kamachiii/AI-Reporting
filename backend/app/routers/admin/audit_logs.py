"""Endpoint audit log — query riwayat query AI user."""
import logging
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query, Path
from app.core.database import get_core_pool
from app.core.security import require_admin_role
from app.services.audit_reporting import result_state_sql,public_audit
from app.services.admin_report_scope import report_bounds

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin - Audit Logs"])


def _clean_filter_values(values):
    return list(dict.fromkeys(value.strip() for value in values or [] if value and value.strip()))


@router.get("/audit-logs")
async def get_audit_logs(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=10, le=100),
    status: list[str] | None = Query(None,max_length=100),
    result_status: list[str] | None = Query(None,max_length=5),
    period: str | None = Query(None,pattern='^(today|month|year|all|custom)$'),
    category: list[str] | None = Query(None,max_length=100),
    provider: list[str] | None = Query(None,max_length=100),
    q: str | None = Query(None),
    branch_code: str | None = Query(None,max_length=100),
    branch_codes: list[str] | None = Query(None,max_length=1000),
    company_code: str | None = Query(None,min_length=1,max_length=100),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    sort_by: str = Query("created_at"),
    sort_dir: str = Query("desc"),
    user: dict = Depends(require_admin_role),
):
    # asyncpg menolak string utk parameter ::date — parse & validasi di sini
    try:
        parsed_from = date.fromisoformat(date_from) if date_from else None
        parsed_to = date.fromisoformat(date_to) if date_to else None
    except ValueError:
        raise HTTPException(status_code=400, detail="Filter tanggal harus format YYYY-MM-DD")
    if parsed_from and parsed_to and parsed_from > parsed_to:
        raise HTTPException(status_code=400, detail="Tanggal mulai harus sebelum atau sama dengan tanggal akhir")
    if parsed_to and parsed_to.year==9999:
        raise HTTPException(status_code=400,detail='Tanggal akhir terlalu besar.')
    bounds=report_bounds(period,parsed_from,parsed_to) if period else None
    status=_clean_filter_values(status)
    result_status=_clean_filter_values(result_status)
    category=_clean_filter_values(category)
    provider=_clean_filter_values(provider)
    allowed_result_statuses={'success','partial','error','rejected','other'}
    if any(value not in allowed_result_statuses for value in result_status):
        raise HTTPException(status_code=422,detail='Filter status hasil tidak valid.')

    pool = await get_core_pool()
    where = []
    params = []
    idx = 1

    if company_code or branch_codes is not None:
        from app.services.admin_report_scope import resolve_branches
        selected=await resolve_branches(pool,company_code,branch_codes,branch_code)
        where.append(f"al.branch_code = ANY(${idx}::text[])")
        params.append(selected)
        idx += 1
    elif branch_code:
        where.append(f"al.branch_code = ${idx}")
        params.append(branch_code)
        idx += 1

    if status:
        where.append(f"al.status = ANY(${idx}::text[])")
        params.append(status)
        idx += 1
    if result_status:
        where.append(f"({result_state_sql('al')}) = ANY(${idx}::text[])")
        params.append(result_status)
        idx += 1
    if category:
        where.append(f"COALESCE(al.ai_json_filter->>'category', al.ai_json_filter->>'mode', 'data_query') = ANY(${idx}::text[])")
        params.append(category)
        idx += 1
    if provider:
        where.append(f"al.ai_json_filter->>'provider' ILIKE ANY(${idx}::text[])")
        params.append([f"%{value}%" for value in provider])
        idx += 1
    if q:
        # escape wildcard LIKE agar %/_ dari user tidak mengubah semantik pencarian
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{escaped}%"
        where.append(
            f"(u.username ILIKE ${idx} OR al.branch_code ILIKE ${idx} "
            f"OR COALESCE(al.prompt_text, '') ILIKE ${idx} "
            f"OR COALESCE(al.ai_json_filter->>'provider', '') ILIKE ${idx} "
            f"OR COALESCE(al.ai_json_filter->>'model', '') ILIKE ${idx})"
        )
        params.append(like)
        idx += 1
    if bounds:
        start,end=bounds
        if start:
            where.append(f"al.created_at >= ${idx}::timestamptz")
            params.append(start)
            idx += 1
        where.append(f"al.created_at < ${idx}::timestamptz")
        params.append(end)
        idx += 1
    if not bounds and parsed_from:
        where.append(f"al.created_at >= ${idx}::date::timestamp AT TIME ZONE 'Asia/Jakarta'")
        params.append(parsed_from)
        idx += 1
    if not bounds and parsed_to:
        where.append(f"al.created_at < (${idx}::date + interval '1 day') AT TIME ZONE 'Asia/Jakarta'")
        params.append(parsed_to)
        idx += 1

    where_clause = "WHERE " + " AND ".join(where) if where else ""

    # JOIN users ikut dihitung agar filter q (username) konsisten dengan data query
    count_sql = (
        f"SELECT COUNT(*) FROM audit_logs al "
        f"LEFT JOIN users u ON u.id = al.user_id {where_clause}"
    )
    total = await pool.fetchval(count_sql, *params)

    allowed_sorts = {
        "created_at": "al.created_at",
        "user_name": "u.username",
        "branch_code": "al.branch_code",
        "execution_time_ms": "al.execution_time_ms",
        "status": "al.status",
        "ai_provider": "al.ai_json_filter->>'provider'",
        "log_category": "COALESCE(al.ai_json_filter->>'category', al.ai_json_filter->>'mode', 'data_query')",
    }
    col_sql = allowed_sorts.get(sort_by)
    if not col_sql:
        raise HTTPException(status_code=400, detail=f"sort_by tidak valid: {sort_by}")

    dir_sql = "ASC" if str(sort_dir).lower() == "asc" else "DESC"
    # Unknown admin-operation durations are not the longest measured queries.
    null_order = ' NULLS LAST' if sort_by=='execution_time_ms' and dir_sql=='DESC' else ''

    offset = (page - 1) * per_page
    data_sql = f"""
        SELECT al.id, al.user_id, al.branch_code, al.prompt_text,
               al.ai_json_filter, al.generated_sql, al.execution_time_ms,
               al.status, al.error_message, al.created_at,
               u.username AS user_name,
               COALESCE(al.ai_json_filter->>'provider', '') AS ai_provider,
               COALESCE(al.ai_json_filter->>'model', '') AS ai_model,
               COALESCE(al.ai_json_filter->>'category', al.ai_json_filter->>'mode', 'data_query') AS log_category
        FROM audit_logs al
        LEFT JOIN users u ON u.id = al.user_id
        {where_clause}
        ORDER BY {col_sql} {dir_sql}{null_order}, al.id DESC
        LIMIT ${idx} OFFSET ${idx + 1}
    """
    rows = await pool.fetch(data_sql, *params, per_page, offset)

    return {
        "data": [public_audit(r) for r in rows],
        "total": total,
        "page": page,
        "per_page": per_page,
    }


@router.get('/audit-logs/options')
async def audit_log_options(user: dict=Depends(require_admin_role)):
    pool=await get_core_pool()
    # Metadata from the local core only, never test/open a tenant connection.
    branches=await pool.fetch('''SELECT COALESCE(b.code,t.branch_code) AS branch_code,
        COALESCE(b.name,t.branch_code) AS branch_name,COALESCE(t.is_active,b.is_active) AS is_active,
        b.company_code,c.name AS company_name FROM branches b FULL JOIN tenants t ON t.branch_code=b.code
        LEFT JOIN companies c ON c.code=b.company_code ORDER BY 1''')
    companies=await pool.fetch('SELECT code,name,is_active FROM companies ORDER BY name,code')
    providers=await pool.fetch("""SELECT DISTINCT ai_json_filter->>'provider' AS value FROM audit_logs
        WHERE COALESCE(ai_json_filter->>'provider','') <> '' ORDER BY value""")
    categories=await pool.fetch("""SELECT DISTINCT COALESCE(ai_json_filter->>'category',ai_json_filter->>'mode','data_query') AS value
        FROM audit_logs ORDER BY value""")
    return {'branch_options':[dict(row) for row in branches],'company_options':[dict(row) for row in companies],
            'providers':[row['value'] for row in providers],'categories':[row['value'] for row in categories]}


@router.get('/audit-logs/{audit_id}')
async def audit_log_detail(audit_id: int=Path(...,ge=1),user: dict=Depends(require_admin_role)):
    pool=await get_core_pool()
    row=await pool.fetchrow("""SELECT al.*,u.username AS user_name,
        COALESCE(al.ai_json_filter->>'provider','') AS ai_provider,
        COALESCE(al.ai_json_filter->>'model','') AS ai_model,
        COALESCE(al.ai_json_filter->>'category',al.ai_json_filter->>'mode','data_query') AS log_category
        FROM audit_logs al LEFT JOIN users u ON u.id=al.user_id WHERE al.id = $1""",audit_id)
    if row is None: raise HTTPException(404,'Log tidak ditemukan.')
    return public_audit(row)
