"""Query akun untuk router `auth` (login dan /me), dipindah dari router (review 4.3, TD-17).

Hanya pembacaan. Keputusan (bcrypt, pesan 401/403, batas percobaan, token) tetap di router. Pool diterima dari
router (tes mengganti `get_core_pool` milik router).
"""
from __future__ import annotations


async def ambil_akun_login(pool, username: str):
    return await pool.fetchrow(
        "SELECT id, username, password_hash, role, is_active, token_version FROM users WHERE username = $1",
        username
    )


async def cabang_seluruh_perusahaan(pool, user_id: int) -> list[str]:
    """Role bermode `all`: semua cabang aktif di perusahaan aktif tempat cabang penugasan user berada."""
    rows = await pool.fetch(
        "SELECT DISTINCT target.code FROM user_branches ub "
        "JOIN branches anchor ON anchor.code = ub.branches_code "
        "JOIN companies c ON c.code = anchor.company_code "
        "JOIN branches target ON target.company_code = c.code "
        "JOIN companies target_company ON target_company.code = target.company_code "
        "WHERE ub.user_id = $1 AND anchor.is_active = true "
        "AND c.is_active = true AND target.is_active = true "
        "AND target_company.is_active = true", user_id)
    return [row["code"] for row in rows]


async def cabang_penugasan(pool, user_id: int) -> list[str]:
    """Cabang penugasan user yang aktif dan perusahaannya aktif."""
    rows = await pool.fetch("""
        SELECT b.code FROM user_branches ub
        JOIN branches b ON ub.branches_code = b.code
        JOIN companies c ON c.code = b.company_code
        WHERE ub.user_id = $1 AND b.is_active = true
          AND c.is_active = true
    """, user_id)
    return [row["code"] for row in rows]


async def ambil_akun_sesi(pool, user_id: int):
    return await pool.fetchrow(
        "SELECT id, username, role, is_active, token_version FROM users WHERE id = $1", user_id)
