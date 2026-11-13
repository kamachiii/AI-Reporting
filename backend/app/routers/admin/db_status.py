"""Endpoint batch untuk tes koneksi seluruh registry database sekaligus.

Alasan: status koneksi adalah properti DATABASE (bukan relasi cabang),
jadi cukup 1 request untuk mengetes semuanya secara paralel — ringan
bagi browser maupun backend.
"""
import asyncio

from fastapi import APIRouter, Depends
import asyncpg
import logging

from app.core.database import get_core_pool
from app.core.security import require_admin_role, decrypt_credential

logger = logging.getLogger(__name__)

# dipakai bersama dengan router utama admin
router = APIRouter(prefix="/admin", tags=["Admin - Database Registry"])


async def _probe(row) -> tuple[int, dict]:
    """Tes satu koneksi; tidak pernah raise — selalu return hasil."""
    from app.services.source_probe import probe_source,current_schema_loaded
    return row['id'],await probe_source(row,schema_loaded=current_schema_loaded(row,row.get('schema_snapshots')))


async def _tes_semua_koneksi():
    """Tes koneksi semua database terdaftar secara paralel.

    Sengaja TIDAK diaudit: pemeriksaan koneksi bersifat baca-saja dan dipanggil
    setiap halaman admin dibuka. Mencatatnya membuat log aktivitas penuh oleh
    kunjungan halaman, bukan oleh tindakan admin.
    """
    try:
        pool = await get_core_pool()
        rows = await pool.fetch(
            "SELECT dc.*, (SELECT jsonb_agg(t.schema_config_json) FROM tenants t WHERE t.db_connection_id=dc.id) AS schema_snapshots FROM db_connections dc"
        )
        if not rows:
            return {}

        limiter=asyncio.Semaphore(4)
        async def bounded(row):
            async with limiter:
                try:
                    async with asyncio.timeout(20):return await _probe(row)
                except Exception as error:
                    return row['id'],{'status':'disconnected','message':'Pemeriksaan belum berhasil','error_type':type(error).__name__}
        results = await asyncio.gather(*(bounded(r) for r in rows))
        return {str(cid): payload for cid, payload in results}
    except Exception as e:
        logger.error(f"test-all failed: {e}")
        # tetap balikkan struktur agar frontend bisa render 'disconnected'
        return {}


@router.get("/db-connections/status")
async def status_semua_koneksi(user: dict = Depends(require_admin_role)):
    """Status koneksi untuk kebutuhan tampilan (tanpa jejak audit)."""
    return await _tes_semua_koneksi()


@router.post("/db-connections/test-all")
async def test_all_db_connections(user: dict = Depends(require_admin_role)):
    """Sama dengan GET /db-connections/status, dipertahankan untuk klien lama."""
    return await _tes_semua_koneksi()
