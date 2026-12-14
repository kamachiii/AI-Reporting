"""Endpoints admin untuk Company & Branch.

SQL dan transaksi ada di `app.services.perusahaan_cabang_data` (review 4.3); router hanya mengurus auth, audit,
dan pemetaan galat domain ke HTTP.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
import logging

from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.core.security import require_platform_admin
from app.services import perusahaan_cabang_data as svc
from app.services.admin_audit import audit_admin

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin - Companies & Branches"])


class CompanyCreate(BaseModel):
    code: str
    name: str
    address: str = ""

class CompanyUpdate(BaseModel):
    name: str
    address: str = ""
    is_active: bool = True

class BranchCreate(BaseModel):
    code: str
    name: str
    company_code: str
    address: str = ""

class BranchUpdate(BaseModel):
    name: str
    address: str = ""
    is_active: bool = True

class BranchStatusUpdate(BaseModel):
    is_active: bool


@router.get("/companies")
async def get_companies(user: dict = Depends(require_platform_admin)):
    try:
        pool = await get_core_pool()
        return await svc.daftar_perusahaan(pool)
    except Exception as e:
        logger.error(f"Error fetching companies: {e}")
        raise HTTPException(status_code=500, detail="Gagal memuat perusahaan") from e

@router.post("/companies")
@audit_admin("company-create", target="payload.code")
async def create_company(payload: CompanyCreate, user: dict = Depends(require_platform_admin)):
    pool = await get_core_pool()
    with galat_http():
        await svc.buat_perusahaan(pool, payload.code, payload.name, payload.address)
    return {"message": "Perusahaan berhasil ditambahkan"}

@router.put("/companies/{code}")
@audit_admin("company-update", target="code")
async def update_company(code: str, payload: CompanyUpdate, user: dict = Depends(require_platform_admin)):
    """Update company metadata and its parent access gate only.

    Branch status is independent and is never changed by this operation.
    """
    pool = await get_core_pool()
    with galat_http():
        await svc.ubah_perusahaan(pool, code, payload.name, payload.address, payload.is_active)
    return {"message": "Perusahaan berhasil diperbarui"}

@router.delete("/companies/{code}")
@audit_admin("company-delete", target="code")
async def delete_company(code: str, user: dict = Depends(require_platform_admin)):
    """
    Hapus perusahaan + seluruh cabangnya secara transaksional.
    Menolak jika masih ada tenant terpasang pada cabang manapun.
    """
    pool = await get_core_pool()
    with galat_http():
        await svc.hapus_perusahaan(pool, code)
    return {"message": "Perusahaan berhasil dihapus"}

@router.get("/branches")
async def get_branches(user: dict = Depends(require_platform_admin)):
    try:
        pool = await get_core_pool()
        return await svc.daftar_cabang(pool)
    except Exception as e:
        logger.error(f"Error fetching branches: {e}")
        raise HTTPException(status_code=500, detail="Gagal memuat cabang") from e

@router.post("/branches")
@audit_admin("branch-create", target="payload.code")
async def create_branch(payload: BranchCreate, user: dict = Depends(require_platform_admin)):
    pool = await get_core_pool()
    with galat_http():
        await svc.buat_cabang(pool, payload.code, payload.name, payload.company_code, payload.address)
    return {"message": "Cabang berhasil ditambahkan"}

@router.put("/branches/{code}")
@audit_admin("branch-update", target="code")
async def update_branch(code: str, payload: BranchUpdate, user: dict = Depends(require_platform_admin)):
    pool = await get_core_pool()
    with galat_http():
        await svc.ubah_cabang(pool, code, payload.name, payload.address, payload.is_active)
    return {"message": "Cabang berhasil diperbarui"}

@router.put("/branches/{code}/status")
@audit_admin("branch-status", target="code")
async def set_branch_status(code: str, payload: BranchStatusUpdate, user: dict = Depends(require_platform_admin)):
    """Aktifkan/nonaktifkan satu cabang tanpa menyentuh data lainnya."""
    pool = await get_core_pool()
    with galat_http():
        await svc.ubah_status_cabang(pool, code, payload.is_active)
    return {"message": f"Cabang {code} berhasil {'diaktifkan' if payload.is_active else 'dinonaktifkan'}"}

@router.delete("/branches/{code}")
@audit_admin("branch-delete", target="code")
async def delete_branch(code: str, user: dict = Depends(require_platform_admin)):
    pool = await get_core_pool()
    with galat_http():
        await svc.hapus_cabang(pool, code)
    return {"message": "Cabang berhasil dihapus"}

@router.get("/branches-with-tenants")
async def get_branches_with_tenants(user: dict = Depends(require_platform_admin)):
    """Branch + metadata tenant (tanpa password) — dipakai TargetPicker scope tenant."""
    try:
        pool = await get_core_pool()
        return await svc.daftar_cabang_dengan_tenant(pool)
    except Exception as e:
        logger.error(f"Error fetching branches with tenants: {e}")
        return []
