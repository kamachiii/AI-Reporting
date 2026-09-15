"""Endpoints admin untuk Kelola Izin Role (Fase C RBAC, Revisi v3).

Melihat/mengubah `role_permissions` (migrasi 017): allowed_tables,
denied_columns, allowed_branches_mode per 7 role bisnis. Perubahan
berlaku seketika untuk chat berikutnya (izin dibaca per request, tanpa
restart). Tercatat di audit.
"""
import logging
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.database import get_core_pool
from app.core.security import require_admin_role
from app.services.chat_pipeline import tulis_audit
from app.services.role_guard import BISNIS_ROLES

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/roles", tags=["Admin - Roles"])

_NAMA_TABEL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_NAMA_KOLOM_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?$")


class RoleUpdate(BaseModel):
    allowed_tables: list[str] = Field(min_length=1)
    denied_columns: list[str] = []
    allowed_branches_mode: str = "own"


async def _audit(pool, user, aksi: str, target: str,
                 status: str, detail: str | None = None) -> None:
    try:
        await tulis_audit(
            pool, user_id=(user or {}).get("user_id"),
            branch_code="GLOBAL", prompt_text=f"[{aksi}] {target}",
            ai_json_filter={"category": "admin", "aksi": aksi},
            generated_sql=None, execution_time_ms=None,
            status=status, error_message=detail)
    except Exception as e:
        logger.error("audit %s gagal: %s", aksi, e)


def _baris(row) -> dict:
    return {
        "role": row["role"],
        "allowed_tables": list(row["allowed_tables"] or []),
        "denied_columns": list(row["denied_columns"] or []),
        "allowed_branches_mode": row["allowed_branches_mode"],
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


@router.get("")
async def list_roles(user: dict = Depends(require_admin_role)):
    """Daftar 7 izin role bisnis."""
    try:
        pool = await get_core_pool()
        rows = await pool.fetch(
            "SELECT role, allowed_tables, denied_columns, "
            "allowed_branches_mode, updated_at FROM role_permissions "
            "ORDER BY role")
    except Exception as e:
        logger.error("Error listing roles: %s", e)
        raise HTTPException(status_code=500, detail="Internal server error")
    return {"items": [_baris(r) for r in rows]}


@router.put("/{role}")
async def update_role(role: str, payload: RoleUpdate,
                      user: dict = Depends(require_admin_role)):
    """Ubah izin satu role bisnis (berlaku untuk chat berikutnya)."""
    if role not in BISNIS_ROLES:
        raise HTTPException(
            status_code=400,
            detail=f"Role tak dikenal: '{role}'. Pilih: {', '.join(sorted(BISNIS_ROLES))}.")
    allowed = [t.strip() for t in payload.allowed_tables if t.strip()]
    if not allowed:
        raise HTTPException(status_code=400,
                            detail="allowed_tables tidak boleh kosong.")
    for t in allowed:
        if not _NAMA_TABEL_RE.match(t):
            raise HTTPException(status_code=400,
                                detail=f"Nama tabel tidak valid: '{t}'.")
    denied = [d.strip() for d in payload.denied_columns if d.strip()]
    for d in denied:
        if d.endswith("_*") and d.count("*") == 1:
            if not _NAMA_TABEL_RE.match(d[:-1]):
                raise HTTPException(status_code=400,
                                    detail=f"Pola prefix tidak valid: '{d}'.")
        elif not _NAMA_KOLOM_RE.match(d):
            raise HTTPException(status_code=400,
                                detail=f"Kolom tidak valid: '{d}' "
                                       f"(format 'tabel.kolom' atau 'prefix_*').")
    if payload.allowed_branches_mode not in ("own", "all"):
        raise HTTPException(status_code=400,
                            detail="allowed_branches_mode harus 'own'/'all'.")
    try:
        pool = await get_core_pool()
        ada = await pool.fetchval(
            "SELECT 1 FROM role_permissions WHERE role = $1", role)
        if not ada:
            await _audit(pool, user, "role-update", role,
                         "error", "Role tidak ditemukan")
            raise HTTPException(status_code=404,
                                detail=f"Role '{role}' tidak ditemukan.")
        await pool.execute(
            "UPDATE role_permissions SET allowed_tables = $1, "
            "denied_columns = $2, allowed_branches_mode = $3, "
            "updated_at = CURRENT_TIMESTAMP WHERE role = $4",
            allowed, denied, payload.allowed_branches_mode, role)
        await _audit(pool, user, "role-update", role, "success")
        row = await pool.fetchrow(
            "SELECT role, allowed_tables, denied_columns, "
            "allowed_branches_mode, updated_at FROM role_permissions "
            "WHERE role = $1", role)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error updating role %s: %s", role, e)
        raise HTTPException(status_code=500, detail="Internal server error")
    return _baris(row)
