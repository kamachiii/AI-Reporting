"""Endpoints admin untuk Registry Database (db_connections).

Model: kredensial database didaftarkan sekali di sini; cabang
(tenants) hanya menunjuk ke salah satu entri registry.
Satu cabang = satu database; satu database boleh dipakai banyak cabang.
SQL dan transaksi ada di `app.services.registry_database_data` (review 4.3).
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError
import logging
from app.services.database_source import SourceConfig, engine_catalog, validate_connection_options

from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.core.security import require_admin_role, encrypt_credential
from app.services import registry_database_data as svc
from app.services.admin_audit import audit_admin
from app.services.registry_database_data import merge_connection_source  # noqa: F401  (diekspor ulang)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin - Database Registry"])


class DbConnectionCreate(SourceConfig):
    name: str
    db_host: str
    db_name: str
    db_username: str
    db_password: str


class DbConnectionStatusUpdate(BaseModel):
    is_active: bool


@router.get('/db-engines')
async def get_db_engines(user: dict = Depends(require_admin_role)):
    return engine_catalog()


@router.get("/db-connections")
async def get_db_connections(user: dict = Depends(require_admin_role)):
    """Daftar semua database terdaftar (tanpa password)."""
    pool = await get_core_pool()
    return await svc.daftar_koneksi(pool)


@router.post("/db-connections")
@audit_admin("db-connection-create", target="payload.name")
async def create_db_connection(payload: DbConnectionCreate, user: dict = Depends(require_admin_role)):
    """Daftarkan database baru ke registry (password dienkripsi Fernet)."""
    if not payload.name.strip():
        raise HTTPException(status_code=400, detail="Nama database wajib diisi")
    try:
        validate_connection_options(payload.db_engine,payload.connection_options)
    except ValueError as error:
        raise HTTPException(status_code=422,detail=str(error))
    pool = await get_core_pool()
    encrypted = encrypt_credential(payload.db_password)
    with galat_http():
        new_id = await svc.buat_koneksi(pool, payload, encrypted)
    return {"message": f"Database '{payload.name}' berhasil didaftarkan", "id": new_id}


@router.put("/db-connections/{conn_id}")
@audit_admin("db-connection-update", target="conn_id")
async def update_db_connection(conn_id: int, payload: DbConnectionCreate, user: dict = Depends(require_admin_role)):
    """Update entri registry. Password kosong = tidak diubah."""
    pool = await get_core_pool()
    if not payload.name.strip():raise HTTPException(400,detail='Nama database wajib diisi')
    encrypted_baru = encrypt_credential(payload.db_password) if payload.db_password.strip() else None
    try:
        with galat_http():
            await svc.ubah_koneksi(pool, conn_id, payload, encrypted_baru)
    except ValidationError:
        raise HTTPException(422,detail='Konfigurasi engine, skema, atau koneksi tidak valid.')
    return {"message": "Database berhasil diperbarui"}


@router.put("/db-connections/{conn_id}/status")
@audit_admin("db-connection-status", target="conn_id")
async def set_db_connection_status(
        conn_id: int, payload: DbConnectionStatusUpdate,
        user: dict = Depends(require_admin_role)):
    """Toggle registry availability without probing or removing mappings."""
    pool = await get_core_pool()
    with galat_http():
        return await svc.ubah_status_koneksi(pool, conn_id, payload.is_active)


@router.delete("/db-connections/{conn_id}")
@audit_admin("db-connection-delete", target="conn_id")
async def delete_db_connection(conn_id: int, user: dict = Depends(require_admin_role)):
    """Hapus entri registry. Ditolak jika masih ada cabang yang memakainya."""
    pool = await get_core_pool()
    with galat_http():
        await svc.hapus_koneksi(pool, conn_id)
    return {"message": "Database berhasil dihapus dari registry"}


@router.post("/db-connections/{conn_id}/test-connection")
@audit_admin("db-connection-test", target="conn_id")
async def test_db_connection(conn_id: int, user: dict = Depends(require_admin_role)):
    """Tes koneksi nyata ke database yang terdaftar (dekripsi password)."""
    from app.services.source_probe import probe_source,current_schema_loaded
    pool=await get_core_pool()
    with galat_http():
        row, snapshots = await svc.ambil_untuk_tes(pool, conn_id)
    return await probe_source(row,schema_loaded=current_schema_loaded(row,snapshots))
