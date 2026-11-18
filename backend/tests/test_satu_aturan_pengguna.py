"""Satu aturan akun pengguna, walaupun pintu masuknya lebih dari satu.

Latar: `/admin/users` dan `/admin/perusahaan/pengguna` sama-sama membuat akun,
tetapi dulu punya implementasi sendiri. Selisihnya sudah terjadi tanpa ada yang
menyadari (sandi minimal 8 vs 6). Tes ini menjaga agar tidak kembali bercabang.
"""
import pathlib

import pytest
from fastapi import HTTPException

from app.routers.admin import perusahaan as rute_perusahaan
from app.routers.admin import users as rute_sistem
from app.services import pengguna_admin as svc


AKAR = pathlib.Path(__file__).resolve().parents[1]


def _sandi_minimal(skema) -> int:
    medan = skema.model_fields["password"]
    for batas in medan.metadata:
        if type(batas).__name__ == "MinLen":
            return batas.min_length
    raise AssertionError(f"{skema.__name__}.password tidak punya batas minimal")


def test_kedua_pintu_memakai_panjang_sandi_yang_sama():
    """Selisih 8 vs 6 inilah yang dulu terjadi; sekarang harus identik."""
    assert _sandi_minimal(rute_sistem.UserCreate) == svc.SANDI_MINIMAL
    assert _sandi_minimal(rute_perusahaan.PenggunaBuat) == svc.SANDI_MINIMAL


def test_kedua_pintu_menolak_sandi_tujuh_karakter():
    terlalu_pendek = "a" * (svc.SANDI_MINIMAL - 1)
    with pytest.raises(Exception):
        rute_sistem.UserCreate(username="uji1", password=terlalu_pendek)
    with pytest.raises(Exception):
        rute_perusahaan.PenggunaBuat(username="uji2", password=terlalu_pendek,
                                     company_code="CMP")


def test_kedua_pintu_menerima_sandi_pada_batas_minimal():
    pas = "a" * svc.SANDI_MINIMAL
    assert rute_sistem.UserCreate(username="uji3", password=pas).password == pas
    assert rute_perusahaan.PenggunaBuat(
        username="uji4", password=pas, company_code="CMP").password == pas


def test_periksa_sandi_menolak_yang_kurang_dan_mengizinkan_yang_kosong_saat_ubah():
    with pytest.raises(HTTPException) as galat:
        svc.periksa_sandi("a" * (svc.SANDI_MINIMAL - 1), wajib=False)
    assert galat.value.status_code == 400
    # Mengubah akun tanpa mengganti sandi adalah sah.
    assert svc.periksa_sandi(None, wajib=False) is None
    # Membuat akun selalu butuh sandi.
    with pytest.raises(HTTPException):
        svc.periksa_sandi(None, wajib=True)


def test_tidak_ada_router_yang_menulis_tabel_users_sendiri():
    """Penjaga struktural: pintu baru harus memakai layanan, bukan SQL sendiri.

    Tanpa ini, pintu masuk ketiga akan menambah aturan ketiga, dan tes di atas
    tetap hijau karena hanya memeriksa dua pintu yang kita kenal.
    """
    pelanggar = []
    for berkas in (AKAR / "app" / "routers").rglob("*.py"):
        isi = berkas.read_text(encoding="utf-8", errors="ignore")
        if "INSERT INTO users" in isi or "DELETE FROM users" in isi:
            pelanggar.append(str(berkas.relative_to(AKAR)))
    assert pelanggar == [], (
        "Tulis akun lewat app/services/pengguna_admin.py, bukan SQL di router: "
        + ", ".join(pelanggar))
