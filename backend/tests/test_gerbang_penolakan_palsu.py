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


# Chat nyata LCL_CH_02 (ClickHouse), audit 19507 dan 19640, 8 Des 2026.
PEMBELIAN_2023 = "Berapa jumlah transaksi pembelian unit tahun 2023?"
_BELI = ("SELECT COUNT(nomor) AS jumlah FROM `UntT_Pembelian` WHERE tglinvoice >= {lo} AND tglinvoice < {hi} "
         "AND batal = false AND Retur = false")


def _clickhouse(sql, pertanyaan):
    from app.services.database_source import source_scope
    with source_scope({"db_engine": "clickhouse"}):
        return validate_vanna_result_shape(sql, pertanyaan, request_spec=None)


def test_konversi_tanggal_clickhouse_diterima_sebagai_batas_tahun():
    for lo, hi in (("toDateTime64('2023-01-01 00:00:00', 3)", "toDateTime64('2024-01-01 00:00:00', 3)"),
                   ("toDate('2023-01-01')", "toDate('2024-01-01')"),
                   ("toDateTime('2023-01-01 00:00:00')", "toDateTime('2024-01-01 00:00:00')")):
        assert _clickhouse(_BELI.format(lo=lo, hi=hi), PEMBELIAN_2023) is None


def test_konversi_tanggal_clickhouse_dengan_rentang_salah_tetap_ditolak():
    for lo, hi in (("toDateTime64('2023-01-01 00:00:00', 3)", "toDateTime64('2025-01-01 00:00:00', 3)"),
                   ("toDateTime64('2023-01-01 08:00:00', 3)", "toDateTime64('2024-01-01 00:00:00', 3)")):
        assert "harus membatasi untt_pembelian.tglinvoice" in (
            _clickhouse(_BELI.format(lo=lo, hi=hi), PEMBELIAN_2023) or "")


BULANNYA = "data perbandingan 2022 vs 2023 dgn per bulannya"
_BULANAN = ("SELECT toMonth(tanggal) AS bulan, {a} AS unit_2022, {b} AS unit_2023 FROM UntT_Penjualan "
            "WHERE toYear(tanggal) IN (2022, 2023) AND batal = FALSE AND Retur = FALSE GROUP BY bulan ORDER BY bulan")


def test_akhiran_nya_pada_dimensi_dibaca_sebagai_dimensi_dasar():
    from app.services.result_shape_guard import requested_group_dimensions
    assert requested_group_dimensions(BULANNYA) == ["month"]
    assert requested_group_dimensions("omzet per cabangnya 2023") == requested_group_dimensions("omzet per cabang 2023")
    sql = ("SELECT toYear(tanggal) AS tahun, toMonth(tanggal) AS bulan, count(nomor) AS jumlah_unit FROM UntT_Penjualan "
           "WHERE toYear(tanggal) IN (2022, 2023) AND batal = FALSE AND Retur = FALSE GROUP BY tahun, bulan")
    assert _clickhouse(sql, BULANNYA) is None


def test_agregat_bersyarat_clickhouse_memisahkan_tahun():
    assert _clickhouse(_BULANAN.format(a="countIf(toYear(tanggal) = 2022)", b="countIf(toYear(tanggal) = 2023)"),
                       BULANNYA) is None
    assert _clickhouse(_BULANAN.format(a="sumIf(hjakhir, toYear(tanggal) = 2022)",
                                       b="sumIf(hjakhir, toYear(tanggal) = 2023)"), BULANNYA) is None
    for a, b in (("countIf(toYear(tanggal) = 2022)", "countIf(toYear(tanggal) = 2022)"),
                 ("count(nomor)", "count(nomor)")):
        assert "perbandingan harus mempertahankan setiap tahun" in (
            _clickhouse(_BULANAN.format(a=a, b=b), BULANNYA) or "")
