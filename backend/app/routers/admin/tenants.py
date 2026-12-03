"""Endpoints admin untuk Tenant (penunjuk cabang -> database).

Model baru: tenants TIDAK menyimpan kredensial. Satu baris tenant
= penunjuk satu cabang ke satu entri di db_connections.
Satu cabang = satu database; satu database boleh dipakai banyak cabang.
"""
import asyncio
import json
import logging

import asyncpg
from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel

from app.core.database import get_core_pool
from app.core.security import require_admin_role, require_platform_admin

from app.services.admin_audit import audit_admin, catat_admin_wajib


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin - Tenants"])


# Sambung ulang cabang yang diputus (migrasi 044): KB, kuota, dan langganan dipertahankan, skema dibaca ulang.
_SQL_SAMBUNG_ULANG = (
    "UPDATE tenants SET db_connection_id = $2, schema_config_json = '{}'::jsonb, is_active = TRUE, "
    "diputus_pada = NULL, diputus_oleh = NULL, updated_at = CURRENT_TIMESTAMP WHERE branch_code = $1")


class TenantCreate(BaseModel):
    branch_code: str
    db_connection_id: int


class TenantStatusUpdate(BaseModel):
    is_active: bool


async def _validate_active_branch(pool, branch_code: str) -> None:
    row = await pool.fetchrow(
        "SELECT b.is_active AS branch_aktif, c.is_active AS company_aktif "
        "FROM branches b JOIN companies c ON c.code = b.company_code "
        "WHERE b.code = $1", branch_code)
    if not row:
        raise HTTPException(
            status_code=404, detail=f"Cabang '{branch_code}' tidak ditemukan.")
    if not row["company_aktif"]:
        raise HTTPException(
            status_code=400,
            detail=f"Perusahaan induk cabang '{branch_code}' sedang nonaktif.")
    if not row["branch_aktif"]:
        raise HTTPException(
            status_code=400,
            detail=f"Cabang '{branch_code}' sedang nonaktif — aktifkan dulu sebelum menghubungkan database.")


async def _introspect_dan_simpan(pool, branch_code: str) -> int | None:
    from app.services.source_introspection import introspect_source
    from app.services.tenant_pool import get_tenant_pool_manager
    row=await pool.fetchrow("SELECT dc.* FROM tenants t JOIN db_connections dc ON dc.id=t.db_connection_id WHERE t.branch_code=$1",branch_code)
    if not row:return None
    try:
        tenant_pool=await get_tenant_pool_manager().get_pool(row)
        schema=await introspect_source(tenant_pool,row)
        status=await pool.execute("""UPDATE tenants SET schema_config_json=$2::jsonb,updated_at=CURRENT_TIMESTAMP
            WHERE branch_code=$1 AND db_connection_id=$3 AND EXISTS(SELECT 1 FROM db_connections WHERE id=$3 AND source_revision=$4)""",
            branch_code,json.dumps(schema),row['id'],row['source_revision'])
        if status=='UPDATE 0':raise RuntimeError('Sumber berubah selama introspeksi')
        return len(schema['tables'])
    except Exception as error:
        logger.warning('Introspeksi cabang %s gagal: %s',branch_code,type(error).__name__)
        return None


@router.get("/tenants")
async def get_tenants(user: dict = Depends(require_admin_role)):
    """
    Daftar tenant untuk admin. Password tidak pernah dikirim; username
    database disertakan sebagai metadata koneksi untuk detail cabang.
    """
    try:
        pool = await get_core_pool()
        rows = await pool.fetch("""
            SELECT t.branch_code, t.db_connection_id,
                   dc.name AS db_name_label, dc.db_host, dc.db_port,
                   dc.db_name, dc.db_username, dc.db_engine,
                   t.is_active, b.is_active AS branch_active,
                   c.is_active AS company_active,
                   dc.is_active AS db_connection_active
            FROM tenants t
            JOIN branches b ON b.code = t.branch_code
            JOIN companies c ON c.code = b.company_code
            JOIN db_connections dc ON dc.id = t.db_connection_id
            WHERE t.diputus_pada IS NULL
            ORDER BY t.branch_code
        """)
        return [
            {
                "branch_code": r["branch_code"],
                "db_connection_id": r["db_connection_id"],
                "db_name_label": r["db_name_label"],
                "db_host": r["db_host"],
                "db_port": r["db_port"],
                "db_name": r["db_name"],
                "db_username": r["db_username"],
                'db_engine':r.get('db_engine','postgresql'),
                "is_active": r["is_active"],
                "branch_active": r["branch_active"],
                "company_active": r["company_active"],
                "db_connection_active": r["db_connection_active"],
            } for r in rows
        ]
    except Exception as e:
        logger.error(f"Error fetching tenants: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/tenants")
@audit_admin("tenant-create", target="payload.branch_code", branch="payload.branch_code")
async def create_tenant(payload: TenantCreate, user: dict = Depends(require_admin_role)):
    """Hubungkan cabang ke database registry (pilih dari dropdown)."""
    try:
        pool = await get_core_pool()
        await _validate_active_branch(pool, payload.branch_code)
        conn_row = await pool.fetchrow(
            "SELECT id, is_active FROM db_connections WHERE id = $1", payload.db_connection_id)
        if not conn_row:
            raise HTTPException(status_code=404,
                detail=f"Database dengan ID {payload.db_connection_id} tidak ada di registry.")
        if not conn_row["is_active"]:
            raise HTTPException(status_code=400,
                detail="Database ini sedang dinonaktifkan di registry dan tidak bisa dihubungkan.")

        # Satu cabang hanya boleh satu database (UNIQUE branch_code juga menjaga)
        already = await pool.fetchrow(
            "SELECT diputus_pada FROM tenants WHERE branch_code = $1", payload.branch_code)
        if already and already.get("diputus_pada") is None:
            raise HTTPException(status_code=400,
                detail=f"Cabang {payload.branch_code} sudah terhubung ke sebuah database. Putuskan dulu jika ingin mengganti.")

        if already:
            # Sambung ulang cabang yang pernah diputus: KB, kuota, dan langganan lama dipulihkan.
            await pool.execute(_SQL_SAMBUNG_ULANG, payload.branch_code, payload.db_connection_id)
        else:
            await pool.execute("""
                INSERT INTO tenants (branch_code, db_connection_id)
                VALUES ($1, $2)
            """, payload.branch_code, payload.db_connection_id)

        # Introspeksi skema: tunggu maksimal 4 detik agar respons HTTP segera kembali ke pengguna.
        # Jika DB remote/WAN butuh waktu lebih lama, lanjutkan di background task tanpa membuat modal macet/loading terus.
        n_tabel = None
        try:
            n_tabel = await asyncio.wait_for(_introspect_dan_simpan(pool, payload.branch_code), timeout=4.0)
        except TimeoutError:
            logger.info("Auto-introspeksi cabang %s memakan waktu >4 detik, dilanjutkan di background task...", payload.branch_code)
            asyncio.create_task(_introspect_dan_simpan(pool, payload.branch_code))
        except Exception as e_intro:
            logger.warning("Auto-introspeksi cabang %s gagal: %s", payload.branch_code, e_intro)

        pesan = f"Database berhasil dihubungkan ke cabang {payload.branch_code}"
        if n_tabel is not None:
            pesan += f" (skema: {n_tabel} tabel)"
        return {"message": pesan}
    except HTTPException:
        raise
    except asyncpg.exceptions.UniqueViolationError:
        raise HTTPException(status_code=400, detail="Cabang ini sudah memiliki database")
    except asyncpg.exceptions.ForeignKeyViolationError:
        raise HTTPException(status_code=400, detail="Cabang atau database tidak valid")
    except Exception as e:
        logger.error(f"Error creating tenant: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.put("/tenants/{branch_code}")
@audit_admin("tenant-update", target="branch_code", branch="branch_code")
async def update_tenant(branch_code: str, payload: TenantCreate, user: dict = Depends(require_admin_role)):
    """Ganti database yang ditunjuk cabang."""
    try:
        pool = await get_core_pool()
        await _validate_active_branch(pool, branch_code)
        new_conn = payload.db_connection_id
        conn_ok = await pool.fetchval(
            "SELECT is_active FROM db_connections WHERE id = $1", new_conn)
        if conn_ok is None:
            raise HTTPException(status_code=404,
                detail=f"Database dengan ID {new_conn} tidak ada di registry.")
        if not conn_ok:
            raise HTTPException(status_code=400,
                detail="Database tujuan sedang dinonaktifkan di registry.")

        existing = await pool.fetchrow(
            "SELECT db_connection_id, diputus_pada FROM tenants WHERE branch_code = $1", branch_code)
        if existing and existing.get("diputus_pada") is not None:
            await pool.execute(_SQL_SAMBUNG_ULANG, branch_code, new_conn)
            try:
                await asyncio.wait_for(_introspect_dan_simpan(pool, branch_code), timeout=4.0)
            except TimeoutError:
                asyncio.create_task(_introspect_dan_simpan(pool, branch_code))
            except Exception as e_intro:
                logger.warning("Auto-introspeksi cabang %s gagal: %s", branch_code, e_intro)
            return {"message": f"Database berhasil dihubungkan kembali ke cabang {branch_code}"}
        if not existing:
            # Upsert fallback: jika relasi tenant belum ada, hubungkan langsung
            await pool.execute("""
                INSERT INTO tenants (branch_code, db_connection_id, schema_config_json, is_active, updated_at)
                VALUES ($1, $2, '{}'::jsonb, TRUE, CURRENT_TIMESTAMP)
            """, branch_code, new_conn)
            try:
                await asyncio.wait_for(_introspect_dan_simpan(pool, branch_code), timeout=4.0)
            except TimeoutError:
                logger.info("Auto-introspeksi cabang %s memakan waktu >4 detik, dilanjutkan di background task...", branch_code)
                asyncio.create_task(_introspect_dan_simpan(pool, branch_code))
            except Exception as e_intro:
                logger.warning("Auto-introspeksi cabang %s gagal: %s", branch_code, e_intro)
            return {"message": f"Database berhasil dihubungkan ke cabang {branch_code}"}

        if new_conn != existing["db_connection_id"]:
            await pool.execute("""
                UPDATE tenants SET db_connection_id = $1, schema_config_json = '{}'::jsonb,
                    updated_at = CURRENT_TIMESTAMP
                WHERE branch_code = $2
            """, new_conn, branch_code)
            try:
                await asyncio.wait_for(_introspect_dan_simpan(pool, branch_code), timeout=4.0)
            except TimeoutError:
                logger.info("Auto-introspeksi cabang %s memakan waktu >4 detik, dilanjutkan di background task...", branch_code)
                asyncio.create_task(_introspect_dan_simpan(pool, branch_code))
            except Exception as e_intro:
                logger.warning("Auto-introspeksi cabang %s gagal: %s", branch_code, e_intro)
        return {"message": f"Database cabang {branch_code} berhasil diganti"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating tenant {branch_code}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.put("/tenants/{branch_code}/status")
@audit_admin("tenant-status", target="branch_code", branch="branch_code")
async def set_tenant_status(branch_code: str, payload: TenantStatusUpdate,
                            user: dict = Depends(require_admin_role)):
    """Enable/disable a tenant mapping without removing the mapping."""
    try:
        pool = await get_core_pool()
        row = await pool.fetchrow("""
            SELECT t.db_connection_id, b.is_active AS branch_active,
                   c.is_active AS company_active, dc.is_active AS connection_active
            FROM tenants t
            LEFT JOIN branches b ON b.code = t.branch_code
            LEFT JOIN companies c ON c.code = b.company_code
            LEFT JOIN db_connections dc ON dc.id = t.db_connection_id
            WHERE t.branch_code = $1 AND t.diputus_pada IS NULL
        """, branch_code)
        if not row:
            raise HTTPException(status_code=404, detail="Tenant tidak ditemukan")

        statuses = {
            "company_active": bool(row["company_active"]),
            "branch_active": bool(row["branch_active"]),
            "db_connection_active": bool(row["connection_active"]),
        }
        if payload.is_active and not all(statuses.values()):
            inactive = [name for name, active in statuses.items() if not active]
            raise HTTPException(
                status_code=400,
                detail=("Tenant tidak dapat diaktifkan karena status nonaktif: "
                        + ", ".join(inactive)))

        await pool.execute(
            "UPDATE tenants SET is_active = $1, updated_at = CURRENT_TIMESTAMP "
            "WHERE branch_code = $2 AND diputus_pada IS NULL", payload.is_active, branch_code)
        return {
            "branch_code": branch_code,
            "db_connection_id": row["db_connection_id"],
            "is_active": payload.is_active,
            "effective_access": payload.is_active and all(statuses.values()),
            **statuses,
            "message": f"Tenant cabang {branch_code} berhasil "
                       f"{'diaktifkan' if payload.is_active else 'dinonaktifkan'}",
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error setting tenant status %s: %s", branch_code, e)
        raise HTTPException(status_code=500, detail="Internal server error")


@router.delete("/tenants/{branch_code}")
@audit_admin("tenant-delete", target="branch_code", branch="branch_code")
async def delete_tenant(branch_code: str, user: dict = Depends(require_admin_role)):
    """Putuskan koneksi database dari cabang.

    Baris tenant TIDAK dihapus: KB, kuota, dan langganan cabang tetap tersimpan dan pulih saat cabang
    disambungkan lagi. Hapus permanen lewat DELETE /tenants/{kode}/permanen (admin root).
    """
    try:
        pool = await get_core_pool()
        result = await pool.execute(
            "UPDATE tenants SET is_active = FALSE, diputus_pada = CURRENT_TIMESTAMP, diputus_oleh = $2, "
            "updated_at = CURRENT_TIMESTAMP WHERE branch_code = $1 AND diputus_pada IS NULL",
            branch_code, user.get("user_id"))
        if result == "UPDATE 0":
            raise HTTPException(status_code=404, detail="Tenant tidak ditemukan")
        return {"message": f"Koneksi database cabang {branch_code} berhasil diputus. "
                           "KB dan kuota cabang tetap tersimpan."}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting tenant {branch_code}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.delete("/tenants/{branch_code}/permanen")
@audit_admin("tenant-delete-permanent", target="branch_code", branch="branch_code")
async def delete_tenant_permanen(branch_code: str, user: dict = Depends(require_platform_admin)):
    """Hapus permanen tenant yang sudah diputus. Khusus admin root.

    Isi baris (KB, kuota, langganan) dikembalikan di respons sebagai ekspor terakhir sebelum dihapus.
    """
    if not user.get("is_root_admin"):
        raise HTTPException(status_code=403, detail="Hapus permanen tenant khusus admin root.")
    try:
        pool = await get_core_pool()
        async with pool.acquire() as conn, conn.transaction():
            row = await conn.fetchrow(
                "SELECT * FROM tenants WHERE branch_code = $1 FOR UPDATE", branch_code)
            if not row:
                raise HTTPException(status_code=404, detail="Tenant tidak ditemukan")
            if row.get("diputus_pada") is None:
                raise HTTPException(status_code=400,
                                    detail="Putuskan koneksi cabang dulu sebelum menghapus permanen.")
            await conn.execute("DELETE FROM tenants WHERE branch_code = $1", branch_code)
            # Hapus permanen tanpa jejak tidak boleh terjadi: audit gagal = penghapusan dibatalkan.
            await catat_admin_wajib(conn, user, "tenant-delete-permanent-commit", branch_code, branch=branch_code)
        ekspor = {k: v for k, v in dict(row).items() if k != "schema_config_json"}
        return {"message": f"Tenant cabang {branch_code} dihapus permanen.",
                "ekspor": jsonable_encoder(ekspor)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting tenant {branch_code}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/tenants/{branch_code}/test-connection")
@audit_admin("tenant-test-connection", target="branch_code", branch="branch_code")
async def test_tenant_connection(branch_code: str, user: dict = Depends(require_admin_role)):
    from app.services.source_probe import probe_source
    pool=await get_core_pool()
    row=await pool.fetchrow("SELECT dc.*,t.schema_config_json FROM tenants t JOIN db_connections dc ON dc.id=t.db_connection_id WHERE t.branch_code=$1",branch_code)
    if not row:raise HTTPException(404,detail='Tenant tidak ditemukan')
    return await probe_source(row,schema_loaded=bool(row['schema_config_json']))


@router.post("/tenants/{branch_code}/refresh-schema")
@audit_admin("tenant-refresh-schema", target="branch_code", branch="branch_code")
async def refresh_tenant_schema(branch_code: str, user: dict = Depends(require_admin_role)):
    pool=await get_core_pool()
    exists=await pool.fetchval('SELECT EXISTS(SELECT 1 FROM tenants WHERE branch_code=$1)',branch_code)
    if not exists:raise HTTPException(404,detail='Tenant tidak ditemukan')
    count=await _introspect_dan_simpan(pool,branch_code)
    if count is None:raise HTTPException(502,detail='Introspeksi gagal. Periksa koneksi, izin dan cakupan skema. Snapshot sebelumnya dipertahankan.')
    raw=await pool.fetchval('SELECT schema_config_json FROM tenants WHERE branch_code=$1',branch_code)
    schema=json.loads(raw) if isinstance(raw,str) else raw
    columns=sum(len(info.get('columns') or []) for info in schema['tables'].values())
    return {'message':f'Skema {branch_code} diperbarui: {count} tabel/view','tables':count,'columns':columns}
