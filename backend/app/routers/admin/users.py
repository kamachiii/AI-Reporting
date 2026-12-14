from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
import logging

from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.core.security import require_platform_admin, hash_password
from app.services import pengguna_admin as svc
from app.services.admin_audit import audit_admin

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/users", tags=["Admin - Users"])

from app.services.role_guard import CHAT_ROLES

VALID_ROLES = svc.VALID_ROLES
SANDI_MINIMAL = svc.SANDI_MINIMAL


# ==========================================
# SCHEMAS
# ==========================================
class CompanyRoleAssignment(BaseModel):
    company_code: str = Field(min_length=1, max_length=50)
    role: str = Field(min_length=2, max_length=30)
    branch_codes: list[str] = Field(default_factory=list)

class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    email: EmailStr | None = None
    password: str = Field(min_length=svc.SANDI_MINIMAL)
    role: str = "user"
    branch_codes: list[str] = []
    company_roles: list[CompanyRoleAssignment] | None = None

class UserUpdate(BaseModel):
    email: EmailStr | None = None
    role: str | None = None
    # Password opsional saat update (kosong = tidak diubah)
    password: str | None = Field(default=None, min_length=svc.SANDI_MINIMAL)
    branch_codes: list[str] | None = None
    company_roles: list[CompanyRoleAssignment] | None = None

class UserStatusUpdate(BaseModel):
    is_active: bool


# ==========================================
# HELPERS
# ==========================================
async def _validate_role_and_branches(pool, role: str, branch_codes: list[str]):
    """Nama lama, aturannya sekarang satu di app.services.pengguna_admin."""
    await svc.validasi_role_dan_cabang(pool, role, branch_codes)

async def _replace_user_branches(conn, user_id: int, branch_codes: list[str]):
    await svc.ganti_cabang_pengguna(conn, user_id, branch_codes)

async def _count_active_admins(pool) -> int:
    return await svc.hitung_admin_aktif(pool)


def _penugasan(company_roles):
    return None if company_roles is None else [item.model_dump() for item in company_roles]


# ==========================================
# ENDPOINTS (SQL dan transaksi di app.services.pengguna_admin, review 4.3)
# ==========================================
@router.get("")
async def get_users(user: dict = Depends(require_platform_admin)):
    """Daftar semua user + cabang yang di-assign."""
    pool = await get_core_pool()
    return await svc.daftar_pengguna(pool)


@router.post("")
@audit_admin("user-create", target="payload.username")
async def create_user(payload: UserCreate, user: dict = Depends(require_platform_admin)):
    svc.periksa_sandi(payload.password, wajib=True)
    pool = await get_core_pool()
    await svc.pastikan_boleh_menyentuh_root(pool, user, role_baru=payload.role)
    new_id = await svc.buat_pengguna(
        pool, username=payload.username, password=payload.password, email=payload.email,
        role=payload.role, branch_codes=payload.branch_codes, company_roles=_penugasan(payload.company_roles))
    return {"message": f"User '{payload.username}' berhasil dibuat", "user_id": new_id}


@router.put("/{user_id}")
@audit_admin("user-update", target="user_id")
async def update_user(user_id: int, payload: UserUpdate, user: dict = Depends(require_platform_admin)):
    svc.periksa_sandi(payload.password, wajib=False)
    pool = await get_core_pool()
    await svc.pastikan_boleh_menyentuh_root(pool, user, target_id=user_id, role_baru=payload.role)
    with galat_http():
        username = await svc.ubah_pengguna(
            pool, user_id, email=payload.email, role=payload.role, password=payload.password,
            branch_codes=payload.branch_codes, company_roles=_penugasan(payload.company_roles))
    return {"message": f"User '{username}' berhasil diperbarui"}


@router.put("/{user_id}/status")
@audit_admin("user-status", target="user_id")
async def set_user_status(user_id: int, payload: UserStatusUpdate, user: dict = Depends(require_platform_admin)):
    """Aktifkan/nonaktifkan user (lebih aman daripada hapus permanen)."""
    pool = await get_core_pool()
    await svc.pastikan_boleh_menyentuh_root(pool, user, target_id=user_id)
    with galat_http():
        username = await svc.ubah_status_akun(pool, user_id, payload.is_active)
    state = "diaktifkan" if payload.is_active else "dinonaktifkan"
    return {"message": f"User '{username}' berhasil {state}"}


@router.delete("/{user_id}")
@audit_admin("user-delete", target="user_id")
async def delete_user(user_id: int, user: dict = Depends(require_platform_admin)):
    """
    Hapus user permanen.
    Guards: bukan diri sendiri, bukan admin terakhir yang aktif.
    """
    pool = await get_core_pool()
    current_id = user.get("user_id")
    if user_id == current_id:
        raise HTTPException(status_code=400, detail="Tidak dapat menghapus akun Anda sendiri.")
    await svc.pastikan_boleh_menyentuh_root(pool, user, target_id=user_id)
    with galat_http():
        username = await svc.hapus_akun(pool, user_id)
    return {"message": f"User '{username}' berhasil dihapus"}
