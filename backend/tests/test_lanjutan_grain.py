"""Pertanyaan lanjutan mewarisi grain dari konteks, bukan dari tebakan atas teks pendek.

Eval lanjutan run #89: "Bagaimana dengan tahun 2024?" setelah "Berapa jumlah unit
terjual tahun 2025?" ditolak verifier dua kali ("SQL harus mengembalikan dimensi bulan
yang diminta") dan berakhir dengan rincian bulanan, padahal pengguna meminta satu total.
"""
import pytest

from app.services.result_shape_guard import (
    requested_annual_monthly_contract, validate_vanna_result_shape)
from app.services.vanna_context import request_context
from app.services.vanna_prompt import _izinkan_bulanan_implisit
from app.services.vanna_request_state import inherit_request

TOTAL_2024 = ("SELECT COUNT(DISTINCT nomor) AS unit_terjual FROM untt_penjualan "
              "WHERE batal = FALSE AND retur = FALSE "
              "AND tanggal >= '2024-01-01' AND tanggal < '2025-01-01'")
BULANAN_2024 = ("SELECT EXTRACT(MONTH FROM tanggal)::int AS bulan, COUNT(DISTINCT nomor) AS unit_terjual "
                "FROM untt_penjualan WHERE batal = FALSE AND retur = FALSE "
                "AND tanggal >= '2024-01-01' AND tanggal < '2025-01-01' GROUP BY 1 ORDER BY 1")
LANJUTAN = "Bagaimana dengan tahun 2024?"


def _spec(pertanyaan, sebelumnya=None):
    spec = request_context(pertanyaan, pertanyaan)
    return inherit_request(spec, sebelumnya, pertanyaan) if sebelumnya is not None else spec


# --- sinyal "lanjutan" ----------------------------------------------------------

def test_giliran_pertama_boleh_memakai_default_bulanan():
    assert _izinkan_bulanan_implisit(_spec("Tampilkan penjualan tahun 2025")) is True


def test_lanjutan_yang_mewarisi_konteks_tidak_memakai_default_bulanan():
    awal = _spec("Berapa jumlah unit terjual tahun 2025?")
    assert _izinkan_bulanan_implisit(_spec(LANJUTAN, awal)) is False


def test_topik_baru_menghentikan_pewarisan_sehingga_default_berlaku_lagi():
    awal = _spec("Tampilkan total pembelian unit per bulan tahun 2025")
    baru = _spec("Sekarang berapa jumlah work order servis tahun 2025?", awal)
    assert _izinkan_bulanan_implisit(baru) is True


@pytest.mark.parametrize("spec", [None, {}, {"reference": None}, {"reference": {}}])
def test_spesifikasi_kosong_tidak_menimbulkan_galat(spec):
    assert _izinkan_bulanan_implisit(spec) is True


# --- efek pada verifier -----------------------------------------------------------

def test_teks_lanjutan_tidak_dianggap_laporan_bulanan_walau_default_dibiarkan():
    # Dulu "bagaimana" dianggap penanda laporan sehingga teks lanjutan ini tetap dipaksa bulanan bila flag
    # default menyala (korpus gerbang: 11 SQL total yang benar ditolak). "Bagaimana dengan ..." kini dibaca
    # sebagai pengubah permintaan sebelumnya.
    assert requested_annual_monthly_contract(LANJUTAN) is None
    assert validate_vanna_result_shape(TOTAL_2024, LANJUTAN) is None


def test_total_diterima_pada_lanjutan_bila_default_bulanan_dimatikan():
    assert requested_annual_monthly_contract(LANJUTAN, allow_implicit_report_monthly=False) is None
    assert validate_vanna_result_shape(
        TOTAL_2024, LANJUTAN, allow_implicit_report_monthly=False) is None


@pytest.mark.parametrize("pertanyaan", [
    "Rinci per bulan", "Tampilkan per bulan tahun 2024", "Bagaimana dengan 2024 per bulan?",
    "Jumlah unit terjual setiap bulan tahun 2024"])
def test_permintaan_bulanan_eksplisit_tetap_wajib_bulanan(pertanyaan):
    kontrak = requested_annual_monthly_contract(pertanyaan, allow_implicit_report_monthly=False)
    assert kontrak and kontrak[0] == "monthly"
    assert validate_vanna_result_shape(
        TOTAL_2024, "Jumlah unit terjual per bulan tahun 2024", allow_implicit_report_monthly=False)


def test_rincian_bulanan_tetap_diterima_pada_lanjutan():
    assert validate_vanna_result_shape(
        BULANAN_2024, LANJUTAN, allow_implicit_report_monthly=False) is None


def test_lanjutan_atas_laporan_bulanan_mewarisi_dimensi_bulan():
    awal = _spec("Tampilkan jumlah unit terjual per bulan tahun 2025")
    lanjutan = _spec(LANJUTAN, awal)
    assert "month" in (lanjutan.get("dimensions") or [])
