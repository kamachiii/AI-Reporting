"""Penyimpanan perusahaan dan cabang untuk router `admin/companies` (review 4.3, TD-17).

Pool diterima dari router (tes mengganti `get_core_pool` milik router). Penolakan berupa galat domain;
router memetakannya ke status dan pesan HTTP yang sama dengan sebelum pemindahan.
"""
from __future__ import annotations

import asyncpg

from app.services.galat_domain import PermintaanDitolak, TidakDitemukan
from app.services import wilayah_admin


async def daftar_perusahaan(pool) -> list[dict]:
    rows = await pool.fetch("SELECT code, name, address, is_active FROM companies")
    return [{"code": r["code"], "name": r["name"], "address": r["address"], "is_active": r["is_active"]} for r in rows]


async def buat_perusahaan(pool, code: str, name: str, address: str) -> None:
    try:
        await pool.execute("INSERT INTO companies (code, name, address) VALUES ($1, $2, $3)", code, name, address)
    except asyncpg.exceptions.UniqueViolationError as e:
        raise PermintaanDitolak("Kode perusahaan sudah digunakan") from e


async def ubah_perusahaan(pool, code: str, name: str, address: str, is_active: bool) -> None:
    """Ubah metadata dan gerbang akses perusahaan saja; status cabang tidak pernah ikut diubah."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            exists = await conn.fetchval("SELECT 1 FROM companies WHERE code=$1", code)
            if not exists:
                raise TidakDitemukan("Perusahaan tidak ditemukan")
            await conn.execute(
                "UPDATE companies SET name=$1, address=$2, is_active=$3 WHERE code=$4",
                name, address, is_active, code
            )


async def hapus_perusahaan(pool, code: str) -> None:
    """Hapus perusahaan + seluruh cabangnya dalam satu transaksi; ditolak bila masih ada tenant terpasang."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            exists = await conn.fetchval("SELECT 1 FROM companies WHERE code=$1", code)
            if not exists:
                raise TidakDitemukan("Perusahaan tidak ditemukan")
            tenant_count = await conn.fetchval("""
                SELECT COUNT(*) FROM tenants t
                JOIN branches b ON t.branch_code = b.code
                WHERE b.company_code = $1
            """, code)
            if tenant_count and int(tenant_count) > 0:
                raise PermintaanDitolak(
                    f"Tidak dapat menghapus: {tenant_count} konfigurasi database (tenant) masih terhubung. "
                    "Putuskan tenant, lalu admin root menghapus permanen.")
            await conn.execute("""
                DELETE FROM user_branches WHERE branches_code IN (
                    SELECT code FROM branches WHERE company_code = $1
                )
            """, code)
            await conn.execute("DELETE FROM branches WHERE company_code = $1", code)
            await conn.execute("DELETE FROM companies WHERE code = $1", code)


async def daftar_cabang(pool) -> list[dict]:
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


async def buat_cabang(pool, code: str, name: str, company_code: str, address: str) -> None:
    company = await pool.fetchrow(
        "SELECT is_active FROM companies WHERE code = $1",
        company_code)
    if not company:
        raise PermintaanDitolak(f"Perusahaan '{company_code}' tidak ditemukan")
    if not company["is_active"]:
        raise PermintaanDitolak(
            f"Perusahaan '{company_code}' sedang nonaktif; aktifkan perusahaan sebelum menambahkan cabang.")
    try:
        await pool.execute("INSERT INTO branches (code, name, company_code, address) VALUES ($1, $2, $3, $4)",
                           code, name, company_code, address)
    except asyncpg.exceptions.UniqueViolationError as e:
        raise PermintaanDitolak("Kode cabang sudah digunakan") from e
    except asyncpg.exceptions.ForeignKeyViolationError as e:
        raise PermintaanDitolak(f"Perusahaan '{company_code}' tidak ditemukan") from e


async def ubah_cabang(pool, code: str, name: str, address: str, is_active: bool) -> None:
    exists = await pool.fetchval("SELECT 1 FROM branches WHERE code = $1", code)
    if not exists:
        raise TidakDitemukan("Cabang tidak ditemukan")
    if not is_active:
        await wilayah_admin.pastikan_cabang_tidak_dipakai(pool, code, "dinonaktifkan")
    await pool.execute("UPDATE branches SET name=$1, address=$2, is_active=$3 WHERE code=$4",
                       name, address, is_active, code)


async def ubah_status_cabang(pool, code: str, is_active: bool) -> None:
    exists = await pool.fetchval("SELECT 1 FROM branches WHERE code = $1", code)
    if not exists:
        raise TidakDitemukan("Cabang tidak ditemukan")
    if not is_active:
        await wilayah_admin.pastikan_cabang_tidak_dipakai(pool, code, "dinonaktifkan")
    await pool.execute(
        "UPDATE branches SET is_active = $1, updated_at = CURRENT_TIMESTAMP WHERE code = $2",
        is_active, code)


async def hapus_cabang(pool, code: str) -> None:
    tenant_exists = await pool.fetchval("SELECT 1 FROM tenants WHERE branch_code = $1", code)
    if tenant_exists:
        raise PermintaanDitolak(
            "Tidak dapat menghapus: cabang masih punya tenant (termasuk yang diputus). "
            "Admin root perlu menghapus permanen tenant itu dulu.")
    # role_kategori.branch_code memakai ON DELETE CASCADE: tanpa penjaga ini
    # pemberian dan pencabutan kategori cabang itu terhapus tanpa jejak.
    await wilayah_admin.pastikan_cabang_tidak_dipakai(pool, code, "dihapus")
    await pool.execute("DELETE FROM branches WHERE code=$1", code)


async def daftar_cabang_dengan_tenant(pool) -> list[dict]:
    """Cabang + metadata tenant (tanpa password), dipakai TargetPicker cakupan tenant."""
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
