"""Review 4.2 domain transaksi valid: gerbang batal/retur membaca flag dari katalog.

Katalog menjadi sumber untuk tabel yang dicakup dataset (filter wajib `bukan_benar`); tabel lain tetap memakai kamus
cadangan. Tanpa katalog (flag runtime mati) perilaku gerbang sama persis dengan sebelumnya.
"""
import inspect

import pytest

from app.services import katalog_definisi as kd
from app.services.agen import vanna_agen
from app.services.katalog_runtime import _flag_tidak_valid, katalog_dari_skema, kebijakan_status_transaksi
from app.services.result_shape_guard import KEBIJAKAN_STATUS_CADANGAN, transaction_status_error

pytestmark = pytest.mark.contract

SKEMA = {'tables': {
    'untt_piutang': {'columns': [{'name': c} for c in ['nomor', 'batal', 'tgllunas', 'sisa', 'tanggal']]},
    'untt_penjualan': {'columns': [{'name': c} for c in ['nomor', 'batal', 'retur', 'tanggal']]},
    'srvt_wo': {'columns': [{'name': c} for c in ['nomor', 'batal', 'tanggal']]},
}}
PIUTANG = "SELECT SUM(p.sisa) FROM untt_piutang p WHERE p.tgllunas IS NULL"
TANYA = "Berapa total piutang terbuka?"


def _definisi(sumber, filter_wajib):
    return kd.periksa_dataset({"kode": "ds_uji", "nama": "Uji", "grain": "satu baris", "sumber_sql_from": sumber,
                               "filter_wajib": filter_wajib}, katalog_dari_skema(SKEMA['tables']), "postgres")


def test_flag_tidak_valid_hanya_dari_bukan_benar_dan_memakai_tabel_fisik():
    definisi = _definisi("untt_piutang", [{"kolom": "batal", "operator": "bukan_benar"},
                                          {"kolom": "tgllunas", "operator": "is_null"}])
    assert _flag_tidak_valid(definisi) == [["untt_piutang", "batal"]]


def test_flag_tidak_valid_pada_join_mengikuti_tabel_kolom():
    definisi = _definisi("untt_penjualan j JOIN srvt_wo w ON w.nomor = j.nomor",
                         [{"kolom": "batal", "operator": "bukan_benar"},
                          {"kolom": "w_batal", "operator": "bukan_benar"}])
    assert _flag_tidak_valid(definisi) == [["untt_penjualan", "batal"], ["srvt_wo", "batal"]]


def test_kebijakan_katalog_menggantikan_tabel_tercakup_dan_menyimpan_cadangan():
    katalog = {
        "jual": {"flag_tidak_valid": [["untt_penjualan", "batal"]]},
        "jual_retur": {"flag_tidak_valid": [["untt_penjualan", "retur"], ["untt_penjualan", "batal"]]},
        "piutang": {"flag_tidak_valid": [["untt_piutang", "batal"]]},
        "master": {"flag_tidak_valid": []},
    }
    kebijakan = kebijakan_status_transaksi(katalog, KEBIJAKAN_STATUS_CADANGAN)
    assert kebijakan["untt_penjualan"] == ("batal", "retur")
    assert kebijakan["untt_piutang"] == ("batal",)
    assert kebijakan["untt_pembelian"] == KEBIJAKAN_STATUS_CADANGAN["untt_pembelian"]
    assert kebijakan["srvt_wo"] == KEBIJAKAN_STATUS_CADANGAN["srvt_wo"]


def test_kebijakan_tanpa_katalog_sama_dengan_cadangan():
    assert kebijakan_status_transaksi({}, KEBIJAKAN_STATUS_CADANGAN) == KEBIJAKAN_STATUS_CADANGAN
    assert vanna_agen._kebijakan_status_katalog({}) is None
    assert vanna_agen._kebijakan_status_katalog(None) is None


def test_gerbang_mewajibkan_flag_dari_katalog():
    kebijakan = kebijakan_status_transaksi({"piutang": {"flag_tidak_valid": [["untt_piutang", "batal"]]}},
                                           KEBIJAKAN_STATUS_CADANGAN)
    pesan = transaction_status_error(PIUTANG, TANYA, SKEMA, policy=kebijakan)
    assert pesan and "untt_piutang.batal" in pesan
    assert transaction_status_error(PIUTANG + " AND NOT COALESCE(p.batal, false)", TANYA, SKEMA,
                                    policy=kebijakan) is None
    assert transaction_status_error(PIUTANG, "Berapa total piutang terbuka termasuk batal?", SKEMA,
                                    policy=kebijakan) is None


def test_gerbang_tanpa_kebijakan_katalog_tidak_berubah():
    assert transaction_status_error(PIUTANG, TANYA, SKEMA) is None
    assert transaction_status_error(PIUTANG, TANYA, SKEMA, policy=None) is None
    jual = "SELECT COUNT(j.nomor) FROM untt_penjualan j WHERE j.batal = FALSE"
    assert "untt_penjualan.retur" in transaction_status_error(jual, "Berapa penjualan unit?", SKEMA)


def test_verifier_meneruskan_kebijakan_katalog_ke_gerbang():
    src = inspect.getsource(vanna_agen.PenghubungVerifier.verifikasi)
    assert "kebijakan_status=self.kebijakan_status" in src
    assert "policy=kebijakan_status" in inspect.getsource(vanna_agen.periksa_makna_sql)
    sumber = inspect.getsource(vanna_agen)
    assert "kebijakan_status=_kebijakan_status_katalog(katalog_runtime)" in sumber
