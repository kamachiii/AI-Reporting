"""Pemecah laporan tidak menimpa kata-kata pengguna (rancangan tahap 1, 12 Des 2026).

Dua aturan, tanpa model:
- tebakan periode yang kosong bukan fakta: "seluruh periode" hanya dinyatakan bila pengguna menyebutnya;
- pertanyaan dipecah hanya bila kontrak permintaan juga mengenali dua domain atau lebih.
"""
import pytest

from app.services.vanna_fanout_domain import _fanout_multi_domain_vanna


@pytest.mark.parametrize("tanya", [
    "Berapa unit entry WO servis dan mekanik aktif bulan ini?",
    "Siapa 5 salesman dengan omzet tertinggi tahun 2025?",
])
def test_tidak_dipecah_bila_kontrak_permintaan_tidak_mengenali_dua_domain(tanya):
    assert _fanout_multi_domain_vanna(tanya) is None


def test_dua_domain_yang_dikenali_kontrak_tetap_dipecah():
    tab = _fanout_multi_domain_vanna("penjualan dan pembelian 2023 per bulan")
    assert [t["id"] for t in tab] == ["sub_mobil", "sub_pembelian"]


@pytest.mark.parametrize("tanya", [
    "penjualan unit dan WO servis bulan ini",
    "penjualan unit dan WO servis bulan lalu",
    "penjualan unit dan WO servis 3 bulan terakhir",
    "penjualan unit dan WO servis",
])
def test_periode_yang_tidak_dikenali_tidak_dinyatakan_seluruh_periode(tanya):
    tabs = _fanout_multi_domain_vanna(tanya)
    assert [t["id"] for t in tabs] == ["sub_mobil", "sub_servis"]
    for tab in tabs:
        assert "seluruh periode" not in tab["_shape_question"].lower()
        assert "seluruh periode" not in tab["title"].lower()
        assert f'"{tanya}"' in tab["prompt"]  # pertanyaan asli sampai utuh ke model


@pytest.mark.parametrize("tanya", [
    "penjualan unit dan WO servis seluruh periode",
    "penjualan unit dan WO servis sepanjang waktu",
])
def test_seluruh_periode_yang_disebut_pengguna_tetap_dinyatakan(tanya):
    tabs = _fanout_multi_domain_vanna(tanya)
    assert len(tabs) == 2
    assert all("seluruh periode" in tab["_shape_question"].lower() for tab in tabs)
