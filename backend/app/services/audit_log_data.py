"""Pencarian dan detail audit log untuk router `admin/audit_logs` (review 4.3, TD-17).

Pool diterima dari router (tes mengganti `get_core_pool` milik router). Klausa WHERE/ORDER disusun dari daftar
kolom tetap dan parameter $n; input pengguna tidak pernah disisipkan ke teks SQL.
"""
from __future__ import annotations

from app.services.audit_reporting import public_audit, result_state_sql
from app.services.galat_domain import PermintaanDitolak, TidakDitemukan


async def cari_log(pool, *, page, per_page, status, result_status, category, provider, q, branch_code,
                   branch_codes, company_code, bounds, parsed_from, parsed_to, sort_by, sort_dir) -> dict:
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
        raise PermintaanDitolak(f"sort_by tidak valid: {sort_by}")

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


async def opsi_log(pool) -> dict:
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


async def detail_log(pool, audit_id: int) -> dict:
    row=await pool.fetchrow("""SELECT al.*,u.username AS user_name,
        COALESCE(al.ai_json_filter->>'provider','') AS ai_provider,
        COALESCE(al.ai_json_filter->>'model','') AS ai_model,
        COALESCE(al.ai_json_filter->>'category',al.ai_json_filter->>'mode','data_query') AS log_category
        FROM audit_logs al LEFT JOIN users u ON u.id=al.user_id WHERE al.id = $1""",audit_id)
    if row is None: raise TidakDitemukan('Log tidak ditemukan.')
    return public_audit(row)
