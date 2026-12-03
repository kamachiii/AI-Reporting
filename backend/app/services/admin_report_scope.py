"""Shared, parameterized scope for admin monitoring, never tenant SQL."""
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from app.services.ai_usage import LOCAL_ZONE
from app.services.usage_reporting import usage_period_bounds

BRANCHES_WHERE = "($1::text[] IS NULL OR branch_code=ANY($1)) AND ($2::timestamptz IS NULL OR created_at >= $2) AND created_at < $3"


def report_bounds(period, date_from=None, date_to=None, now=None):
    if period != 'custom':
        if date_from or date_to:
            raise HTTPException(400, 'Tanggal khusus hanya dipakai untuk Rentang lain.')
        return usage_period_bounds(period, now)
    if not date_from or not date_to or date_from > date_to:
        raise HTTPException(400, 'Isi tanggal mulai dan akhir dengan urutan yang benar.')
    # Leave space for the inclusive end's following day.
    if date_to.year == 9999:
        raise HTTPException(400, 'Tanggal akhir terlalu besar.')
    start = datetime.combine(date_from, datetime.min.time(), LOCAL_ZONE)
    end = datetime.combine(date_to + timedelta(days=1), datetime.min.time(), LOCAL_ZONE)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


async def resolve_branches(connection, company_code=None, branch_codes=None, branch_code=None):
    """None means all; [] means an empty company, and must stay empty."""
    selected = sorted(set((branch_codes or []) + ([branch_code] if branch_code else [])))
    if any(not code.strip() or len(code) > 100 for code in selected):
        raise HTTPException(400, 'Kode cabang tidak valid.')
    if company_code and not await connection.fetchval('SELECT 1 FROM companies WHERE code=$1', company_code):
        raise HTTPException(404, 'Perusahaan tidak tersedia.')
    if not company_code and not selected:
        return None
    rows = await connection.fetch("""SELECT code FROM branches WHERE ($1::text IS NULL OR company_code=$1)
        UNION SELECT branch_code AS code FROM tenants WHERE $1::text IS NULL""", company_code)
    available = {row['code'] for row in rows}
    if any(code not in available for code in selected):
        raise HTTPException(400, 'Cabang tidak tersedia atau bukan bagian perusahaan yang dipilih.')
    return selected if selected else sorted(available)


async def tenant_ada(connection, branch_code) -> bool:
    """Dipindah dari router admin/ai_metrics (review 4.3)."""
    return bool(await connection.fetchval('SELECT 1 FROM tenants WHERE branch_code=$1',branch_code))
