"""Kamus nama tunggal (Fase 1.2): nama kanonik aplikasi -> nama fisik sumber, bentrok ditolak."""
import pytest

from app.services.kamus_nama import kamus_nama

pytestmark = pytest.mark.contract

SKEMA = {"tables": {
    "UntT_Penjualan": {"columns": [{"name": c} for c in ("Nomor", "tanggal", "batal", "Retur", "retur_lama")]},
    "srvt_wo": {"columns": [{"name": "nomor"}, {"name": "Batal"}, {"name": "batal"}]},
    "Glbm_Customer": {"columns": [{"name": "nomor"}]},
    "glbm_customer": {"columns": [{"name": "nomor"}]},
}}


def test_nama_kanonik_dipetakan_ke_nama_fisik():
    k = kamus_nama(SKEMA)
    assert k.tabel("untt_penjualan") == "UntT_Penjualan"
    assert k.kolom("untt_penjualan", "retur") == "Retur"
    assert k.kolom("UntT_Penjualan", "nomor") == "Nomor"
    assert k.punya("untt_penjualan", "nomor", "tanggal", "batal", "retur")


def test_nama_persis_menang_atas_kandidat_beda_huruf():
    k = kamus_nama(SKEMA)
    assert k.tabel("glbm_customer") == "glbm_customer" and k.tabel("Glbm_Customer") == "Glbm_Customer"
    assert k.kolom("srvt_wo", "batal") == "batal" and k.kolom("srvt_wo", "Batal") == "Batal"


def test_nama_bentrok_tanpa_pasangan_persis_ditolak():
    k = kamus_nama(SKEMA)
    assert k.tabel("GLBM_CUSTOMER") is None
    assert k.kolom("srvt_wo", "BATAL") is None
    assert not k.punya("srvt_wo", "BATAL")


def test_nama_tidak_ada():
    k = kamus_nama(SKEMA)
    assert k.tabel("untt_pembelian") is None and k.kolom("untt_penjualan", "hjakhir") is None
    assert k.kolom_tabel("untt_pembelian") == set() and k.info("untt_pembelian") is None
    assert not k.punya("untt_pembelian")


def test_menerima_peta_tabel_langsung_dan_skema_kosong():
    assert kamus_nama(SKEMA["tables"]).tabel("untt_penjualan") == "UntT_Penjualan"
    assert kamus_nama(None).tabel("x") is None and kamus_nama({}).tabel("x") is None


def test_fisikkan_teks_mengganti_rujukan_kanonik():
    k = kamus_nama(SKEMA)
    teks = "Hitung COUNT(untt_penjualan.nomor) dari untt_penjualan, kecuali untt_penjualan.retur dan batal."
    assert k.fisikkan(teks) == ("Hitung COUNT(UntT_Penjualan.Nomor) dari UntT_Penjualan, kecuali "
                                "UntT_Penjualan.Retur dan batal.")


def test_fisikkan_membiarkan_kolom_tak_terpetakan():
    # Kolom yang tidak ada dibiarkan supaya pemeriksa teks prompt tetap menolaknya.
    assert kamus_nama(SKEMA).fisikkan("untt_penjualan.hjakhir") == "UntT_Penjualan.hjakhir"
