"""Endpoint audit log — query riwayat query AI user.

SQL ada di `app.services.audit_log_data` (review 4.3); router memvalidasi filter tanggal/status.
"""
import logging
from fastapi import APIRouter, Depends, HTTPException, Query, Path
from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.core.security import require_platform_admin
from app.routers.admin._audit_param import PERIODE_POLA, bersihkan, rentang
from app.services import audit_log_data as svc
from app.services.audit_kelas import ID_LOG_MAKS, SUMBER_POLA
from app.services.audit_log_admin import RESULT_STATUS_VALID

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin - Audit Logs"])


@router.get("/audit-logs")
async def get_audit_logs(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=10, le=100),
    status: list[str] | None = Query(None,max_length=100),
    result_status: list[str] | None = Query(None,max_length=5),
    period: str | None = Query(None,pattern=PERIODE_POLA),
    category: list[str] | None = Query(None,max_length=100),
    provider: list[str] | None = Query(None,max_length=100),
    sumber: str = Query('pengguna',pattern=SUMBER_POLA),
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
    bounds, parsed_from, parsed_to = rentang(period, date_from, date_to)
    status=bersihkan(status)
    result_status=bersihkan(result_status)
    category=bersihkan(category)
    provider=bersihkan(provider)
    if any(value not in RESULT_STATUS_VALID for value in result_status):
        raise HTTPException(status_code=422,detail='Filter status hasil tidak valid.')

    pool = await get_core_pool()
    with galat_http():
        return await svc.cari_log(
            pool, page=page, per_page=per_page, status=status, result_status=result_status, category=category,
            provider=provider, q=q, branch_code=branch_code, branch_codes=branch_codes, company_code=company_code,
            bounds=bounds, parsed_from=parsed_from, parsed_to=parsed_to, sort_by=sort_by, sort_dir=sort_dir,
            sumber=sumber)


@router.get('/audit-logs/options')
async def audit_log_options(bagian: str=Query('semua',pattern='^(semua|cabang)$'),user: dict=Depends(require_platform_admin)):
    pool=await get_core_pool()
    return await svc.opsi_log(pool,bagian)


@router.get('/audit-logs/{audit_id}')
async def audit_log_detail(audit_id: int=Path(...,ge=1,le=ID_LOG_MAKS),user: dict=Depends(require_platform_admin)):
    pool=await get_core_pool()
    with galat_http():
        return await svc.detail_log(pool, audit_id)
