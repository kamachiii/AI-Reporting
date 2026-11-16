"""Wilayah wewenang admin perusahaan dan admin cabang.

Satu aturan, satu tempat. `company_code` dan `branch_codes` yang dikirim browser
adalah PERMINTAAN mempersempit, bukan fakta: fungsi di sini mengambil wilayah
milik si pemanggil lalu mempersempitnya, dan membuang apa pun di luarnya.

    None  -> seluruh cabang perusahaan itu (admin sistem / admin perusahaan)
    [..]  -> hanya cabang-cabang itu (admin cabang)
    []    -> tidak berwenang sama sekali di perusahaan itu
"""
from fastapi import HTTPException

from app.core.security import require_company_admin  # noqa: F401  (re-export)


def wilayah_admin(user: dict, company_code: str) -> list[str] | None:
    """Cabang yang boleh diatur `user` di `company_code`.

    Tidak menyentuh database: `user` sudah berisi hasil pembacaan DB lewat
    `_muat_akses_admin`, jadi tidak ada kemungkinan aturan di sini berbeda
    dengan aturan di login.
    """
    if user.get("is_platform_admin"):
        return None
    if company_code not in (user.get("companies") or []):
        return []
    branches = list(user.get("admin_branches") or [])
    return None if not branches else sorted(set(branches))


def pastikan_wilayah(user: dict, company_code: str) -> list[str] | None:
    """Seperti `wilayah_admin`, tapi menolak (403) bila tidak berwenang."""
    wilayah = wilayah_admin(user, company_code)
    if wilayah == []:
        raise HTTPException(
            status_code=403,
            detail="Perusahaan di luar wewenang admin ini.")
    return wilayah


def sempitkan(user: dict, company_code: str,
              diminta: list[str] | None = None) -> list[str] | None:
    """Wilayah efektif setelah permintaan browser dipersempit.

    - Pemanggil berwenang penuh dan tidak meminta apa pun -> None (semua cabang).
    - Pemanggil berwenang penuh dan meminta sebagian -> irisan permintaan.
    - Admin cabang selalu mendapat wilayahnya sendiri, apa pun yang diminta.
      Meminta cabang di luar wilayah TIDAK menambah hak, tapi juga tidak
      menggagalkan permintaan: hasilnya tetap wilayahnya.
    """
    wilayah = pastikan_wilayah(user, company_code)
    if wilayah is None:
        if not diminta:
            return None
        return sorted(set(diminta))
    if not diminta:
        return wilayah
    return sorted(set(wilayah) & set(diminta)) or wilayah


def pastikan_cabang_tertulis(user: dict, company_code: str,
                             branch_codes: list[str]) -> list[str]:
    """Validasi cabang yang hendak DITULIS (membuat/mengubah penugasan).

    Berbeda dari `sempitkan`: menulis di luar wilayah adalah kesalahan, bukan
    permintaan yang bisa diabaikan, jadi ditolak 403.
    """
    wilayah = pastikan_wilayah(user, company_code)
    diminta = sorted(set(branch_codes or []))
    if wilayah is None:
        return diminta
    if not diminta:
        raise HTTPException(
            status_code=403,
            detail="Admin cabang wajib menyebut cabang yang dikelolanya.")
    luar = [kode for kode in diminta if kode not in wilayah]
    if luar:
        raise HTTPException(
            status_code=403,
            detail=("Cabang di luar wewenang admin ini: " + ", ".join(luar)))
    return diminta


async def validasi_cabang_perusahaan(pool, company_code: str,
                                     branch_codes: list[str]) -> list[str]:
    """Pastikan setiap kode cabang benar-benar milik perusahaan itu."""
    diminta = sorted(set(branch_codes or []))
    if not diminta:
        return []
    baris = await pool.fetch(
        "SELECT code FROM branches WHERE company_code = $1 AND code = ANY($2)",
        company_code, diminta)
    ada = {r["code"] for r in baris}
    hilang = [kode for kode in diminta if kode not in ada]
    if hilang:
        raise HTTPException(
            status_code=400,
            detail=("Cabang bukan bagian perusahaan ini: " + ", ".join(hilang)))
    return diminta
