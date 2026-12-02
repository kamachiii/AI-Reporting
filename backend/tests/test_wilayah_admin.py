"""Wilayah admin: admin cabang tidak boleh menyentuh cabang lain.

Aturan pemilik yang mengikat di sini: mengubah sesuatu untuk cabang A tidak
boleh menyentuh cabang B, walaupun role-nya role yang sama dipakai lintas
cabang. Modul yang diuji memutuskan itu SEBELUM query apa pun dijalankan.
"""
import pytest
from fastapi import HTTPException

from app.routers.auth import _muat_akses_admin
from app.services.wilayah_admin import (
    pastikan_cabang_tertulis, pastikan_wilayah, sempitkan, wilayah_admin,
)


def _user(companies=None, branches=None, platform=False):
    return {"is_platform_admin": platform,
            "is_company_admin": bool(companies),
            "companies": companies or [],
            "admin_branches": branches or []}


admin_sistem = _user(platform=True)
admin_perusahaan = _user(companies=["LCL"])
admin_cabang = _user(companies=["LCL"], branches=["LCL_01"])


# --- wilayah_admin -----------------------------------------------------------

def test_admin_sistem_tidak_dibatasi():
    assert wilayah_admin(admin_sistem, "LCL") is None
    assert wilayah_admin(admin_sistem, "PERUSAHAAN_APA_SAJA") is None


def test_admin_perusahaan_mendapat_seluruh_cabang_perusahaannya():
    assert wilayah_admin(admin_perusahaan, "LCL") is None


def test_admin_cabang_hanya_cabangnya():
    assert wilayah_admin(admin_cabang, "LCL") == ["LCL_01"]


def test_perusahaan_lain_tidak_berwenang():
    assert wilayah_admin(admin_perusahaan, "CMP_01") == []
    assert wilayah_admin(admin_cabang, "CMP_01") == []


# --- sempitkan: permintaan browser tidak menambah hak -----------------------

def test_admin_cabang_tidak_bisa_melebarkan_wilayah_lewat_permintaan():
    """Inti aturan: minta cabang lain hasilnya tetap wilayahnya sendiri."""
    assert sempitkan(admin_cabang, "LCL", ["LCL_02"]) == ["LCL_01"]
    assert sempitkan(admin_cabang, "LCL", ["LCL_01", "LCL_02"]) == ["LCL_01"]


def test_admin_perusahaan_boleh_mempersempit_tapi_tidak_melebarkan():
    assert sempitkan(admin_perusahaan, "LCL", ["LCL_02"]) == ["LCL_02"]
    # Tanpa permintaan = seluruh cabang, bukan daftar kosong
    assert sempitkan(admin_perusahaan, "LCL") is None


def test_permintaan_di_luar_perusahaan_tetap_ditolak():
    with pytest.raises(HTTPException) as galat:
        sempitkan(admin_perusahaan, "CMP_01", ["TST_01"])
    assert galat.value.status_code == 403


def test_admin_sistem_meneruskan_permintaan_apa_adanya():
    assert sempitkan(admin_sistem, "LCL", ["LCL_01"]) == ["LCL_01"]
    assert sempitkan(admin_sistem, "LCL") is None


# --- pastikan_cabang_tertulis: menulis di luar wilayah = 403 ----------------

def test_admin_cabang_tidak_boleh_menulis_di_cabang_lain():
    with pytest.raises(HTTPException) as galat:
        pastikan_cabang_tertulis(admin_cabang, "LCL", ["LCL_02"])
    assert galat.value.status_code == 403
    assert "LCL_02" in galat.value.detail


def test_admin_cabang_boleh_menulis_di_cabangnya():
    assert pastikan_cabang_tertulis(admin_cabang, "LCL", ["LCL_01"]) == ["LCL_01"]


def test_admin_cabang_wajib_menyebut_cabang_saat_menulis():
    """Tanpa cabang, penulisan akan berlaku seluruh perusahaan — harus ditolak."""
    with pytest.raises(HTTPException) as galat:
        pastikan_cabang_tertulis(admin_cabang, "LCL", [])
    assert galat.value.status_code == 403


def test_admin_perusahaan_boleh_menulis_semua_cabang_perusahaannya():
    assert pastikan_cabang_tertulis(admin_perusahaan, "LCL",
                                    ["LCL_01", "LCL_02"]) == ["LCL_01", "LCL_02"]


# --- tingkat dibaca dari DB -------------------------------------------------

class PoolWilayah:
    def __init__(self, baris=None, platform=None):
        self.baris = baris or []
        self.platform = platform

    async def fetch(self, query, *args):
        return self.baris

    async def fetchval(self, query, *args):
        return self.platform


def test_tanpa_cabang_berarti_seluruh_perusahaan_bukan_tanpa_akses():
    """Daftar kosong TIDAK boleh dibaca sebagai 'tidak ada cabang'."""
    import asyncio  # noqa: PLC0415
    hasil = asyncio.run(_muat_akses_admin(PoolWilayah(
        [{"company_code": "LCL", "branch_codes": []}]), {"id": 31, "role": "user"}))
    assert hasil["is_company_admin"] is True
    assert hasil["admin_branches"] == []


def test_admin_cabang_terbaca_dari_baris_penugasan():
    import asyncio  # noqa: PLC0415
    hasil = asyncio.run(_muat_akses_admin(PoolWilayah(
        [{"company_code": "LCL", "branch_codes": ["LCL_01"]}]),
        {"id": 40, "role": "user"}))
    assert hasil["admin_branches"] == ["LCL_01"]
    assert hasil["is_company_admin"] is True
    assert hasil["is_platform_admin"] is False


def test_beberapa_penugasan_menggabungkan_wilayah():
    import asyncio  # noqa: PLC0415
    hasil = asyncio.run(_muat_akses_admin(PoolWilayah(
        [{"company_code": "LCL", "branch_codes": ["LCL_01"]},
         {"company_code": "CMP_01", "branch_codes": ["TST_01", "TST_02"]}]),
        {"id": 41, "role": "user"}))
    assert hasil["companies"] == ["LCL", "CMP_01"]
    assert hasil["admin_branches"] == ["LCL_01", "TST_01", "TST_02"]


# --- target yang boleh diubah -------------------------------------------------

class PoolTarget:
    """Pool tiruan satu baris `user_company_roles`."""

    def __init__(self, branch_codes):
        self.branch_codes = branch_codes

    async def fetchrow(self, query, *args):
        return {"id": 55, "username": "user_lcl", "is_active": True,
                "branch_codes": self.branch_codes}


def _target(pool, wilayah):
    import asyncio  # noqa: PLC0415
    from app.routers.admin.perusahaan import _pengguna_dalam_wilayah  # noqa: PLC0415
    return asyncio.run(_pengguna_dalam_wilayah(pool, "LCL", 55, wilayah))


def test_admin_cabang_boleh_mengubah_akun_di_cabangnya():
    assert _target(PoolTarget(["LCL_01"]), ["LCL_01"])["username"] == "user_lcl"


def test_akun_lintas_cabang_tidak_boleh_diubah_admin_cabang():
    """Role di `user_company_roles` berlaku perusahaan, jadi mengubahnya dari
    panel cabang berarti mengubah cabang lain juga. Himpunan bagian, bukan
    sekadar beririsan."""
    with pytest.raises(HTTPException) as galat:
        _target(PoolTarget(["LCL_01", "LCL_CH_01"]), ["LCL_01"])
    assert galat.value.status_code == 403


def test_akun_tanpa_cabang_tidak_boleh_diubah_admin_cabang():
    """Cabang kosong berarti seluruh perusahaan — lebih luas dari wilayah admin."""
    with pytest.raises(HTTPException) as galat:
        _target(PoolTarget([]), ["LCL_01"])
    assert galat.value.status_code == 403


def test_admin_perusahaan_boleh_mengubah_akun_lintas_cabang():
    assert _target(PoolTarget(["LCL_01", "LCL_CH_02"]), None)["username"] == "user_lcl"


# --- akun lintas perusahaan (review 1.1) ---------------------------------------
# Password, email, dan status aktif berlaku untuk seluruh akun. Admin perusahaan A yang bisa mengubahnya pada akun
# yang juga bertugas di perusahaan B (atau admin platform/root) bisa mengambil alih akun itu.

class PoolLingkup:
    def __init__(self, **bendera):
        self.baris = {"admin_root": False, "admin_platform": False, "peran_luar": False, "admin_luar": False,
                      **bendera}
        self.args = None

    async def fetchrow(self, query, *args):
        self.args = args
        return self.baris


def _lingkup(pool):
    import asyncio  # noqa: PLC0415
    from app.routers.admin.perusahaan import _pastikan_akun_hanya_di_perusahaan  # noqa: PLC0415
    return asyncio.run(_pastikan_akun_hanya_di_perusahaan(pool, "LCL", 55))


def test_akun_hanya_di_perusahaan_boleh_diubah():
    pool = PoolLingkup()
    assert _lingkup(pool) is None
    assert pool.args == (55, "LCL")


@pytest.mark.parametrize("bendera", ["admin_root", "admin_platform", "peran_luar", "admin_luar"])
def test_akun_lintas_perusahaan_atau_admin_platform_ditolak(bendera):
    with pytest.raises(HTTPException) as galat:
        _lingkup(PoolLingkup(**{bendera: True}))
    assert galat.value.status_code == 403


def test_endpoint_password_dan_status_memanggil_pemeriksaan_lingkup():
    import inspect  # noqa: PLC0415
    from app.routers.admin import perusahaan  # noqa: PLC0415
    assert "_pastikan_akun_hanya_di_perusahaan" in inspect.getsource(perusahaan.ubah_pengguna)
    assert "_pastikan_akun_hanya_di_perusahaan" in inspect.getsource(perusahaan.status_pengguna)
