"""Endpoints admin untuk Company & Branch."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
import asyncpg
import logging

from app.core.database import get_core_pool
from app.core.security import require_admin_role, require_platform_admin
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
        rows = await pool.fetch("SELECT code, name, address, is_active FROM companies")
        return [{"code": r["code"], "name": r["name"], "address": r["address"], "is_active": r["is_active"]} for r in rows]
    except Exception as e:
        logger.error(f"Error fetching companies: {e}")
        raise HTTPException(status_code=500, detail="Gagal memuat perusahaan") from e

@router.post("/companies")
@audit_admin("company-create", target="payload.code")
async def create_company(payload: CompanyCreate, user: dict = Depends(require_admin_role)):
    try:
        pool = await get_core_pool()
        await pool.execute("INSERT INTO companies (code, name, address) VALUES ($1, $2, $3)", payload.code, payload.name, payload.address)
        return {"message": "Perusahaan berhasil ditambahkan"}
    except asyncpg.exceptions.UniqueViolationError:
        raise HTTPException(status_code=400, detail="Kode perusahaan sudah digunakan")
    except Exception as e:
        logger.error(f"Error creating company: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@router.put("/companies/{code}")
@audit_admin("company-update", target="code")
async def update_company(code: str, payload: CompanyUpdate, user: dict = Depends(require_admin_role)):
    """Update company metadata and its parent access gate only.

    Branch status is independent and is never changed by this operation.
    """
    try:
        pool = await get_core_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                exists = await conn.fetchval("SELECT 1 FROM companies WHERE code=$1", code)
                if not exists:
                    raise HTTPException(status_code=404, detail="Perusahaan tidak ditemukan")
                await conn.execute(
                    "UPDATE companies SET name=$1, address=$2, is_active=$3 WHERE code=$4",
                    payload.name, payload.address, payload.is_active, code
                )
        return {"message": "Perusahaan berhasil diperbarui"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating company: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@router.delete("/companies/{code}")
@audit_admin("company-delete", target="code")
async def delete_company(code: str, user: dict = Depends(require_admin_role)):
    """
    Hapus perusahaan + seluruh cabangnya secara transaksional.
    Menolak jika masih ada tenant terpasang pada cabang manapun.
    """
    try:
        pool = await get_core_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                exists = await conn.fetchval("SELECT 1 FROM companies WHERE code=$1", code)
                if not exists:
                    raise HTTPException(status_code=404, detail="Perusahaan tidak ditemukan")
                tenant_count = await conn.fetchval("""
                    SELECT COUNT(*) FROM tenants t
                    JOIN branches b ON t.branch_code = b.code
                    WHERE b.company_code = $1
                """, code)
                if tenant_count and int(tenant_count) > 0:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Tidak dapat menghapus: {tenant_count} konfigurasi database (tenant) masih terhubung. Putuskan tenant, lalu admin root menghapus permanen."
                    )
                await conn.execute("""
                    DELETE FROM user_branches WHERE branches_code IN (
                        SELECT code FROM branches WHERE company_code = $1
                    )
                """, code)
                await conn.execute("DELETE FROM branches WHERE company_code = $1", code)
                await conn.execute("DELETE FROM companies WHERE code = $1", code)
        return {"message": "Perusahaan berhasil dihapus"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting company: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@router.get("/branches")
async def get_branches(user: dict = Depends(require_admin_role)):
    try:
        pool = await get_core_pool()
        rows = await pool.fetch("""
            SELECT b.code, b.name, b.company_code, b.address, b.is_active,
                   COALESCE(c.is_active, FALSE) AS company_active
            FROM branches b
            LEFT JOIN companies c ON c.code = b.company_code
        """)
        return [{
            "code": r["code"], "name": r["name"],
            "company_code": r["company_code"], "address": r["address"],
            "is_active": r["is_active"],
            "company_active": r["company_active"],
        } for r in rows]
    except Exception as e:
        logger.error(f"Error fetching branches: {e}")
        raise HTTPException(status_code=500, detail="Gagal memuat cabang") from e

@router.post("/branches")
@audit_admin("branch-create", target="payload.code")
async def create_branch(payload: BranchCreate, user: dict = Depends(require_admin_role)):
    try:
        pool = await get_core_pool()
        company = await pool.fetchrow(
            "SELECT is_active FROM companies WHERE code = $1",
            payload.company_code)
        if not company:
            raise HTTPException(
                status_code=400,
                detail=f"Perusahaan '{payload.company_code}' tidak ditemukan")
        if not company["is_active"]:
            raise HTTPException(
                status_code=400,
                detail=f"Perusahaan '{payload.company_code}' sedang nonaktif; aktifkan perusahaan sebelum menambahkan cabang.")
        await pool.execute("INSERT INTO branches (code, name, company_code, address) VALUES ($1, $2, $3, $4)", payload.code, payload.name, payload.company_code, payload.address)
        return {"message": "Cabang berhasil ditambahkan"}
    except HTTPException:
        raise
    except asyncpg.exceptions.UniqueViolationError:
        raise HTTPException(status_code=400, detail="Kode cabang sudah digunakan")
    except asyncpg.exceptions.ForeignKeyViolationError:
        raise HTTPException(status_code=400, detail=f"Perusahaan '{payload.company_code}' tidak ditemukan")
    except Exception as e:
        logger.error(f"Error creating branch: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@router.put("/branches/{code}")
@audit_admin("branch-update", target="code")
async def update_branch(code: str, payload: BranchUpdate, user: dict = Depends(require_admin_role)):
    try:
        pool = await get_core_pool()
        exists = await pool.fetchval("SELECT 1 FROM branches WHERE code = $1", code)
        if not exists:
            raise HTTPException(status_code=404, detail="Cabang tidak ditemukan")
        if not payload.is_active:
            from app.services.wilayah_admin import pastikan_cabang_tidak_dipakai  # noqa: PLC0415
            await pastikan_cabang_tidak_dipakai(pool, code, "dinonaktifkan")
        await pool.execute("UPDATE branches SET name=$1, address=$2, is_active=$3 WHERE code=$4", payload.name, payload.address, payload.is_active, code)
        return {"message": "Cabang berhasil diperbarui"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating branch {code}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@router.put("/branches/{code}/status")
@audit_admin("branch-status", target="code")
async def set_branch_status(code: str, payload: BranchStatusUpdate, user: dict = Depends(require_admin_role)):
    """Aktifkan/nonaktifkan satu cabang tanpa menyentuh data lainnya."""
    try:
        pool = await get_core_pool()
        exists = await pool.fetchval("SELECT 1 FROM branches WHERE code = $1", code)
        if not exists:
            raise HTTPException(status_code=404, detail="Cabang tidak ditemukan")
        if not payload.is_active:
            from app.services.wilayah_admin import pastikan_cabang_tidak_dipakai  # noqa: PLC0415
            await pastikan_cabang_tidak_dipakai(pool, code, "dinonaktifkan")
        await pool.execute(
            "UPDATE branches SET is_active = $1, updated_at = CURRENT_TIMESTAMP WHERE code = $2",
            payload.is_active, code)
        return {"message": f"Cabang {code} berhasil {'diaktifkan' if payload.is_active else 'dinonaktifkan'}"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error setting branch status {code}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@router.delete("/branches/{code}")
@audit_admin("branch-delete", target="code")
async def delete_branch(code: str, user: dict = Depends(require_admin_role)):
    try:
        pool = await get_core_pool()
        tenant_exists = await pool.fetchval("SELECT 1 FROM tenants WHERE branch_code = $1", code)
        if tenant_exists:
            raise HTTPException(
                status_code=400,
                detail="Tidak dapat menghapus: cabang masih punya tenant (termasuk yang diputus). Admin root perlu menghapus permanen tenant itu dulu."
            )
        # role_kategori.branch_code memakai ON DELETE CASCADE: tanpa penjaga ini
        # pemberian dan pencabutan kategori cabang itu terhapus tanpa jejak.
        from app.services.wilayah_admin import pastikan_cabang_tidak_dipakai  # noqa: PLC0415
        await pastikan_cabang_tidak_dipakai(pool, code, "dihapus")
        await pool.execute("DELETE FROM branches WHERE code=$1", code)
        return {"message": "Cabang berhasil dihapus"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting branch {code}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@router.get("/branches-with-tenants")
async def get_branches_with_tenants(user: dict = Depends(require_admin_role)):
    """Branch + metadata tenant (tanpa password) — dipakai TargetPicker scope tenant."""
    try:
        pool = await get_core_pool()
        rows = await pool.fetch("""
            SELECT
                b.code, b.name, b.company_code, b.address, b.is_active,
                COALESCE(c.is_active, FALSE) AS company_active,
                COALESCE(t.is_active, FALSE) AS tenant_active,
                COALESCE(d.is_active, FALSE) AS db_connection_active,
                t.db_connection_id, d.name AS db_name_label,
                d.db_host, d.db_port, d.db_name
            FROM branches b
            LEFT JOIN companies c ON c.code = b.company_code
            LEFT JOIN tenants t ON t.branch_code = b.code
            LEFT JOIN db_connections d ON d.id = t.db_connection_id
            ORDER BY b.code
        """)
        return [
            {
                "code": r["code"], "name": r["name"],
                "company_code": r["company_code"], "address": r["address"],
                "is_active": r["is_active"],
                "company_active": r["company_active"],
                "tenant_active": r["tenant_active"],
                "db_connection_active": r["db_connection_active"],
                "db_connection_id": r["db_connection_id"],
                "db_name_label": r["db_name_label"],
                "db_host": r["db_host"], "db_port": r["db_port"], "db_name": r["db_name"],
            } for r in rows
        ]
    except Exception as e:
        logger.error(f"Error fetching branches with tenants: {e}")
        return []
