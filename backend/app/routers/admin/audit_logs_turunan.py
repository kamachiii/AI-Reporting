"""Endpoint log turunan (Panggilan LLM, Query SQL: baris dibaca dari JSONB `audit_logs.ai_json_filter`) dan
Tindakan Admin (entri audit berkelas `admin`).

Wajib terdaftar SEBELUM `audit_logs` di `admin/__init__.py`: rute `/admin/audit-logs/{audit_id}` bertipe angka
akan menelan `/admin/audit-logs/llm`, `/sql`, dan `/admin` dan menjawab 422.
"""
from fastapi import APIRouter, Depends, Query

from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.core.security import require_platform_admin
from app.routers.admin._audit_param import bersihkan, nilai_sah, rentang
from app.services import audit_log_admin as svc_admin
from app.services import audit_log_turunan as svc
from app.services.audit_kelas import ID_LOG_MAKS, SUMBER_POLA

router = APIRouter(prefix="/admin", tags=["Admin - Audit Logs"])


@router.get("/audit-logs/llm")
async def get_audit_logs_llm(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=10, le=100),
    period: str | None = Query(None, pattern="^(today|month|year|all|custom)$"),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    branch_code: str | None = Query(None, max_length=100),
    branch_codes: list[str] | None = Query(None, max_length=1000),
    company_code: str | None = Query(None, min_length=1, max_length=100),
    q: str | None = Query(None),
    sumber: str = Query("pengguna", pattern=SUMBER_POLA),
    log: int | None = Query(None, ge=1, le=ID_LOG_MAKS),
    fase: list[str] | None = Query(None, max_length=10),
    hasil: list[str] | None = Query(None, max_length=10),
    provider: list[str] | None = Query(None, max_length=100),
    sort_by: str = Query("created_at"),
    sort_dir: str = Query("desc"),
    user: dict = Depends(require_platform_admin),
):
    bounds, parsed_from, parsed_to = rentang(period, date_from, date_to)
    fase = nilai_sah("fase", fase, svc.FASE_VALID)
    hasil = nilai_sah("hasil", hasil, svc.HASIL_VALID)
    pool = await get_core_pool()
    with galat_http():
        return await svc.cari_llm(
            pool, page=page, per_page=per_page, q=q, branch_code=branch_code, branch_codes=branch_codes,
            company_code=company_code, bounds=bounds, parsed_from=parsed_from, parsed_to=parsed_to,
            sumber=sumber, log=log, fase=fase, hasil=hasil, provider=bersihkan(provider),
            sort_by=sort_by, sort_dir=sort_dir)


@router.get("/audit-logs/sql")
async def get_audit_logs_sql(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=10, le=100),
    period: str | None = Query(None, pattern="^(today|month|year|all|custom)$"),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    branch_code: str | None = Query(None, max_length=100),
    branch_codes: list[str] | None = Query(None, max_length=1000),
    company_code: str | None = Query(None, min_length=1, max_length=100),
    q: str | None = Query(None),
    sumber: str = Query("pengguna", pattern=SUMBER_POLA),
    log: int | None = Query(None, ge=1, le=ID_LOG_MAKS),
    hasil: list[str] | None = Query(None, max_length=10),
    gerbang: list[str] | None = Query(None, max_length=20),
    sort_by: str = Query("created_at"),
    sort_dir: str = Query("desc"),
    user: dict = Depends(require_platform_admin),
):
    bounds, parsed_from, parsed_to = rentang(period, date_from, date_to)
    hasil = nilai_sah("hasil", hasil, svc.HASIL_SQL_VALID)
    gerbang = nilai_sah("gerbang", gerbang, svc.GERBANG_VALID)
    pool = await get_core_pool()
    with galat_http():
        return await svc.cari_sql(
            pool, page=page, per_page=per_page, q=q, branch_code=branch_code, branch_codes=branch_codes,
            company_code=company_code, bounds=bounds, parsed_from=parsed_from, parsed_to=parsed_to,
            sumber=sumber, log=log, hasil=hasil, gerbang=gerbang, sort_by=sort_by, sort_dir=sort_dir)


@router.get("/audit-logs/admin")
async def get_audit_logs_admin(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=10, le=100),
    period: str | None = Query(None, pattern="^(today|month|year|all|custom)$"),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    branch_code: str | None = Query(None, max_length=100),
    branch_codes: list[str] | None = Query(None, max_length=1000),
    company_code: str | None = Query(None, min_length=1, max_length=100),
    q: str | None = Query(None),
    aksi: list[str] | None = Query(None, max_length=100),
    result_status: list[str] | None = Query(None, max_length=5),
    sort_by: str = Query("created_at"),
    sort_dir: str = Query("desc"),
    user: dict = Depends(require_platform_admin),
):
    bounds, parsed_from, parsed_to = rentang(period, date_from, date_to)
    result_status = nilai_sah("result_status", result_status, svc_admin.RESULT_STATUS_VALID)
    pool = await get_core_pool()
    with galat_http():
        return await svc_admin.cari_admin(
            pool, page=page, per_page=per_page, q=q, branch_code=branch_code, branch_codes=branch_codes,
            company_code=company_code, bounds=bounds, parsed_from=parsed_from, parsed_to=parsed_to,
            aksi=bersihkan(aksi), result_status=result_status, sort_by=sort_by, sort_dir=sort_dir)
