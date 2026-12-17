"""Aturan tunggal untuk mengelola akun pengguna.

Ada dua pintu masuk akun pengguna: admin sistem (`/admin/users`) dan admin
perusahaan/cabang (`/admin/perusahaan/pengguna`). Sebelum modul ini, keduanya
punya implementasi sendiri-sendiri dan sudah menyimpang tanpa ada yang
menyadari:

  - panjang sandi minimum 8 di satu pintu, 6 di pintu lain;
  - hapus permanen hanya ada di pintu admin sistem;
  - validasi role memakai daftar tetap + role_registry di satu sisi, dan role
    milik perusahaan di sisi lain;
  - audit lewat dekorator di satu sisi, panggilan manual di sisi lain.

Modul ini memegang aturannya. Router tetap menentukan SIAPA yang boleh
menyentuh AKUN MANA (itu urusan wilayah, dan berbeda per tingkat admin), tapi
keputusan tentang ISI akun — sandi, keunikan username, penjagaan admin terakhir
— hanya ada di sini. Menambah pintu masuk ketiga nanti tidak boleh menambah
aturan ketiga.
"""
import asyncio
import logging

import asyncpg
from fastapi import HTTPException

from app.core.security import BATAS_BYTE_SANDI, hash_password, sandi_terlalu_panjang
from app.services.galat_domain import PermintaanDitolak, TidakDitemukan
from app.services.role_guard import CHAT_ROLES

logger = logging.getLogger(__name__)

# Satu angka untuk semua pintu. Pintu perusahaan dulu memakai 6 dan itu bisa
# membuat akun yang lahir di sana lebih lemah dari akun yang lahir di panel
# admin sistem, tanpa ada yang tahu.
SANDI_MINIMAL = 8

VALID_ROLES = ("admin",) + CHAT_ROLES


def periksa_sandi(sandi: str | None, *, wajib: bool) -> str | None:
    """Validasi panjang sandi. `wajib=False` dipakai saat mengubah akun.

    Skema Pydantic sudah menolak sandi pendek, tetapi skema hanya menjaga satu
    pintu. Pemeriksaan ini menjaga semuanya, termasuk pemanggil baru yang lupa
    memasang batas di skemanya.
    """
    if not sandi:
        if wajib:
            raise HTTPException(status_code=400, detail="Sandi wajib diisi.")
        return None
    if len(sandi) < SANDI_MINIMAL:
        raise HTTPException(
            status_code=400,
            detail=f"Sandi minimal {SANDI_MINIMAL} karakter.")
    if sandi_terlalu_panjang(sandi):
        raise HTTPException(
            status_code=400,
            detail=f"Sandi maksimal {BATAS_BYTE_SANDI} byte (sekitar {BATAS_BYTE_SANDI} karakter biasa).")
    return sandi


async def pastikan_username_bebas(conn, username: str) -> None:
    """Tolak username yang sudah dipakai. `conn` boleh pool atau koneksi."""
    if await conn.fetchval("SELECT 1 FROM users WHERE username = $1", username):
        raise HTTPException(status_code=400, detail="Username sudah digunakan")


async def validasi_role(pool, role: str) -> None:
    """Role harus dikenal: bawaan, atau terdaftar aktif di role_registry."""
    if role in VALID_ROLES:
        return
    terdaftar = await pool.fetchval(
        "SELECT 1 FROM role_registry WHERE role = $1 AND is_active = TRUE", role)
    if not terdaftar:
        raise HTTPException(status_code=400,
                            detail="Role tidak terdaftar atau dinonaktifkan.")


async def validasi_cabang(pool, branch_codes: list[str]) -> list[str]:
    """Semua kode cabang harus ada, dan role admin tidak memakai cabang.

    Keputusan domain (2026-08-31): admin = pengatur sistem (orang FBS), tidak
    punya penugasan cabang dan tidak punya akses chat AI.
    """
    if not branch_codes:
        return []
    baris = await pool.fetch("SELECT code FROM branches WHERE code = ANY($1)",
                             branch_codes)
    ditemukan = {r["code"] for r in baris}
    asing = [k for k in branch_codes if k not in ditemukan]
    if asing:
        raise HTTPException(status_code=400,
                            detail=f"Cabang tidak ditemukan: {', '.join(asing)}")
    return list(dict.fromkeys(branch_codes))


async def pastikan_admin_tidak_bercabang(role: str, branch_codes: list[str]) -> None:
    if role == "admin" and branch_codes:
        raise HTTPException(
            status_code=400,
            detail="Admin tidak memerlukan penugasan cabang — admin mengelola "
                   "seluruh sistem.")


async def hitung_admin_aktif(pool) -> int:
    return int(await pool.fetchval(
        "SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active = TRUE"))


async def pastikan_boleh_menyentuh_root(pool, aktor: dict, *, target_id: int | None = None,
                                        role_baru: str | None = None) -> None:
    """Akun role 'admin' (root) hanya boleh dibuat dan diubah oleh root.

    Admin sistem hasil delegasi (`platform_admins`) berhak mengelola akun lain, tetapi tidak boleh
    mengangkat akun menjadi root atau mengubah/menonaktifkan/menghapus root; tanpa batas ini delegasi
    bisa naik menjadi root dan melewati aturan bahwa pengangkatan admin hanya oleh root.
    """
    if aktor.get("is_root_admin"):
        return
    ditolak = HTTPException(status_code=403, detail="Akun admin root hanya dapat dikelola oleh admin root.")
    if role_baru == "admin":
        raise ditolak
    if target_id is not None and await pool.fetchval(
            "SELECT role FROM users WHERE id = $1", target_id) == "admin":
        raise ditolak


async def pastikan_bukan_admin_terakhir(conn, user_id: int, aksi: str) -> None:
    """Cegah sistem kehilangan admin aktif terakhirnya.

    Wajib dipanggil di dalam transaksi yang sama dengan perubahan (conn, bukan pool). Baris admin aktif dikunci
    FOR UPDATE sehingga dua admin yang saling menurunkan/menghapus bersamaan tidak sama-sama melihat "2 admin".
    """
    admin_aktif = [r["id"] for r in await conn.fetch(
        "SELECT id FROM users WHERE role = 'admin' AND is_active = TRUE ORDER BY id FOR UPDATE")]
    if user_id not in admin_aktif:
        return
    if len(admin_aktif) <= 1:
        raise HTTPException(
            status_code=400,
            detail=f"Tidak dapat {aksi}: ini satu-satunya admin aktif.")


async def sisipkan_pengguna(conn, *, username: str, password: str,
                            email: str | None, role: str,
                            branch_codes: list[str]) -> int:
    """Buat baris `users` + cabangnya. Pemanggil sudah memvalidasi wilayah."""
    await pastikan_username_bebas(conn, username)
    user_id = await conn.fetchval(
        "INSERT INTO users (username, password_hash, email, role) "
        "VALUES ($1, $2, $3, $4) RETURNING id",
        username, await asyncio.to_thread(hash_password, password), email, role)
    await ganti_cabang_pengguna(conn, user_id, branch_codes)
    return user_id


async def ganti_cabang_pengguna(conn, user_id: int,
                                branch_codes: list[str]) -> None:
    await conn.execute("DELETE FROM user_branches WHERE user_id = $1", user_id)
    for code in dict.fromkeys(branch_codes):  # dedupe, jaga urutan
        await conn.execute(
            "INSERT INTO user_branches (user_id, branches_code) VALUES ($1, $2) "
            "ON CONFLICT DO NOTHING", user_id, code)


async def perbarui_pengguna(conn, user_id: int, *, email=None, role=None,
                            password=None) -> None:
    """Perbarui kolom akun yang dikirim. None berarti tidak diubah."""
    set_, args, n = [], [], 0
    if email is not None:
        n += 1
        set_.append(f"email = ${n}")
        args.append(email)
    if role is not None:
        n += 1
        set_.append(f"role = ${n}")
        args.append(role)
    if password:
        n += 1
        set_.append(f"password_hash = ${n}")
        args.append(await asyncio.to_thread(hash_password, password))
        # Token lama (mungkin dicuri) mati saat password diganti (migrasi 047).
        set_.append("token_version = token_version + 1")
    if not set_:
        return
    n += 1
    args.append(user_id)
    await conn.execute(
        f"UPDATE users SET {', '.join(set_)}, updated_at = CURRENT_TIMESTAMP "
        f"WHERE id = ${n}", *args)


async def set_status_pengguna(conn_or_pool, user_id: int,
                              is_active: bool) -> None:
    await conn_or_pool.execute(
        "UPDATE users SET is_active = $1, updated_at = CURRENT_TIMESTAMP, "
        "token_version = token_version + CASE WHEN $1 THEN 0 ELSE 1 END "
        "WHERE id = $2", is_active, user_id)


async def hapus_pengguna(conn, user_id: int) -> None:
    await conn.execute("DELETE FROM user_branches WHERE user_id = $1", user_id)
    await conn.execute("DELETE FROM users WHERE id = $1", user_id)


async def ambil_pengguna(pool, user_id: int):
    return await pool.fetchrow(
        "SELECT id, username, email, role, is_active FROM users WHERE id = $1",
        user_id)


# ---------------------------------------------------------------------------
# Alur pintu admin sistem (`/admin/users`), dipindah dari router (review 4.3, TD-17). Pool diterima dari router.
# ---------------------------------------------------------------------------
async def daftar_pengguna(pool) -> list[dict]:
    """Daftar semua user + cabang dan penugasan role perusahaannya."""
    rows = await pool.fetch("""
        SELECT u.id, u.username, u.email, u.role, u.is_active,
               COALESCE(ARRAY_AGG(b.code ORDER BY b.code)
                   FILTER (WHERE b.code IS NOT NULL), '{}') AS branches
        FROM users u
        LEFT JOIN user_branches ub ON ub.user_id = u.id
        LEFT JOIN branches b ON b.code = ub.branches_code
        GROUP BY u.id ORDER BY u.id
    """)
    assignment_rows = await pool.fetch("""
        SELECT ucr.user_id, ucr.company_code, ucr.role, ucr.branch_codes,
               c.name AS company_name, rp.allowed_branches_mode
        FROM user_company_roles ucr
        JOIN companies c ON c.code = ucr.company_code
        LEFT JOIN role_permissions rp ON rp.role = ucr.role
        ORDER BY ucr.company_code
    """)
    configured_rows = await pool.fetch(
        "SELECT user_id FROM user_company_role_settings WHERE configured = TRUE")
    configured_ids = {row["user_id"] for row in configured_rows}
    assignments = {}
    for assignment in assignment_rows:
        assignments.setdefault(assignment["user_id"], []).append({
            "company_code": assignment["company_code"],
            "company_name": assignment["company_name"],
            "role": assignment["role"],
            "allowed_branches_mode": assignment["allowed_branches_mode"] or "own",
            "branch_codes": list(assignment["branch_codes"] or []),
        })
    return [
        {
            "id": r["id"], "username": r["username"], "email": r["email"],
            "role": r["role"], "is_active": r["is_active"],
            "branches": r["branches"],
            "company_roles": assignments.get(r["id"], []),
            "company_roles_configured": r["id"] in configured_ids,
        } for r in rows
    ]


async def validasi_role_dan_cabang(pool, role: str, branch_codes: list[str]) -> None:
    await validasi_role(pool, role)
    await pastikan_admin_tidak_bercabang(role, branch_codes)
    await validasi_cabang(pool, branch_codes)


async def buat_pengguna(pool, *, username: str, password: str, email, role: str,
                        branch_codes: list[str], company_roles: list[dict] | None) -> int:
    await validasi_role_dan_cabang(pool, role, branch_codes)
    async with pool.acquire() as conn:
        async with conn.transaction():
            new_id = await sisipkan_pengguna(
                conn, username=username, password=password,
                email=email, role=role,
                branch_codes=branch_codes)
            if company_roles is not None:
                from app.services.user_company_scope import replace_company_role_assignments
                await replace_company_role_assignments(conn, pool, new_id, company_roles)
    return new_id


async def ubah_pengguna(pool, user_id: int, *, email=None, role=None, password=None,
                        branch_codes: list[str] | None = None,
                        company_roles: list[dict] | None = None) -> str:
    """Perbarui akun lewat pintu admin sistem; kembalikan username target."""
    try:
        target = await ambil_pengguna(pool, user_id)
        if not target:
            raise TidakDitemukan("User tidak ditemukan")

        # Validasi input yang dikirim
        new_role = role
        if new_role is not None:
            await validasi_role(pool, new_role)

        async with pool.acquire() as conn:
            async with conn.transaction():
                # current_role dibutuhkan JUGA oleh safety-net branch (baris bawah)
                # saat payload tanpa role — ambil SELALU, bukan hanya saat demote.
                current_role = await conn.fetchval("SELECT role FROM users WHERE id = $1", user_id)
                # Demote admin terakhir (ke role APAPUN non-admin)? Tolak.
                if new_role is not None and new_role != "admin":
                    if current_role == "admin":
                        await pastikan_bukan_admin_terakhir(conn, user_id, "mengubah role")

                await perbarui_pengguna(
                    conn, user_id, email=email, role=new_role,
                    password=password)

                if company_roles is not None:
                    from app.services.user_company_scope import replace_company_role_assignments
                    await replace_company_role_assignments(conn, pool, user_id, company_roles)

                if branch_codes is not None:
                    if (new_role or "user") == "admin" or (new_role is None and current_role == "admin"):
                        # Safety net promote/demote: admin tidak menyimpan cabang
                        await conn.execute("DELETE FROM user_branches WHERE user_id = $1", user_id)
                    else:
                        await validasi_role_dan_cabang(pool, new_role or "user", branch_codes)
                        await ganti_cabang_pengguna(conn, user_id, branch_codes)
        return target["username"]
    except asyncpg.UniqueViolationError as e:
        raise PermintaanDitolak("Email sudah digunakan user lain") from e


async def ubah_status_akun(pool, user_id: int, is_active: bool) -> str:
    """Aktifkan/nonaktifkan user; kembalikan username target."""
    target = await ambil_pengguna(pool, user_id)
    if not target:
        raise TidakDitemukan("User tidak ditemukan")
    async with pool.acquire() as conn:
        async with conn.transaction():
            if not is_active:
                await pastikan_bukan_admin_terakhir(conn, user_id, "menonaktifkan")
            await set_status_pengguna(conn, user_id, is_active)
    return target["username"]


async def hapus_akun(pool, user_id: int) -> str:
    """Hapus user permanen (bukan admin aktif terakhir); kembalikan username target."""
    target = await ambil_pengguna(pool, user_id)
    if not target:
        raise TidakDitemukan("User tidak ditemukan")
    async with pool.acquire() as conn:
        async with conn.transaction():
            await pastikan_bukan_admin_terakhir(conn, user_id, "menghapus")
            await hapus_pengguna(conn, user_id)
    return target["username"]
