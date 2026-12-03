"""Query izin role (role_registry, role_permissions, role_source_permissions) untuk router `admin/roles` (review 4.3).

Hanya pembacaan dan penulisan data; validasi pola tabel/kolom, katalog skema, pesan HTTP, dan audit tetap di router.
Pool diterima dari router (tes mengganti `get_core_pool` milik router).
"""
from __future__ import annotations


async def daftar_role(pool):
    return await pool.fetch(
        "SELECT p.role, p.permission_mode, p.allowed_tables, p.denied_tables, p.denied_columns, "
        "p.allowed_branches_mode, p.updated_at, r.label, r.description, "
        "r.requires_source_mapping, "
        "(SELECT COUNT(*) FROM role_source_permissions sp "
        "JOIN db_connections dc ON dc.id = sp.db_connection_id "
        "WHERE sp.role = p.role AND dc.is_active = TRUE) AS mapped_source_count "
        "FROM role_permissions p LEFT JOIN role_registry r ON r.role = p.role "
        "WHERE r.is_active IS DISTINCT FROM FALSE ORDER BY p.role")


async def role_terdaftar(pool, role: str):
    return await pool.fetchval(
        "SELECT 1 FROM role_registry WHERE role = $1", role)


async def buat_role(pool, role: str, label: str, description: str) -> None:
    """Role baru tanpa akses data (wajib dipetakan ke sumber atau kategori dulu)."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "INSERT INTO role_registry "
                "(role, label, description, requires_source_mapping) "
                "VALUES ($1, $2, $3, TRUE)", role, label,
                description)
            await conn.execute(
                "INSERT INTO role_permissions "
                "(role, permission_mode, allowed_tables, denied_tables, "
                "denied_columns, allowed_branches_mode) "
                "VALUES ($1, 'unrestricted', '{}', '{}', '{}', 'own')", role)


async def sumber_aktif(pool, db_connection_id: int):
    """Identitas sumber aktif tanpa kredensial."""
    return await pool.fetchrow(
        "SELECT id, name, db_name FROM db_connections "
        "WHERE id = $1 AND is_active = TRUE", db_connection_id)


async def snapshot_skema_sumber(pool, db_connection_id: int):
    return await pool.fetchval(
        "SELECT schema_config_json FROM tenants WHERE db_connection_id = $1 "
        "AND is_active = TRUE ORDER BY updated_at DESC LIMIT 1", db_connection_id)


async def daftar_sumber(pool):
    return await pool.fetch(
        "SELECT dc.id, COALESCE(ska.mode, 'lama') AS mode "
        "FROM db_connections dc LEFT JOIN sumber_kategori_aktif ska "
        "ON ska.db_connection_id = dc.id "
        "WHERE dc.is_active = TRUE ORDER BY dc.name")


async def role_aktif(pool, role: str):
    return await pool.fetchval(
        "SELECT 1 FROM role_registry WHERE role = $1 AND is_active = TRUE", role)


async def pemetaan_sumber_role(pool, role: str):
    return await pool.fetch(
        "SELECT dc.id, dc.name, dc.db_name, "
        "(rp.db_connection_id IS NOT NULL) AS is_mapped, "
        "COALESCE(ska.mode, 'lama') AS mode "
        "FROM db_connections dc "
        "LEFT JOIN role_source_permissions rp "
        "ON rp.db_connection_id = dc.id AND rp.role = $1 "
        "LEFT JOIN sumber_kategori_aktif ska ON ska.db_connection_id = dc.id "
        "WHERE dc.is_active = TRUE ORDER BY dc.name", role)


async def izin_sumber(pool, role: str, db_connection_id: int):
    return await pool.fetchrow(
        "SELECT permission_mode, allowed_tables, denied_tables, denied_columns, updated_at "
        "FROM role_source_permissions WHERE role = $1 AND db_connection_id = $2",
        role, db_connection_id)


async def izin_tabel_sumber(pool, role: str, db_connection_id: int):
    return await pool.fetchrow(
        "SELECT permission_mode, allowed_tables, denied_tables "
        "FROM role_source_permissions WHERE role = $1 AND db_connection_id = $2",
        role, db_connection_id)


async def sumber_ada(pool, db_connection_id: int):
    return await pool.fetchval(
        "SELECT 1 FROM db_connections WHERE id = $1 AND is_active = TRUE",
        db_connection_id)


async def simpan_izin_sumber(pool, role: str, db_connection_id: int, permission_mode: str,
                             allowed: list[str], denied_tables: list[str], denied: list[str]) -> None:
    await pool.execute(
        "INSERT INTO role_source_permissions "
        "(role, db_connection_id, permission_mode, allowed_tables, denied_tables, denied_columns) "
        "VALUES ($1, $2, $3, $4, $5, $6) ON CONFLICT (role, db_connection_id) "
        "DO UPDATE SET permission_mode = EXCLUDED.permission_mode, "
        "allowed_tables = EXCLUDED.allowed_tables, denied_tables = EXCLUDED.denied_tables, "
        "denied_columns = EXCLUDED.denied_columns, diisi_migrasi_049 = FALSE, "
        "updated_at = CURRENT_TIMESTAMP",
        role, db_connection_id, permission_mode, allowed,
        denied_tables, denied)


async def izin_role_ada(pool, role: str):
    return await pool.fetchval(
        "SELECT 1 FROM role_permissions WHERE role = $1", role)


async def ubah_izin_role(pool, role: str, permission_mode: str, allowed: list[str],
                         denied_tables: list[str], denied: list[str], allowed_branches_mode: str) -> None:
    await pool.execute(
        "UPDATE role_permissions SET permission_mode = $1, allowed_tables = $2, "
        "denied_tables = $3, denied_columns = $4, allowed_branches_mode = $5, "
        "updated_at = CURRENT_TIMESTAMP WHERE role = $6",
        permission_mode, allowed, denied_tables, denied,
        allowed_branches_mode, role)


async def izin_role(pool, role: str):
    return await pool.fetchrow(
        "SELECT role, permission_mode, allowed_tables, denied_tables, denied_columns, "
        "allowed_branches_mode, updated_at FROM role_permissions "
        "WHERE role = $1", role)


async def cakupan_role(pool, role: str):
    return await pool.fetchrow(
        "SELECT role, denied_columns, allowed_branches_mode, updated_at "
        "FROM role_permissions WHERE role = $1", role)


async def ubah_cakupan_role(pool, role: str, denied: list[str], allowed_branches_mode: str) -> str:
    """Kembalikan status perintah (berakhiran ' 0' bila role tidak ada)."""
    return await pool.execute(
        "UPDATE role_permissions SET denied_columns = $1, "
        "allowed_branches_mode = $2, updated_at = CURRENT_TIMESTAMP "
        "WHERE role = $3", denied, allowed_branches_mode, role)
