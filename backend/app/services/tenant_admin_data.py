"""Query pemetaan tenant (cabang -> database registry) untuk router `admin/tenants` (review 4.3, TD-17).

Hanya pembacaan dan penulisan data, kecuali hapus permanen yang berjalan utuh di sini (kunci baris, hapus, dan audit
wajib dalam satu transaksi). Validasi status lapisan akses, introspeksi skema, dan pesan HTTP tetap di router.
Pool diterima dari router (tes mengganti `get_core_pool` milik router).
"""
from __future__ import annotations

from app.services.admin_audit import catat_admin_wajib
from app.services.galat_domain import PermintaanDitolak, TidakDitemukan

# Sambung ulang cabang yang diputus (migrasi 044): KB, kuota, dan langganan dipertahankan, skema dibaca ulang.
SQL_SAMBUNG_ULANG = (
    "UPDATE tenants SET db_connection_id = $2, schema_config_json = '{}'::jsonb, is_active = TRUE, "
    "diputus_pada = NULL, diputus_oleh = NULL, updated_at = CURRENT_TIMESTAMP WHERE branch_code = $1")


async def status_cabang(pool, branch_code: str):
    return await pool.fetchrow(
        "SELECT b.is_active AS branch_aktif, c.is_active AS company_aktif "
        "FROM branches b JOIN companies c ON c.code = b.company_code "
        "WHERE b.code = $1", branch_code)


async def sumber_tenant(pool, branch_code: str):
    """Baris registry (dengan kredensial terenkripsi) yang dipakai tenant, untuk introspeksi."""
    return await pool.fetchrow("SELECT dc.* FROM tenants t JOIN db_connections dc ON dc.id=t.db_connection_id WHERE t.branch_code=$1",branch_code)


async def simpan_skema(pool, branch_code: str, schema_json: str, db_connection_id: int, source_revision) -> str:
    """Simpan snapshot hanya bila sumber dan revisinya tidak berubah selama introspeksi; kembalikan status perintah."""
    return await pool.execute("""UPDATE tenants SET schema_config_json=$2::jsonb,updated_at=CURRENT_TIMESTAMP
        WHERE branch_code=$1 AND db_connection_id=$3 AND EXISTS(SELECT 1 FROM db_connections WHERE id=$3 AND source_revision=$4)""",
        branch_code,schema_json,db_connection_id,source_revision)


async def daftar_tenant(pool):
    """Tenant yang tersambung (tenant diputus tidak ikut); password tidak pernah dibaca."""
    return await pool.fetch("""
        SELECT t.branch_code, t.db_connection_id,
               dc.name AS db_name_label, dc.db_host, dc.db_port,
               dc.db_name, dc.db_username, dc.db_engine,
               t.is_active, b.is_active AS branch_active,
               c.is_active AS company_active,
               dc.is_active AS db_connection_active,
               t.zona_waktu_data
        FROM tenants t
        JOIN branches b ON b.code = t.branch_code
        JOIN companies c ON c.code = b.company_code
        JOIN db_connections dc ON dc.id = t.db_connection_id
        WHERE t.diputus_pada IS NULL
        ORDER BY t.branch_code
    """)


async def registry(pool, db_connection_id: int):
    return await pool.fetchrow(
        "SELECT id, is_active FROM db_connections WHERE id = $1", db_connection_id)


async def registry_aktif(pool, db_connection_id: int):
    """None bila tidak terdaftar, selain itu status aktifnya."""
    return await pool.fetchval(
        "SELECT is_active FROM db_connections WHERE id = $1", db_connection_id)


async def status_putus(pool, branch_code: str):
    return await pool.fetchrow(
        "SELECT diputus_pada FROM tenants WHERE branch_code = $1", branch_code)


async def pemetaan(pool, branch_code: str):
    return await pool.fetchrow(
        "SELECT db_connection_id, diputus_pada FROM tenants WHERE branch_code = $1", branch_code)


async def sambung_ulang(pool, branch_code: str, db_connection_id: int) -> None:
    await pool.execute(SQL_SAMBUNG_ULANG, branch_code, db_connection_id)


async def sisipkan_tenant(pool, branch_code: str, db_connection_id: int) -> None:
    await pool.execute("""
        INSERT INTO tenants (branch_code, db_connection_id)
        VALUES ($1, $2)
    """, branch_code, db_connection_id)


async def sisipkan_tenant_kosong(pool, branch_code: str, db_connection_id: int) -> None:
    await pool.execute("""
        INSERT INTO tenants (branch_code, db_connection_id, schema_config_json, is_active, updated_at)
        VALUES ($1, $2, '{}'::jsonb, TRUE, CURRENT_TIMESTAMP)
    """, branch_code, db_connection_id)


async def ganti_sumber(pool, branch_code: str, db_connection_id: int) -> None:
    await pool.execute("""
        UPDATE tenants SET db_connection_id = $1, schema_config_json = '{}'::jsonb,
            updated_at = CURRENT_TIMESTAMP
        WHERE branch_code = $2
    """, db_connection_id, branch_code)


async def lapisan_akses(pool, branch_code: str):
    """Status perusahaan, cabang, dan registry untuk tenant tersambung (tenant diputus diabaikan)."""
    return await pool.fetchrow("""
        SELECT t.db_connection_id, b.is_active AS branch_active,
               c.is_active AS company_active, dc.is_active AS connection_active
        FROM tenants t
        LEFT JOIN branches b ON b.code = t.branch_code
        LEFT JOIN companies c ON c.code = b.company_code
        LEFT JOIN db_connections dc ON dc.id = t.db_connection_id
        WHERE t.branch_code = $1 AND t.diputus_pada IS NULL
    """, branch_code)


class MigrasiBelumDiterapkan(RuntimeError):
    """Kolom yang dibutuhkan belum ada di database inti."""


async def ubah_zona_waktu(pool, branch_code: str, zona: str) -> bool:
    """Simpan zona waktu data tenant (migrasi 051); False bila tenant tidak ditemukan."""
    import asyncpg
    try:
        status = await pool.execute(
            "UPDATE tenants SET zona_waktu_data = $2, updated_at = CURRENT_TIMESTAMP "
            "WHERE branch_code = $1 AND diputus_pada IS NULL", branch_code, zona)
    except asyncpg.UndefinedColumnError as error:
        raise MigrasiBelumDiterapkan("051_zona_waktu_data") from error
    return status != "UPDATE 0"


async def ubah_status(pool, branch_code: str, is_active: bool) -> None:
    await pool.execute(
        "UPDATE tenants SET is_active = $1, updated_at = CURRENT_TIMESTAMP "
        "WHERE branch_code = $2 AND diputus_pada IS NULL", is_active, branch_code)


async def putuskan(pool, branch_code: str, user_id) -> str:
    """Tandai tenant diputus tanpa menghapus baris (KB, kuota, langganan tetap); kembalikan status perintah."""
    return await pool.execute(
        "UPDATE tenants SET is_active = FALSE, diputus_pada = CURRENT_TIMESTAMP, diputus_oleh = $2, "
        "updated_at = CURRENT_TIMESTAMP WHERE branch_code = $1 AND diputus_pada IS NULL",
        branch_code, user_id)


async def hapus_permanen(pool, user: dict, branch_code: str) -> dict:
    """Hapus tenant yang sudah diputus; kembalikan isi baris lama sebagai ekspor terakhir."""
    async with pool.acquire() as conn, conn.transaction():
        row = await conn.fetchrow(
            "SELECT * FROM tenants WHERE branch_code = $1 FOR UPDATE", branch_code)
        if not row:
            raise TidakDitemukan("Tenant tidak ditemukan")
        if row.get("diputus_pada") is None:
            raise PermintaanDitolak("Putuskan koneksi cabang dulu sebelum menghapus permanen.")
        await conn.execute("DELETE FROM tenants WHERE branch_code = $1", branch_code)
        # Hapus permanen tanpa jejak tidak boleh terjadi: audit gagal = penghapusan dibatalkan.
        await catat_admin_wajib(conn, user, "tenant-delete-permanent-commit", branch_code, branch=branch_code)
    return dict(row)


async def sumber_untuk_tes(pool, branch_code: str):
    return await pool.fetchrow("SELECT dc.*,(t.schema_config_json IS NOT NULL) AS schema_config_json FROM tenants t JOIN db_connections dc ON dc.id=t.db_connection_id WHERE t.branch_code=$1",branch_code)


async def tenant_ada(pool, branch_code: str) -> bool:
    return bool(await pool.fetchval('SELECT EXISTS(SELECT 1 FROM tenants WHERE branch_code=$1)',branch_code))


async def skema_tersimpan(pool, branch_code: str):
    return await pool.fetchval('SELECT schema_config_json FROM tenants WHERE branch_code=$1',branch_code)
