"""Query untuk router `admin/perusahaan` (pintu admin perusahaan/cabang), dipindah dari router (review 4.3, TD-17).

Hanya pembacaan dan penulisan data. Keputusan wewenang (wilayah, 403/404 dan pesannya) tetap di router supaya
aturannya terlihat di satu tempat bersama endpoint-nya. Pool diterima dari router.
"""
from __future__ import annotations

from app.services import pengguna_admin as psvc

SQL_LINGKUP_AKUN = (
    "SELECT u.role = 'admin' AS admin_root, "
    "EXISTS (SELECT 1 FROM platform_admins pa WHERE pa.user_id = u.id AND pa.is_active) AS admin_platform, "
    "EXISTS (SELECT 1 FROM user_company_roles r WHERE r.user_id = u.id AND r.company_code <> $2) "
    "  AS peran_luar, "
    "EXISTS (SELECT 1 FROM company_admin_assignments ca WHERE ca.user_id = u.id "
    "        AND ca.company_code <> $2 AND ca.is_active) AS admin_luar "
    "FROM users u WHERE u.id = $1")


async def ringkasan_perusahaan(pool):
    return await pool.fetch(
        "SELECT c.code, c.name, "
        "  (SELECT count(*) FROM branches b "
        "   WHERE b.company_code = c.code AND b.is_active) AS cabang, "
        "  (SELECT count(*) FROM role_registry r "
        "   WHERE r.company_code = c.code AND r.is_active) AS role_lokal "
        "FROM companies c WHERE c.is_active ORDER BY c.name")


async def cabang_dalam_wilayah(pool, company_code: str, wilayah: list[str] | None):
    return await pool.fetch(
        "SELECT code, name, address, is_active FROM branches "
        "WHERE company_code = $1 AND ($2::text[] IS NULL OR code = ANY($2)) "
        "ORDER BY name", company_code, wilayah)


async def pengguna_dalam_wilayah(pool, company_code: str, wilayah: list[str] | None):
    # `branch_codes` yang dikembalikan HARUS sudah diiris ke wilayah pemanggil.
    # Tanpa irisan ini, admin cabang LCL_01 tetap melihat bahwa seseorang juga
    # bertugas di LCL_CH_01 — barisnya tersaring, isinya bocor.
    return await pool.fetch(
        "SELECT u.id, u.username, u.role, u.is_active, ucr.role AS role_bisnis, "
        "       CASE WHEN $2::text[] IS NULL THEN ucr.branch_codes "
        "            ELSE ARRAY(SELECT b FROM unnest(ucr.branch_codes) b "
        "                       WHERE b = ANY($2)) END AS branch_codes "
        "FROM user_company_roles ucr JOIN users u ON u.id = ucr.user_id "
        "WHERE ucr.company_code = $1 AND ($2::text[] IS NULL OR ucr.branch_codes && $2) "
        "ORDER BY u.username", company_code, wilayah)


async def cabang_aktif_di_perusahaan(pool, branch_code: str, company_code: str) -> bool:
    return bool(await pool.fetchval(
        "SELECT 1 FROM branches WHERE code = $1 AND company_code = $2 "
        "AND is_active = TRUE", branch_code, company_code))


async def penugasan_pengguna(pool, user_id: int, company_code: str):
    return await pool.fetchrow(
        "SELECT u.id, u.username, u.is_active, ucr.branch_codes "
        "FROM users u JOIN user_company_roles ucr ON ucr.user_id = u.id "
        "WHERE u.id = $1 AND ucr.company_code = $2", user_id, company_code)


async def lingkup_akun(pool, user_id: int, company_code: str):
    return await pool.fetchrow(SQL_LINGKUP_AKUN, user_id, company_code)


async def buat_akun(pool, *, username: str, password: str, email, company_code: str, role: str,
                    cabang: list[str]) -> int:
    from app.services.user_company_scope import (  # noqa: PLC0415
        replace_company_role_assignments,
    )
    async with pool.acquire() as conn:
        async with conn.transaction():
            # Akun di pintu perusahaan selalu bertipe `user`; role bisnisnya
            # hidup di user_company_roles, bukan di users.role.
            user_id = await psvc.sisipkan_pengguna(
                conn, username=username, password=password,
                email=email, role="user", branch_codes=[])
            await replace_company_role_assignments(conn, pool, user_id, [{
                "company_code": company_code,
                "role": role,
                "branch_codes": cabang,
            }])
    return user_id


async def ubah_akun(pool, user_id: int, company_code: str, *, email, password, role, cabang) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await psvc.perbarui_pengguna(
                conn, user_id, email=email, password=password)
            if role is not None or cabang is not None:
                await conn.execute(
                    "UPDATE user_company_roles SET "
                    "role = COALESCE($3, role), "
                    "branch_codes = COALESCE($4::text[], branch_codes) "
                    "WHERE user_id = $1 AND company_code = $2",
                    user_id, company_code, role, cabang)


async def sisa_admin_aktif_lain(pool, company_code: str, user_id: int) -> int:
    return await pool.fetchval(
        "SELECT count(*) FROM users u "
        "JOIN company_admin_assignments ca ON ca.user_id = u.id "
        "WHERE ca.company_code = $1 AND ca.is_active AND u.is_active "
        "AND u.id <> $2", company_code, user_id)


async def perusahaan_aktif_ada(pool, company_code: str) -> bool:
    return bool(await pool.fetchval(
        "SELECT 1 FROM companies WHERE code = $1 AND is_active", company_code))
