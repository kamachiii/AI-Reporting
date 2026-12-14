"""Endpoint audit log — query riwayat query AI user.

SQL ada di `app.services.audit_log_data` (review 4.3); router memvalidasi filter tanggal/status.
"""
import logging
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query, Path
from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.core.security import require_platform_admin
from app.services import audit_log_data as svc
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
    sumber: str = Query('pengguna',pattern='^(pengguna|uji|semua)$'),
    q: str | None = Query(None),
    branch_code: str | None = Query(None,max_length=100),
    branch_codes: list[str] | None = Query(None,max_length=1000),
    company_code: str | None = Query(None,min_length=1,max_length=100),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    sort_by: str = Query("created_at"),
    sort_dir: str = Query("desc"),
    user: dict = Depends(require_platform_admin),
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
    with galat_http():
        return await svc.cari_log(
            pool, page=page, per_page=per_page, status=status, result_status=result_status, category=category,
            provider=provider, q=q, branch_code=branch_code, branch_codes=branch_codes, company_code=company_code,
            bounds=bounds, parsed_from=parsed_from, parsed_to=parsed_to, sort_by=sort_by, sort_dir=sort_dir,
            sumber=sumber)


@router.get('/audit-logs/options')
async def audit_log_options(user: dict=Depends(require_platform_admin)):
    pool=await get_core_pool()
    return await svc.opsi_log(pool)


@router.get('/audit-logs/{audit_id}')
async def audit_log_detail(audit_id: int=Path(...,ge=1),user: dict=Depends(require_platform_admin)):
    pool=await get_core_pool()
    with galat_http():
        return await svc.detail_log(pool, audit_id)
