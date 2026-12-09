"""Kontrak mutu pesan tolakan: menyebut apa yang salah dan apa perbaikannya (eval #1025, 9 Des 2026)."""
import pytest

from app.services import katalog_runtime as kr
from app.services.mutu_pesan_gerbang import bisa_ditindaklanjuti, subjek_konkret
from app.services.vanna_request_state import interpretation_source_error
from tests.test_katalog_runtime import _ds, _m, _muat
from tests.test_metadata_rujukan_dataset import SCHEMA, _interp

pytestmark = pytest.mark.contract


@pytest.mark.parametrize("alasan,sql,pertanyaan", [
    ("Sumber tidak tersedia.", "SELECT 1", "omzet 2025"),
    ("SQL ditolak.", "SELECT SUM(hjakhir) FROM untt_penjualan", "omzet"),
    ("Tabel untt_penjualan tidak diizinkan.", "SELECT SUM(hjakhir) FROM untt_penjualan", "omzet"),
])
def test_pesan_tanpa_subjek_atau_tanpa_perbaikan_tidak_bisa_ditindaklanjuti(alasan, sql, pertanyaan):
    assert not bisa_ditindaklanjuti(alasan, sql, pertanyaan)


@pytest.mark.parametrize("alasan,sql,pertanyaan", [
    ("Gunakan kolom `p.hjakhir`.", "SELECT 1", "omzet"),
    ("Tabel untt_penjualan wajib memakai syarat batal.", "SELECT SUM(hjakhir) FROM untt_penjualan", "omzet"),
    ("Ranking 5 belum diterapkan. Gunakan batas ranking.", "SELECT 1", "5 salesman teratas"),
])
def test_pesan_dengan_subjek_dan_perbaikan_bisa_ditindaklanjuti(alasan, sql, pertanyaan):
    assert bisa_ditindaklanjuti(alasan, sql, pertanyaan)


def test_subjek_angka_harus_berasal_dari_pertanyaan():
    assert not subjek_konkret("Batasi ke 10 baris.", "SELECT 1", "omzet per bulan")


def test_tolakan_tabel_sumber_katalog_bisa_ditindaklanjuti():
    katalog = _muat([_ds()], [_m()])
    sql = "SELECT SUM(p.hjakhir) FROM untt_penjualan p"
    alasan = kr.periksa_tabel_sumber(sql, katalog, "postgres")
    assert alasan and bisa_ditindaklanjuti(alasan, sql, "omzet 2025")


@pytest.mark.parametrize("interp", [
    _interp(fact_source="srvt_faktur", date_source="ds.tanggal"),
    _interp(metric_sources={"m": {"source": "faktur_servis_valid.nilai_faktur_servis"}}),
])
def test_tolakan_sumber_interpretasi_bisa_ditindaklanjuti(interp):
    alasan = interpretation_source_error(interp, SCHEMA)
    assert alasan and bisa_ditindaklanjuti(alasan, "SELECT 1", "omzet servis")
