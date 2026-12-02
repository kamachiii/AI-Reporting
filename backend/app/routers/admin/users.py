from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
import asyncpg
import logging

from app.core.database import get_core_pool
from app.core.security import (
    require_admin_role, require_platform_admin, hash_password,
)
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
    await svc.validasi_role(pool, role)
    await svc.pastikan_admin_tidak_bercabang(role, branch_codes)
    await svc.validasi_cabang(pool, branch_codes)

async def _replace_user_branches(conn, user_id: int, branch_codes: list[str]):
    await svc.ganti_cabang_pengguna(conn, user_id, branch_codes)

async def _count_active_admins(pool) -> int:
    return await svc.hitung_admin_aktif(pool)


# ==========================================
# ENDPOINTS
# ==========================================
@router.get("")
async def get_users(user: dict = Depends(require_platform_admin)):
    """Daftar semua user + cabang yang di-assign."""
    try:
        pool = await get_core_pool()
        rows = await pool.fetch("""
            SELECT u.id, u.username, u.email, u.role, u.is_active,
                   COALESCE(ARRAY_AGG(b.code ORDER BY b.code)
                       FILTER (WHERE b.code IS NOT NULL), '{}') AS branches
            FROM users u
            LEFT JOIN user_branches ub ON ub.user_id = u.id
            LEFT JOIN branches b ON b.code = ub.branches_code
            GROUP BY u.id ORDER BY u.id
        """)
        assignment_rows = await pool.fetch("""
            SELECT ucr.user_id, ucr.company_code, ucr.role, ucr.branch_codes,
                   c.name AS company_name, rp.allowed_branches_mode
            FROM user_company_roles ucr
            JOIN companies c ON c.code = ucr.company_code
            LEFT JOIN role_permissions rp ON rp.role = ucr.role
            ORDER BY ucr.company_code
        """)
        configured_rows = await pool.fetch(
            "SELECT user_id FROM user_company_role_settings WHERE configured = TRUE")
        configured_ids = {row["user_id"] for row in configured_rows}
        assignments = {}
        for assignment in assignment_rows:
            assignments.setdefault(assignment["user_id"], []).append({
                "company_code": assignment["company_code"],
                "company_name": assignment["company_name"],
                "role": assignment["role"],
                "allowed_branches_mode": assignment["allowed_branches_mode"] or "own",
                "branch_codes": list(assignment["branch_codes"] or []),
            })
        return [
            {
                "id": r["id"], "username": r["username"], "email": r["email"],
                "role": r["role"], "is_active": r["is_active"],
                "branches": r["branches"],
                "company_roles": assignments.get(r["id"], []),
                "company_roles_configured": r["id"] in configured_ids,
            } for r in rows
        ]
    except Exception as e:
        logger.error(f"Error fetching users: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("")
@audit_admin("user-create", target="payload.username")
async def create_user(payload: UserCreate, user: dict = Depends(require_admin_role)):
    try:
        svc.periksa_sandi(payload.password, wajib=True)
        pool = await get_core_pool()
        await _validate_role_and_branches(pool, payload.role, payload.branch_codes)

        async with pool.acquire() as conn:
            async with conn.transaction():
                new_id = await svc.sisipkan_pengguna(
                    conn, username=payload.username, password=payload.password,
                    email=payload.email, role=payload.role,
                    branch_codes=payload.branch_codes)
                if payload.company_roles is not None:
                    from app.services.user_company_scope import replace_company_role_assignments
                    await replace_company_role_assignments(
                        conn, pool, new_id,
                        [item.model_dump() for item in payload.company_roles])
        return {"message": f"User '{payload.username}' berhasil dibuat", "user_id": new_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating user: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.put("/{user_id}")
@audit_admin("user-update", target="user_id")
async def update_user(user_id: int, payload: UserUpdate, user: dict = Depends(require_admin_role)):
    try:
        svc.periksa_sandi(payload.password, wajib=False)
        pool = await get_core_pool()
        target = await svc.ambil_pengguna(pool, user_id)
        if not target:
            raise HTTPException(status_code=404, detail="User tidak ditemukan")

        # Validasi input yang dikirim
        new_role = payload.role
        if new_role is not None:
            await svc.validasi_role(pool, new_role)

        async with pool.acquire() as conn:
            async with conn.transaction():
                # current_role dibutuhkan JUGA oleh safety-net branch (baris bawah)
                # saat payload tanpa role — ambil SELALU, bukan hanya saat demote.
                current_role = await conn.fetchval("SELECT role FROM users WHERE id = $1", user_id)
                # Demote admin terakhir (ke role APAPUN non-admin)? Tolak.
                if new_role is not None and new_role != "admin":
                    if current_role == "admin":
                        await svc.pastikan_bukan_admin_terakhir(conn, user_id, "mengubah role")

                await svc.perbarui_pengguna(
                    conn, user_id, email=payload.email, role=new_role,
                    password=payload.password)

                if payload.company_roles is not None:
                    from app.services.user_company_scope import replace_company_role_assignments
                    await replace_company_role_assignments(
                        conn, pool, user_id,
                        [item.model_dump() for item in payload.company_roles])

                if payload.branch_codes is not None:
                    if (new_role or "user") == "admin" or (new_role is None and current_role == "admin"):
                        # Safety net promote/demote: admin tidak menyimpan cabang
                        await conn.execute("DELETE FROM user_branches WHERE user_id = $1", user_id)
                    else:
                        await _validate_role_and_branches(pool, new_role or "user", payload.branch_codes)
                        await svc.ganti_cabang_pengguna(conn, user_id, payload.branch_codes)

        return {"message": f"User '{target['username']}' berhasil diperbarui"}
    except HTTPException:
        raise
    except asyncpg.UniqueViolationError:
        raise HTTPException(status_code=400, detail="Email sudah digunakan user lain")
    except Exception as e:
        logger.error(f"Error updating user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.put("/{user_id}/status")
@audit_admin("user-status", target="user_id")
async def set_user_status(user_id: int, payload: UserStatusUpdate, user: dict = Depends(require_admin_role)):
    """Aktifkan/nonaktifkan user (lebih aman daripada hapus permanen)."""
    try:
        pool = await get_core_pool()
        target = await svc.ambil_pengguna(pool, user_id)
        if not target:
            raise HTTPException(status_code=404, detail="User tidak ditemukan")

        async with pool.acquire() as conn:
            async with conn.transaction():
                if not payload.is_active:
                    await svc.pastikan_bukan_admin_terakhir(conn, user_id, "menonaktifkan")
                await svc.set_status_pengguna(conn, user_id, payload.is_active)
        state = "diaktifkan" if payload.is_active else "dinonaktifkan"
        return {"message": f"User '{target['username']}' berhasil {state}"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error setting status for user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.delete("/{user_id}")
@audit_admin("user-delete", target="user_id")
async def delete_user(user_id: int, user: dict = Depends(require_admin_role)):
    """
    Hapus user permanen.
    Guards: bukan diri sendiri, bukan admin terakhir yang aktif.
    """
    try:
        pool = await get_core_pool()
        current_id = user.get("user_id")
        if user_id == current_id:
            raise HTTPException(status_code=400, detail="Tidak dapat menghapus akun Anda sendiri.")

        target = await svc.ambil_pengguna(pool, user_id)
        if not target:
            raise HTTPException(status_code=404, detail="User tidak ditemukan")

        async with pool.acquire() as conn:
            async with conn.transaction():
                await svc.pastikan_bukan_admin_terakhir(conn, user_id, "menghapus")
                await svc.hapus_pengguna(conn, user_id)
        return {"message": f"User '{target['username']}' berhasil dihapus"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting user {user_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
