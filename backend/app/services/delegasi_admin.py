"""Delegasi wewenang admin (admin platform & admin perusahaan), dipindah dari router `admin/delegasi` (review 4.3).

Pengangkatan dan pencabutan berjalan di satu transaksi bersama audit wajib (`catat_admin_wajib`): bila audit gagal,
perubahan ikut batal. Baris user dikunci FOR UPDATE supaya pengangkatan dua tingkat yang bersamaan untuk akun yang
sama diserialkan (review 1.16). Penolakan berupa galat domain dengan pesan yang sama seperti sebelum dipindah.
"""
from __future__ import annotations

from app.services.admin_audit import catat_admin_wajib
from app.services.galat_domain import PermintaanDitolak, TidakDitemukan

SQL_KUNCI_TARGET = "SELECT id, username, role, is_active FROM users WHERE id = $1 FOR UPDATE"


async def daftar_platform_admin(pool):
    # Hanya baris yang benar-benar berlaku. Baris nonaktif cuma riwayat, dan
    # akun yang punya penugasan perusahaan aktif tidak boleh tampil sebagai
    # admin platform: resolver memperlakukannya sebagai admin perusahaan, jadi
    # menampilkannya di sini membuat layar berbohong soal tingkatnya.
    return await pool.fetch(
        "SELECT pa.user_id, u.username, u.role, pa.is_active, pa.created_at "
        "FROM platform_admins pa JOIN users u ON u.id = pa.user_id "
        "WHERE pa.is_active AND u.is_active "
        "AND NOT EXISTS (SELECT 1 FROM company_admin_assignments ca "
        "                WHERE ca.user_id = pa.user_id AND ca.is_active) "
        "ORDER BY u.username")


async def angkat_platform_admin(pool, user: dict, target_user_id: int) -> str:
    """Kembalikan username target."""
    async with pool.acquire() as conn, conn.transaction():
        target = await conn.fetchrow(SQL_KUNCI_TARGET, target_user_id)
        if not target:
            raise TidakDitemukan("Pengguna tidak ditemukan.")
        if not target["is_active"]:
            raise PermintaanDitolak("Pengguna sedang nonaktif.")
        # Dua tingkat admin tidak boleh dipegang satu akun: tingkat tertinggi selalu
        # menang, jadi admin perusahaan yang juga admin platform kehilangan batas
        # perusahaannya tanpa terlihat. Lepas dulu penugasan perusahaannya.
        perusahaan = await conn.fetchval(
            "SELECT count(*) FROM company_admin_assignments "
            "WHERE user_id = $1 AND is_active", target_user_id)
        if perusahaan:
            raise PermintaanDitolak(
                f"{target['username']} masih admin perusahaan aktif. "
                "Cabut dulu penugasan perusahaannya sebelum diangkat "
                "sebagai admin platform.")
        await conn.execute(
            "INSERT INTO platform_admins (user_id, is_active, granted_by) "
            "VALUES ($1, TRUE, $2) "
            "ON CONFLICT (user_id) DO UPDATE SET is_active = TRUE, "
            "granted_by = EXCLUDED.granted_by, updated_at = now()",
            target_user_id, user.get("user_id"))
        await catat_admin_wajib(conn, user, "platform-admin-bootstrap",
                                f"target_user_id={target_user_id} username={target['username']}")
    return target["username"]


async def _ambil_target(pool, user_id: int):
    target = await pool.fetchrow(
        "SELECT id, username FROM users WHERE id = $1", user_id)
    if not target:
        raise TidakDitemukan("Pengguna tidak ditemukan.")
    return target


async def cabut_platform_admin(pool, user: dict, user_id: int) -> None:
    target = await _ambil_target(pool, user_id)
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "UPDATE platform_admins SET is_active = FALSE, updated_at = now() "
            "WHERE user_id = $1", user_id)
        await catat_admin_wajib(conn, user, "platform-admin-revoked",
                                f"target_user_id={user_id} username={target['username']}")


async def daftar_company_admin(pool, company_code: str | None):
    syarat = ["ca.is_active", "u.is_active"]
    nilai: list = []
    if company_code:
        nilai.append(company_code)
        syarat.append(f"ca.company_code = ${len(nilai)}")
    return await pool.fetch(
        "SELECT ca.user_id, u.username, ca.company_code, c.name AS company_name, "
        "       ca.is_active, ca.created_at, ca.branch_codes "
        "FROM company_admin_assignments ca "
        "JOIN users u ON u.id = ca.user_id "
        "LEFT JOIN companies c ON c.code = ca.company_code "
        f"WHERE {' AND '.join(syarat)} "
        "ORDER BY c.name, u.username", *nilai)


async def angkat_company_admin(pool, user: dict, target_user_id: int, company_code: str,
                               branch_codes: list[str]) -> tuple[str, list[str]]:
    """Kembalikan (username target, wilayah cabang tervalidasi)."""
    target = await pool.fetchrow(
        "SELECT id, username, is_active FROM users WHERE id = $1", target_user_id)
    if not target:
        raise TidakDitemukan("Pengguna tidak ditemukan.")
    if not target["is_active"]:
        raise PermintaanDitolak("Pengguna sedang nonaktif.")
    perusahaan = await pool.fetchval(
        "SELECT 1 FROM companies WHERE code = $1 AND is_active = TRUE",
        company_code)
    if not perusahaan:
        raise TidakDitemukan(f"Perusahaan '{company_code}' tidak aktif.")
    # Setiap cabang yang menjadi wilayah admin harus benar-benar milik perusahaan
    # itu; tanpa pemeriksaan ini admin sistem bisa menulis kode cabang perusahaan
    # lain dan wilayahnya menjadi tidak bermakna.
    from app.services.wilayah_admin import validasi_cabang_perusahaan  # noqa: PLC0415
    wilayah = await validasi_cabang_perusahaan(pool, company_code, branch_codes)
    async with pool.acquire() as conn, conn.transaction():
        terkunci = await conn.fetchrow(SQL_KUNCI_TARGET, target_user_id)
        if not terkunci or not terkunci["is_active"]:
            raise PermintaanDitolak("Pengguna sedang nonaktif.")
        # Arah sebaliknya dari aturan satu tingkat: admin root/platform tidak boleh sekaligus admin perusahaan.
        if terkunci["role"] == "admin" or await conn.fetchval(
                "SELECT 1 FROM platform_admins WHERE user_id = $1 AND is_active", target_user_id):
            raise PermintaanDitolak(
                f"{target['username']} adalah admin sistem. Cabut dulu peran admin "
                "platformnya sebelum diangkat sebagai admin perusahaan.")
        await conn.execute(
            "INSERT INTO company_admin_assignments "
            "  (user_id, company_code, is_active, granted_by_user_id, branch_codes) "
            "VALUES ($1, $2, TRUE, $3, $4) "
            "ON CONFLICT (user_id, company_code) DO UPDATE SET is_active = TRUE, "
            "granted_by_user_id = EXCLUDED.granted_by_user_id, "
            "branch_codes = EXCLUDED.branch_codes, updated_at = now()",
            target_user_id, company_code, user.get("user_id"), wilayah)
        await catat_admin_wajib(conn, user, "company-admin-granted",
                 f"target_user_id={target_user_id} username={target['username']} "
                 f"company_code={company_code} "
                 f"wilayah={','.join(wilayah) or 'seluruh perusahaan'}")
    return target["username"], wilayah


async def cabut_company_admin(pool, user: dict, user_id: int, company_code: str) -> None:
    target = await _ambil_target(pool, user_id)
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "UPDATE company_admin_assignments SET is_active = FALSE, "
            "updated_at = now() WHERE user_id = $1 AND company_code = $2",
            user_id, company_code)
        await catat_admin_wajib(conn, user, "company-admin-revoked",
                 f"target_user_id={user_id} username={target['username']} "
                 f"company_code={company_code}")
