"""Endpoint log turunan (Panggilan LLM): baris dibaca dari JSONB `audit_logs.ai_json_filter`.

Wajib terdaftar SEBELUM `audit_logs` di `admin/__init__.py`: rute `/admin/audit-logs/{audit_id}` bertipe angka
akan menelan `/admin/audit-logs/llm` dan menjawab 422.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.core.security import require_platform_admin
from app.services import audit_log_turunan as svc
from app.services.admin_report_scope import report_bounds

router = APIRouter(prefix="/admin", tags=["Admin - Audit Logs"])


def _bersihkan(values):
    return list(dict.fromkeys(v.strip() for v in values or [] if v and v.strip()))


def _nilai_sah(nama: str, values, sah: tuple[str, ...]) -> list[str]:
    values = _bersihkan(values)
    if any(v not in sah for v in values):
        raise HTTPException(status_code=422, detail=f"Filter {nama} tidak valid.")
    return values


def _rentang(period, date_from, date_to):
    try:
        parsed_from = date.fromisoformat(date_from) if date_from else None
        parsed_to = date.fromisoformat(date_to) if date_to else None
    except ValueError:
        raise HTTPException(status_code=400, detail="Filter tanggal harus format YYYY-MM-DD")
    if parsed_from and parsed_to and parsed_from > parsed_to:
        raise HTTPException(status_code=400, detail="Tanggal mulai harus sebelum atau sama dengan tanggal akhir")
    if parsed_to and parsed_to.year == 9999:
        raise HTTPException(status_code=400, detail="Tanggal akhir terlalu besar.")
    bounds = report_bounds(period, parsed_from, parsed_to) if period else None
    return bounds, parsed_from, parsed_to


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
    sumber: str = Query("pengguna", pattern="^(pengguna|uji|semua)$"),
    log: int | None = Query(None, ge=1),
    fase: list[str] | None = Query(None, max_length=10),
    hasil: list[str] | None = Query(None, max_length=10),
    provider: list[str] | None = Query(None, max_length=100),
    sort_by: str = Query("created_at"),
    sort_dir: str = Query("desc"),
    user: dict = Depends(require_platform_admin),
):
    bounds, parsed_from, parsed_to = _rentang(period, date_from, date_to)
    fase = _nilai_sah("fase", fase, svc.FASE_VALID)
    hasil = _nilai_sah("hasil", hasil, svc.HASIL_VALID)
    pool = await get_core_pool()
    with galat_http():
        return await svc.cari_llm(
            pool, page=page, per_page=per_page, q=q, branch_code=branch_code, branch_codes=branch_codes,
            company_code=company_code, bounds=bounds, parsed_from=parsed_from, parsed_to=parsed_to,
            sumber=sumber, log=log, fase=fase, hasil=hasil, provider=_bersihkan(provider),
            sort_by=sort_by, sort_dir=sort_dir)
