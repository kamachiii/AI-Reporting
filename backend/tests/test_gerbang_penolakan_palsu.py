"""Penolakan palsu gerbang makna yang ditemukan korpus SQL (`scripts/korpus_gerbang.py`, audit TST_01).

Setiap kasus: SQL yang barisnya cocok dengan acuan golden set tetapi ditolak gerbang, beserta pasangan yang harus
tetap ditolak supaya perbaikan tidak melonggarkan arti gerbangnya.
"""
from app.services.result_shape_guard import requested_annual_monthly_contract, validate_vanna_result_shape

FAKTUR = "Berapa total nilai faktur servis tahun 2025?"
_F = "SELECT SUM(f.grandtotal) FROM srvt_faktur f WHERE NOT COALESCE(f.batal, false) AND "


def test_between_sampai_akhir_hari_diterima_sebagai_filter_tahun():
    for rentang in ("f.tanggal BETWEEN '2025-01-01' AND '2025-12-31 23:59:59'",
                    "f.tanggal BETWEEN CAST('2025-01-01 00:00:00' AS TIMESTAMP) AND "
                    "CAST('2025-12-31 23:59:59' AS TIMESTAMP)",
                    "f.tanggal >= '2025-01-01' AND f.tanggal <= '2025-12-31 23:59:59'"):
        assert validate_vanna_result_shape(_F + rentang, FAKTUR, request_spec=None) is None


def test_batas_atas_tanggal_polos_dan_tahun_lain_tetap_ditolak():
    for rentang in ("f.tanggal BETWEEN '2025-01-01' AND '2025-12-31'",
                    "f.tanggal >= '2025-01-01' AND f.tanggal <= '2025-12-31'",
                    "f.tanggal BETWEEN '2024-01-01' AND '2024-12-31 23:59:59'"):
        assert "harus membatasi tanggal faktur" in (
            validate_vanna_result_shape(_F + rentang, FAKTUR, request_spec=None) or "")


def test_lanjutan_bagaimana_dengan_tidak_dipaksa_laporan_bulanan():
    assert requested_annual_monthly_contract("Bagaimana dengan tahun 2024?") is None
    assert requested_annual_monthly_contract("Kalau 2025 bagaimana?") is None
    # Permintaan laporan dengan "bagaimana" tetap memakai default bulanan seperti sebelumnya.
    assert requested_annual_monthly_contract("bagaimana penjualan 2025") == ("annual_monthly", "2025")
    total = "SELECT COUNT(p.nomor) FROM untt_penjualan p WHERE p.tanggal >= '2024-01-01' AND p.tanggal < '2025-01-01'"
    assert validate_vanna_result_shape(total, "Bagaimana dengan tahun 2024?", request_spec=None) is None


JANUARI = "Bandingkan omzet penjualan unit Januari 2024 dengan Januari 2025"
_RENTANG_JANUARI = ("((p.tanggal >= '2024-01-01' AND p.tanggal < '2024-02-01') "
                    "OR (p.tanggal >= '2025-01-01' AND p.tanggal < '2025-02-01'))")


def test_perbandingan_bulan_antar_tahun_dengan_baris_tahun_diterima():
    sql = ("SELECT CAST(EXTRACT(YEAR FROM p.tanggal) AS INT) AS tahun, SUM(p.hjakhir) AS omzet "
           "FROM untt_penjualan p WHERE NOT COALESCE(p.batal, false) AND NOT COALESCE(p.retur, false) "
           f"AND {_RENTANG_JANUARI} GROUP BY 1 ORDER BY 1")
    assert validate_vanna_result_shape(sql, JANUARI, request_spec=None) is None


def test_perbandingan_yang_digabung_satu_total_tetap_ditolak():
    sql = ("SELECT SUM(p.hjakhir) AS omzet FROM untt_penjualan p WHERE NOT COALESCE(p.batal, false) "
           f"AND NOT COALESCE(p.retur, false) AND {_RENTANG_JANUARI}")
    assert "perbandingan harus mempertahankan setiap tahun" in (
        validate_vanna_result_shape(sql, JANUARI, request_spec=None) or "")
