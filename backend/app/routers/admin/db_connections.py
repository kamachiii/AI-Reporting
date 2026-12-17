"""Endpoints admin untuk Registry Database (db_connections).

Model: kredensial database didaftarkan sekali di sini; cabang
(tenants) hanya menunjuk ke salah satu entri registry.
Satu cabang = satu database; satu database boleh dipakai banyak cabang.
SQL dan transaksi ada di `app.services.registry_database_data` (review 4.3).
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ValidationError
import logging
from app.services.database_source import SourceConfig, engine_catalog, validate_connection_options

from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.core.security import require_platform_admin, encrypt_credential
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


_KOLOM_AKUN = ('db_host', 'db_name', 'db_username')
_KOLOM_SUMBER = ('db_engine', 'db_port', 'db_schemas', 'connection_options')


async def _tolak_akun_berhak_lebih(row: dict) -> None:
    """Fase 2.7: konfigurasi baru/ubahan yang tersambung dengan akun berhak lebih ditolak sebelum disimpan.

    Koneksi lama yang belum disimpan ulang tidak disentuh: probe status hanya menandainya."""
    from app.services.source_probe import alasan_tolak_akun, periksa_akun_calon
    alasan = alasan_tolak_akun(await periksa_akun_calon(row))
    if alasan:
        raise HTTPException(status_code=422, detail=(
            'Akun database ditolak: ' + '; '.join(alasan) + '. Gunakan akun SELECT-only tanpa izin tulis atau '
            'administrasi.'))


def _calon_ubahan(previous: dict, payload: DbConnectionCreate, encrypted_baru: str | None) -> dict | None:
    """Baris calon bila kredensial atau tujuan berubah; None bila tidak perlu diperiksa ulang (mis. ganti nama)."""
    source = merge_connection_source(payload, previous)
    lama = SourceConfig(**previous).model_dump()
    baru = source.model_dump()
    berubah = (encrypted_baru is not None or any(getattr(payload, k) != previous.get(k) for k in _KOLOM_AKUN)
               or any(baru.get(k) != lama.get(k) for k in _KOLOM_SUMBER))
    if not berubah:
        return None
    tujuan_berubah = (payload.db_host != previous.get('db_host') or baru.get('db_port') != lama.get('db_port')
                      or baru.get('db_engine') != lama.get('db_engine'))
    if tujuan_berubah and encrypted_baru is None:
        return None  # layanan menolak: password wajib diisi ulang
    return {**previous, **{k: getattr(payload, k) for k in _KOLOM_AKUN}, **baru,
            'db_password': encrypted_baru if encrypted_baru is not None else previous.get('db_password')}


@router.get('/db-engines')
async def get_db_engines(user: dict = Depends(require_platform_admin)):
    return engine_catalog()


@router.get("/db-connections")
async def get_db_connections(user: dict = Depends(require_platform_admin)):
    """Daftar semua database terdaftar (tanpa password)."""
    pool = await get_core_pool()
    return await svc.daftar_koneksi(pool)


@router.post("/db-connections")
@audit_admin("db-connection-create", target="payload.name")
async def create_db_connection(payload: DbConnectionCreate, user: dict = Depends(require_platform_admin)):
    """Daftarkan database baru ke registry (password dienkripsi Fernet)."""
    if not payload.name.strip():
        raise HTTPException(status_code=400, detail="Nama database wajib diisi")
    try:
        validate_connection_options(payload.db_engine,payload.connection_options)
    except ValueError as error:
        raise HTTPException(status_code=422,detail=str(error)) from error
    pool = await get_core_pool()
    encrypted = encrypt_credential(payload.db_password)
    await _tolak_akun_berhak_lebih({**payload.model_dump(), 'db_password': encrypted})
    with galat_http():
        new_id = await svc.buat_koneksi(pool, payload, encrypted)
    return {"message": f"Database '{payload.name}' berhasil didaftarkan", "id": new_id}


@router.put("/db-connections/{conn_id}")
@audit_admin("db-connection-update", target="conn_id")
async def update_db_connection(conn_id: int, payload: DbConnectionCreate, user: dict = Depends(require_platform_admin)):
    """Update entri registry. Password kosong = tidak diubah."""
    pool = await get_core_pool()
    if not payload.name.strip():raise HTTPException(400,detail='Nama database wajib diisi')
    encrypted_baru = encrypt_credential(payload.db_password) if payload.db_password.strip() else None
    try:
        with galat_http():
            previous, _snapshot = await svc.ambil_untuk_tes(pool, conn_id)
        calon = _calon_ubahan(dict(previous), payload, encrypted_baru)
    except ValidationError as exc:
        raise HTTPException(422,detail='Konfigurasi engine, skema, atau koneksi tidak valid.') from exc
    if calon is not None:
        await _tolak_akun_berhak_lebih(calon)
    try:
        with galat_http():
            await svc.ubah_koneksi(pool, conn_id, payload, encrypted_baru)
    except ValidationError as exc:
        raise HTTPException(422,detail='Konfigurasi engine, skema, atau koneksi tidak valid.') from exc
    return {"message": "Database berhasil diperbarui"}


@router.put("/db-connections/{conn_id}/status")
@audit_admin("db-connection-status", target="conn_id")
async def set_db_connection_status(
        conn_id: int, payload: DbConnectionStatusUpdate,
        user: dict = Depends(require_platform_admin)):
    """Toggle registry availability without probing or removing mappings."""
    pool = await get_core_pool()
    with galat_http():
        return await svc.ubah_status_koneksi(pool, conn_id, payload.is_active)


@router.delete("/db-connections/{conn_id}")
@audit_admin("db-connection-delete", target="conn_id")
async def delete_db_connection(conn_id: int, user: dict = Depends(require_platform_admin)):
    """Hapus entri registry. Ditolak jika masih ada cabang yang memakainya."""
    pool = await get_core_pool()
    with galat_http():
        await svc.hapus_koneksi(pool, conn_id)
    return {"message": "Database berhasil dihapus dari registry"}


@router.post("/db-connections/{conn_id}/test-connection")
@audit_admin("db-connection-test", target="conn_id")
async def test_db_connection(conn_id: int, user: dict = Depends(require_platform_admin)):
    """Tes koneksi nyata ke database yang terdaftar (dekripsi password)."""
    from app.services.source_probe import probe_source,current_schema_loaded
    pool=await get_core_pool()
    with galat_http():
        row, snapshots = await svc.ambil_untuk_tes(pool, conn_id)
    return await probe_source(row,schema_loaded=current_schema_loaded(row,snapshots))
