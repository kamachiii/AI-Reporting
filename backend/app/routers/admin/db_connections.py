"""Endpoints admin untuk Registry Database (db_connections).

Model: kredensial database didaftarkan sekali di sini; cabang
(tenants) hanya menunjuk ke salah satu entri registry.
Satu cabang = satu database; satu database boleh dipakai banyak cabang.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError
import asyncpg
import logging
import json
from app.services.database_source import SourceConfig, engine_catalog, validate_connection_options

from app.core.database import get_core_pool
from app.core.security import require_admin_role, encrypt_credential
from app.services.admin_audit import audit_admin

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


def merge_connection_source(payload,previous):
    incoming=payload.model_dump()
    for key in ('db_engine','db_schemas','connection_options'):
        if key not in payload.model_fields_set and key in previous:incoming[key]=previous[key]
    if incoming['db_engine']!=previous.get('db_engine','postgresql') and 'db_schemas' not in payload.model_fields_set:
        incoming['db_schemas']=None
    if incoming['db_engine'] in {'mysql','mariadb','clickhouse'} and 'db_schemas' not in payload.model_fields_set:
        incoming['db_schemas']=[incoming['db_name']]
    return SourceConfig(**incoming)


@router.get('/db-engines')
async def get_db_engines(user: dict = Depends(require_admin_role)):
    return engine_catalog()


@router.get("/db-connections")
async def get_db_connections(user: dict = Depends(require_admin_role)):
    """Daftar semua database terdaftar (tanpa password)."""
    try:
        pool = await get_core_pool()
        rows = await pool.fetch("""
            SELECT dc.id, dc.name, dc.db_host, dc.db_port, dc.db_name,
                   dc.db_username, dc.is_active, dc.db_engine, dc.db_schemas,
                   dc.connection_options, dc.source_revision,
                   COUNT(t.branch_code) AS used_by
            FROM db_connections dc
            LEFT JOIN tenants t ON t.db_connection_id = dc.id AND t.diputus_pada IS NULL
            GROUP BY dc.id
            ORDER BY dc.name
        """)
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "db_host": r["db_host"],
                "db_port": r["db_port"],
                "db_name": r["db_name"],
                "db_username": r["db_username"],
                "is_active": r["is_active"],
                "used_by": int(r["used_by"]),
                **{key:r[key] for key in ('db_engine','db_schemas','connection_options','source_revision')},
            } for r in rows
        ]
    except Exception as e:
        logger.error(f"Error fetching db connections: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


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
    try:
        pool = await get_core_pool()
        encrypted = encrypt_credential(payload.db_password)
        new_id = await pool.fetchval("""
            INSERT INTO db_connections (name, db_host, db_port, db_name, db_username, db_password,db_engine,db_schemas,connection_options)
            VALUES ($1, $2, $3, $4, $5, $6,$7,$8::jsonb,$9::jsonb)
            RETURNING id
        """, payload.name.strip(), payload.db_host, payload.db_port,
            payload.db_name, payload.db_username, encrypted,payload.db_engine,
            json.dumps(payload.db_schemas),payload.connection_options.model_dump_json())
        return {"message": f"Database '{payload.name}' berhasil didaftarkan", "id": new_id}
    except asyncpg.exceptions.UniqueViolationError:
        raise HTTPException(status_code=400, detail=f"Nama database '{payload.name}' sudah digunakan")
    except Exception as e:
        logger.error(f"Error creating db connection: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.put("/db-connections/{conn_id}")
@audit_admin("db-connection-update", target="conn_id")
async def update_db_connection(conn_id: int, payload: DbConnectionCreate, user: dict = Depends(require_admin_role)):
    """Update entri registry. Password kosong = tidak diubah."""
    try:
        pool = await get_core_pool()
        if not payload.name.strip():raise HTTPException(400,detail='Nama database wajib diisi')
        async with pool.acquire() as connection:
            async with connection.transaction():
                existing=await connection.fetchrow('SELECT * FROM db_connections WHERE id=$1 FOR UPDATE',conn_id)
                if not existing:raise HTTPException(status_code=404,detail="Database tidak ditemukan")
                previous=dict(existing)
                source=merge_connection_source(payload,previous)
                options_changed='connection_options' in payload.model_fields_set or source.db_engine!=previous.get('db_engine','postgresql')
                if options_changed:
                    try:
                        validate_connection_options(source.db_engine,source.connection_options)
                    except ValueError as error:
                        raise HTTPException(status_code=422,detail=str(error))
                # Password lama hanya boleh dipertahankan untuk host/port/engine yang sama: tanpa ini, sesi admin yang
                # dicuri bisa mengarahkan password tersimpan ke server penyerang lewat test-connection.
                tujuan_berubah=(payload.db_host!=previous.get('db_host') or source.db_port!=previous.get('db_port')
                                or source.db_engine!=previous.get('db_engine','postgresql'))
                if tujuan_berubah and not payload.db_password.strip():
                    raise HTTPException(400,detail='Host, port, atau engine berubah: isi ulang password database.')
                encrypted=encrypt_credential(payload.db_password) if payload.db_password.strip() else previous.get('db_password')
                changed=any(getattr(payload,k)!=previous.get(k) for k in ('db_host','db_name','db_username')) or bool(payload.db_password.strip())
                changed=changed or any(source.model_dump().get(k)!=SourceConfig(**previous).model_dump().get(k) for k in ('db_engine','db_port','db_schemas','connection_options'))
                await connection.execute("""UPDATE db_connections SET name=$1,db_host=$2,db_port=$3,db_name=$4,db_username=$5,
                    db_password=$6,db_engine=$7,db_schemas=$8::jsonb,connection_options=$9::jsonb,
                    source_revision=source_revision+$10 WHERE id=$11""",payload.name.strip(),payload.db_host,source.db_port,
                    payload.db_name,payload.db_username,encrypted,source.db_engine,json.dumps(source.db_schemas),
                    source.connection_options.model_dump_json(),int(changed),conn_id)
        return {"message": "Database berhasil diperbarui"}
    except HTTPException:
        raise
    except ValidationError:
        raise HTTPException(422,detail='Konfigurasi engine, skema, atau koneksi tidak valid.')
    except asyncpg.exceptions.UniqueViolationError:
        raise HTTPException(status_code=400, detail=f"Nama database '{payload.name}' sudah digunakan")
    except Exception as e:
        logger.error(f"Error updating db connection {conn_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.put("/db-connections/{conn_id}/status")
@audit_admin("db-connection-status", target="conn_id")
async def set_db_connection_status(
        conn_id: int, payload: DbConnectionStatusUpdate,
        user: dict = Depends(require_admin_role)):
    """Toggle registry availability without probing or removing mappings."""
    try:
        pool = await get_core_pool()
        row = await pool.fetchrow(
            "UPDATE db_connections SET is_active = $1 WHERE id = $2 "
            "RETURNING id, name, is_active",
            payload.is_active, conn_id)
        if not row:
            raise HTTPException(status_code=404, detail="Database tidak ditemukan")
        used_by = await pool.fetchval(
            "SELECT COUNT(*) FROM tenants WHERE db_connection_id = $1 AND diputus_pada IS NULL", conn_id)
        return {
            "id": row["id"],
            "name": row["name"],
            "is_active": row["is_active"],
            "used_by": int(used_by or 0),
            "message": (
                f"Database '{row['name']}' berhasil "
                f"{'diaktifkan' if payload.is_active else 'dinonaktifkan'}; "
                "pemetaan tenant tetap tersimpan."),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error setting db connection status %s: %s", conn_id, e)
        raise HTTPException(status_code=500, detail="Internal server error")


@router.delete("/db-connections/{conn_id}")
@audit_admin("db-connection-delete", target="conn_id")
async def delete_db_connection(conn_id: int, user: dict = Depends(require_admin_role)):
    """Hapus entri registry. Ditolak jika masih ada cabang yang memakainya."""
    try:
        pool = await get_core_pool()
        pemakai = await pool.fetchrow(
            "SELECT COUNT(*) FILTER (WHERE diputus_pada IS NULL) AS aktif, "
            "COUNT(*) FILTER (WHERE diputus_pada IS NOT NULL) AS diputus "
            "FROM tenants WHERE db_connection_id = $1", conn_id)
        used = int((pemakai or {}).get("aktif") or 0)
        diputus = int((pemakai or {}).get("diputus") or 0)
        if used > 0:
            raise HTTPException(
                status_code=400,
                detail=f"Tidak dapat menghapus: {used} cabang masih menggunakan database ini. Putuskan dulu dari cabang tersebut."
            )
        if diputus > 0:
            # Cabang diputus masih menyimpan KB dan kuota yang menunjuk entri ini (migrasi 044).
            raise HTTPException(
                status_code=400,
                detail=f"Tidak dapat menghapus: {diputus} cabang diputus masih menyimpan KB untuk database ini. "
                       "Admin root perlu hapus permanen tenant itu dulu."
            )
        result = await pool.execute("DELETE FROM db_connections WHERE id = $1", conn_id)
        if result == "DELETE 0":
            raise HTTPException(status_code=404, detail="Database tidak ditemukan")
        return {"message": "Database berhasil dihapus dari registry"}
    except HTTPException:
        raise
    except asyncpg.exceptions.ForeignKeyViolationError:
        # FK migrasi 046: tenant dibuat bersamaan dengan penghapusan ini.
        raise HTTPException(status_code=400, detail="Tidak dapat menghapus: database ini masih dipakai cabang.")
    except Exception as e:
        logger.error(f"Error deleting db connection {conn_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/db-connections/{conn_id}/test-connection")
@audit_admin("db-connection-test", target="conn_id")
async def test_db_connection(conn_id: int, user: dict = Depends(require_admin_role)):
    """Tes koneksi nyata ke database yang terdaftar (dekripsi password)."""
    from app.services.source_probe import probe_source,current_schema_loaded
    pool=await get_core_pool()
    row=await pool.fetchrow("SELECT * FROM db_connections WHERE id=$1",conn_id)
    if not row:raise HTTPException(status_code=404,detail="Database tidak ditemukan")
    snapshots=await pool.fetchval("SELECT jsonb_agg(schema_config_json) FROM tenants WHERE db_connection_id=$1",conn_id)
    return await probe_source(row,schema_loaded=current_schema_loaded(row,snapshots))
