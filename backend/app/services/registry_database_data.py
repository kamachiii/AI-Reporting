"""Penyimpanan registry database (`db_connections`) untuk router `admin/db_connections` (review 4.3, TD-17).

Pool diterima dari router. Enkripsi password tetap di router (tes mengganti `encrypt_credential` milik router);
service menerima nilai terenkripsi. Penolakan berupa galat domain dengan status dan pesan HTTP yang sama.
"""
from __future__ import annotations

import json

import asyncpg

from app.services.database_source import SourceConfig, validate_connection_options
from app.services.dialek import dialek
from app.services.galat_domain import PermintaanDitolak, TidakDitemukan, TidakValid


def merge_connection_source(payload, previous):
    incoming=payload.model_dump()
    for key in ('db_engine','db_schemas','connection_options'):
        if key not in payload.model_fields_set and key in previous:incoming[key]=previous[key]
    if incoming['db_engine']!=previous.get('db_engine','postgresql') and 'db_schemas' not in payload.model_fields_set:
        incoming['db_schemas']=None
    if dialek(incoming['db_engine']).satu_database and 'db_schemas' not in payload.model_fields_set:
        incoming['db_schemas']=[incoming['db_name']]
    return SourceConfig(**incoming)


async def daftar_koneksi(pool) -> list[dict]:
    """Daftar semua database terdaftar (tanpa password); tenant diputus tidak dihitung sebagai pemakai."""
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


async def buat_koneksi(pool, payload, encrypted: str) -> int:
    try:
        return await pool.fetchval("""
            INSERT INTO db_connections (name, db_host, db_port, db_name, db_username, db_password,db_engine,db_schemas,connection_options)
            VALUES ($1, $2, $3, $4, $5, $6,$7,$8::jsonb,$9::jsonb)
            RETURNING id
        """, payload.name.strip(), payload.db_host, payload.db_port,
            payload.db_name, payload.db_username, encrypted,payload.db_engine,
            json.dumps(payload.db_schemas),payload.connection_options.model_dump_json())
    except asyncpg.exceptions.UniqueViolationError as e:
        raise PermintaanDitolak(f"Nama database '{payload.name}' sudah digunakan") from e


async def ubah_koneksi(pool, conn_id: int, payload, encrypted_baru: str | None) -> None:
    """Ubah entri registry. `encrypted_baru` None = password lama dipertahankan (hanya bila tujuan tetap).

    `pydantic.ValidationError` dari konfigurasi sumber dibiarkan naik; router memetakannya ke 422.
    """
    try:
        async with pool.acquire() as connection:
            async with connection.transaction():
                existing=await connection.fetchrow('SELECT * FROM db_connections WHERE id=$1 FOR UPDATE',conn_id)
                if not existing:raise TidakDitemukan("Database tidak ditemukan")
                previous=dict(existing)
                source=merge_connection_source(payload,previous)
                options_changed='connection_options' in payload.model_fields_set or source.db_engine!=previous.get('db_engine','postgresql')
                if options_changed:
                    try:
                        validate_connection_options(source.db_engine,source.connection_options)
                    except ValueError as error:
                        raise TidakValid(str(error)) from error
                # Password lama hanya boleh dipertahankan untuk host/port/engine yang sama: tanpa ini, sesi admin yang
                # dicuri bisa mengarahkan password tersimpan ke server penyerang lewat test-connection.
                tujuan_berubah=(payload.db_host!=previous.get('db_host') or source.db_port!=previous.get('db_port')
                                or source.db_engine!=previous.get('db_engine','postgresql'))
                if tujuan_berubah and encrypted_baru is None:
                    raise PermintaanDitolak('Host, port, atau engine berubah: isi ulang password database.')
                encrypted=encrypted_baru if encrypted_baru is not None else previous.get('db_password')
                changed=any(getattr(payload,k)!=previous.get(k) for k in ('db_host','db_name','db_username')) or encrypted_baru is not None
                changed=changed or any(source.model_dump().get(k)!=SourceConfig(**previous).model_dump().get(k) for k in ('db_engine','db_port','db_schemas','connection_options'))
                await connection.execute("""UPDATE db_connections SET name=$1,db_host=$2,db_port=$3,db_name=$4,db_username=$5,
                    db_password=$6,db_engine=$7,db_schemas=$8::jsonb,connection_options=$9::jsonb,
                    source_revision=source_revision+$10 WHERE id=$11""",payload.name.strip(),payload.db_host,source.db_port,
                    payload.db_name,payload.db_username,encrypted,source.db_engine,json.dumps(source.db_schemas),
                    source.connection_options.model_dump_json(),int(changed),conn_id)
    except asyncpg.exceptions.UniqueViolationError as e:
        raise PermintaanDitolak(f"Nama database '{payload.name}' sudah digunakan") from e


async def ubah_status_koneksi(pool, conn_id: int, is_active: bool) -> dict:
    """Ubah ketersediaan registry tanpa probe dan tanpa menghapus pemetaan tenant."""
    row = await pool.fetchrow(
        "UPDATE db_connections SET is_active = $1 WHERE id = $2 "
        "RETURNING id, name, is_active",
        is_active, conn_id)
    if not row:
        raise TidakDitemukan("Database tidak ditemukan")
    used_by = await pool.fetchval(
        "SELECT COUNT(*) FROM tenants WHERE db_connection_id = $1 AND diputus_pada IS NULL", conn_id)
    return {
        "id": row["id"],
        "name": row["name"],
        "is_active": row["is_active"],
        "used_by": int(used_by or 0),
        "message": (
            f"Database '{row['name']}' berhasil "
            f"{'diaktifkan' if is_active else 'dinonaktifkan'}; "
            "pemetaan tenant tetap tersimpan."),
    }


async def hapus_koneksi(pool, conn_id: int) -> None:
    """Hapus entri registry. Ditolak jika masih ada cabang (aktif atau diputus) yang memakainya."""
    try:
        pemakai = await pool.fetchrow(
            "SELECT COUNT(*) FILTER (WHERE diputus_pada IS NULL) AS aktif, "
            "COUNT(*) FILTER (WHERE diputus_pada IS NOT NULL) AS diputus "
            "FROM tenants WHERE db_connection_id = $1", conn_id)
        used = int((pemakai or {}).get("aktif") or 0)
        diputus = int((pemakai or {}).get("diputus") or 0)
        if used > 0:
            raise PermintaanDitolak(
                f"Tidak dapat menghapus: {used} cabang masih menggunakan database ini. Putuskan dulu dari cabang tersebut.")
        if diputus > 0:
            # Cabang diputus masih menyimpan KB dan kuota yang menunjuk entri ini (migrasi 044).
            raise PermintaanDitolak(
                f"Tidak dapat menghapus: {diputus} cabang diputus masih menyimpan KB untuk database ini. "
                "Admin root perlu hapus permanen tenant itu dulu.")
        result = await pool.execute("DELETE FROM db_connections WHERE id = $1", conn_id)
        if result == "DELETE 0":
            raise TidakDitemukan("Database tidak ditemukan")
    except asyncpg.exceptions.ForeignKeyViolationError as e:
        # FK migrasi 046: tenant dibuat bersamaan dengan penghapusan ini.
        raise PermintaanDitolak("Tidak dapat menghapus: database ini masih dipakai cabang.") from e


# Probe hanya butuh metadata `source` dan apakah `tables` berisi (source_probe.current_schema_loaded); snapshot
# lengkap (~1 MB per tenant) tidak dikirim dari database. SQL ditulis utuh supaya gerbang
# test_sql_router_integrasi bisa mem-prepare-nya.


async def ambil_untuk_tes(pool, conn_id: int):
    """Baris registry (dengan password terenkripsi) dan snapshot skema tenant pemakainya, untuk probe koneksi."""
    row=await pool.fetchrow("SELECT * FROM db_connections WHERE id=$1",conn_id)
    if not row:raise TidakDitemukan("Database tidak ditemukan")
    snapshots=await pool.fetchval(
        "SELECT jsonb_agg(jsonb_build_object('source', schema_config_json->'source', 'tables', "
        "COALESCE(schema_config_json->'tables' NOT IN ('{}'::jsonb, '[]'::jsonb, 'null'::jsonb), FALSE))) "
        "FROM tenants WHERE db_connection_id=$1",conn_id)
    return row, snapshots


async def daftar_untuk_probe(pool):
    """Semua entri registry + snapshot skema tenant pemakainya, untuk status koneksi (router admin/db_status)."""
    return await pool.fetch(
        "SELECT dc.*, (SELECT jsonb_agg(jsonb_build_object('source', t.schema_config_json->'source', 'tables', "
        "COALESCE(t.schema_config_json->'tables' NOT IN ('{}'::jsonb, '[]'::jsonb, 'null'::jsonb), FALSE))) "
        "FROM tenants t WHERE t.db_connection_id=dc.id) AS schema_snapshots FROM db_connections dc"
    )
