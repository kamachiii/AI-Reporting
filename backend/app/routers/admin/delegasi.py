"""Admin sistem: delegasi wewenang (admin platform & admin perusahaan).

Bentuk tabel mengikuti sistem PKL hasil restore (platform_admins &
company_admin_assignments) — lihat migrasi 033. Hanya admin sistem yang
boleh mengangkat/mencabut; pengangkatan admin platform sendiri (root)
hanya oleh akun role 'admin'. SQL, transaksi, dan audit wajib ada di `app.services.delegasi_admin`
(review 4.3); router memeriksa hak root dan memetakan galat.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.core.security import require_platform_admin
from app.services import delegasi_admin as svc
from app.services.admin_audit import catat_admin

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin - Delegasi"])


# Satu helper audit admin untuk semua router (review 2.5).
_audit = catat_admin


class PlatformAdminBuat(BaseModel):
    user_id: int


class CompanyAdminBuat(BaseModel):
    user_id: int
    company_code: str = Field(min_length=1, max_length=32)
    # Wilayah admin. Kosong = admin perusahaan (seluruh cabang perusahaannya);
    # terisi = admin cabang (tepat cabang-cabang itu). Keputusan pemilik
    # 2026-11-16: keduanya peran yang sama, hanya wilayahnya berbeda.
    branch_codes: list[str] = Field(default_factory=list)


@router.get("/platform-admins")
async def daftar_platform_admin(user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    baris = await svc.daftar_platform_admin(pool)
    return {"items": [dict(row) for row in baris]}


_SQL_KUNCI_TARGET = svc.SQL_KUNCI_TARGET  # nama lama


@router.post("/platform-admins", status_code=201)
async def angkat_platform_admin(payload: PlatformAdminBuat,
                                user=Depends(require_platform_admin)):
    if not user.get("is_root_admin"):
        raise HTTPException(
            status_code=403,
            detail="Hanya akun admin utama yang boleh mengangkat admin platform.")
    pool = await get_core_pool()
    with galat_http():
        username = await svc.angkat_platform_admin(pool, user, payload.user_id)
    return {"user_id": payload.user_id, "username": username,
            "is_active": True}


@router.delete("/platform-admins/{user_id}")
async def cabut_platform_admin(user_id: int, user=Depends(require_platform_admin)):
    if not user.get("is_root_admin"):
        raise HTTPException(
            status_code=403,
            detail="Hanya akun admin utama yang boleh mencabut admin platform.")
    pool = await get_core_pool()
    with galat_http():
        await svc.cabut_platform_admin(pool, user, user_id)
    return {"user_id": user_id, "is_active": False}


@router.get("/company-admins")
async def daftar_company_admin(company_code: str | None = None,
                               user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    baris = await svc.daftar_company_admin(pool, company_code)
    return {"items": [dict(row) for row in baris]}


@router.post("/company-admins", status_code=201)
async def angkat_company_admin(payload: CompanyAdminBuat,
                               user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    with galat_http():
        username, wilayah = await svc.angkat_company_admin(
            pool, user, payload.user_id, payload.company_code, payload.branch_codes)
    return {"user_id": payload.user_id, "username": username,
            "company_code": payload.company_code, "is_active": True,
            "branch_codes": wilayah}


@router.delete("/company-admins/{user_id}/{company_code}")
async def cabut_company_admin(user_id: int, company_code: str,
                              user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    with galat_http():
        await svc.cabut_company_admin(pool, user, user_id, company_code)
    return {"user_id": user_id, "company_code": company_code, "is_active": False}
