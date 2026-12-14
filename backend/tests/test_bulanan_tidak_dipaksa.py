"""Rincian per bulan hanya dipaksa bila pengguna memintanya (keputusan pengguna 14 Des 2026, rancangan bagian 30).

Sebelumnya kata seperti "laporan", "bandingkan", "performa", atau "bagaimana" tanpa "berapa/total" dibaca sebagai
permintaan laporan bulanan, dan gerbang makna menolak SQL yang tidak dirinci per bulan. Uji hidup 12 dan 14 Des 2026:
"Bandingkan performa kontribusi omzet antara penjualan unit, servis, dan suku cadang" ditolak lima kali dengan
"SQL harus mengembalikan dimensi bulan yang diminta" padahal pengguna tidak meminta bulan.
"""
import inspect

import pytest

from app.services import result_shape_guard as guard
from app.services.result_shape_guard import requested_annual_monthly_contract, validate_vanna_result_shape

TOTAL_2024 = ("SELECT COUNT(*) AS unit_terjual, SUM(hjakhir) AS total_omzet FROM untt_penjualan "
              "WHERE batal = false AND retur = false AND tanggal >= '2024-01-01' AND tanggal < '2025-01-01'")
PER_TAHUN = ("SELECT EXTRACT(YEAR FROM tanggal) AS tahun, SUM(hjakhir) AS total_omzet FROM untt_penjualan "
             "WHERE batal = false AND retur = false GROUP BY 1 ORDER BY 1")
BULANAN_2024 = ("SELECT EXTRACT(MONTH FROM tanggal) AS bulan, COUNT(*) AS unit_terjual, SUM(hjakhir) AS total_omzet "
                "FROM untt_penjualan WHERE batal = false AND retur = false AND tanggal >= '2024-01-01' "
                "AND tanggal < '2025-01-01' GROUP BY 1 ORDER BY 1")

TANPA_PERMINTAAN_BULAN = [
    "Laporan penjualan tahun 2024",
    "laporan penjualan",
    "bagaimana penjualan 2025",
    "hasil analitik penjualan 2024",
    "rincian penjualan 2025",
    "mau tahu penjualan 2025",
    "Tampilkan penjualan tahun 2025",
    "Bandingkan performa kontribusi omzet antara penjualan unit, servis, dan suku cadang",
    "Jumlah WO valid tahun 2024 yang tidak memiliki pekerjaan paket 20.000 KM",
]


@pytest.mark.parametrize("tanya", TANPA_PERMINTAAN_BULAN)
def test_tanpa_kata_bulan_tidak_ada_kontrak_bulanan(tanya):
    assert requested_annual_monthly_contract(tanya) is None


@pytest.mark.parametrize("tanya", ["Laporan penjualan tahun 2024", "bagaimana penjualan 2024"])
@pytest.mark.parametrize("sql", [TOTAL_2024, BULANAN_2024])
def test_gerbang_tidak_menolak_bentuk_waktu_yang_dipilih_model(tanya, sql):
    assert validate_vanna_result_shape(sql, tanya) is None


def test_gerbang_tidak_menolak_rincian_per_tahun_untuk_perbandingan_tanpa_bulan():
    alasan = validate_vanna_result_shape(
        PER_TAHUN, "Bandingkan performa kontribusi omzet antara penjualan unit, servis, dan suku cadang")
    assert alasan is None or "bulan" not in alasan.lower()


@pytest.mark.parametrize("tanya", [
    "Penjualan per bulan tahun 2024", "Tren penjualan bulanan 2024", "laporan penjualan tiap bulan tahun 2024"])
def test_bulan_yang_diminta_pengguna_tetap_wajib(tanya):
    assert requested_annual_monthly_contract(tanya) == ("monthly", "2024")
    alasan = validate_vanna_result_shape(TOTAL_2024, tanya)
    assert alasan and ("bulan" in alasan.lower() or "'month'" in alasan)
    assert validate_vanna_result_shape(BULANAN_2024, tanya) is None


def test_tidak_ada_lagi_saklar_bulanan_implisit():
    # Saklar hanya ada untuk mematikan tebakan pada pertanyaan lanjutan; tanpa tebakan, saklarnya hilang.
    for fungsi in (requested_annual_monthly_contract, validate_vanna_result_shape,
                   guard.append_result_shape_instruction):
        assert "allow_implicit_report_monthly" not in inspect.signature(fungsi).parameters
    from app.services import vanna_prompt
    assert not hasattr(vanna_prompt, "_izinkan_bulanan_implisit")
    for pola in ("_REPORT_CUE", "_DISPLAY_REPORT_CUE", "_BREAKDOWN_CUE", "_FOLLOWUP_HOW"):
        assert not hasattr(guard, pola), pola
