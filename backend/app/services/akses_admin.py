"""Satu-satunya tempat tingkat admin dan wilayahnya dihitung dari database.

Dipakai oleh `/auth/login`, `/auth/me`, dan guard `require_platform_admin` /
`require_company_admin`. Dua salinan aturan ini pernah hidup terpisah dan
menyimpang; yang menyimpang adalah salinan di dalam login, jadi yang bocor
adalah jalur login.
"""

_SQL_PENUGASAN = (
    # JOIN companies: penugasan ke perusahaan yang sudah nonaktif tidak boleh
    # memberi wewenang admin. Tanpa syarat ini, menonaktifkan perusahaan
    # meninggalkan admin yang masih bisa membuka panelnya.
    "SELECT ca.company_code, ca.branch_codes "
    "FROM company_admin_assignments ca "
    "JOIN companies c ON c.code = ca.company_code "
    "WHERE ca.user_id = $1 AND ca.is_active AND c.is_active = TRUE "
    "ORDER BY ca.company_code")

_SQL_PLATFORM = (
    "SELECT 1 FROM platform_admins WHERE user_id = $1 AND is_active")


async def muat_akses_admin(pool, user_row) -> dict:
    """Tingkat admin + wilayah, dari DB.

    Tingkatan yang mengikat (keputusan pemilik 2026-11-16):
    - admin sistem: `users.role = 'admin'` atau baris aktif `platform_admins`
    - admin perusahaan / admin cabang: baris aktif `company_admin_assignments`.
      Keduanya peran yang SAMA; yang berbeda hanya wilayahnya. `branch_codes`
      kosong berarti seluruh cabang perusahaannya, terisi berarti hanya
      cabang-cabang itu.

    Akun yang ditugaskan sebagai admin perusahaan diperlakukan sebagai admin
    PERUSAHAAN saja, bukan admin sistem. Tanpa aturan ini satu akun bisa
    memegang dua tingkat sekaligus, dan tingkat tertinggi selalu menang —
    persis yang membuat admin perusahaan melihat seluruh menu admin sistem.
    Akun `role = 'admin'` tetap admin sistem meski juga ditugaskan di
    perusahaan, karena dialah yang mengangkat admin perusahaan.
    """
    baris = await pool.fetch(_SQL_PENUGASAN, user_row["id"])
    platform = await pool.fetchval(_SQL_PLATFORM, user_row["id"])
    is_root = user_row["role"] == "admin"
    companies = [r["company_code"] for r in baris]
    is_company = bool(companies)
    is_platform = is_root or (bool(platform) and not is_company)

    # Wilayah: gabungan cabang dari semua penugasan. Daftar kosong berarti
    # "seluruh cabang perusahaan-perusahaan itu", bukan "tidak ada cabang".
    branches: list[str] = []
    for r in baris:
        branches.extend(list(r["branch_codes"] or []))
    return {
        "is_root_admin": is_root,
        "is_platform_admin": is_platform,
        "is_company_admin": is_company,
        # Admin sistem mengawasi semua perusahaan; admin perusahaan hanya miliknya.
        "companies": companies if is_company else [],
        # Wilayah admin perusahaan/cabang. Kosong = semua cabang `companies`.
        "admin_branches": sorted(set(branches)),
    }
