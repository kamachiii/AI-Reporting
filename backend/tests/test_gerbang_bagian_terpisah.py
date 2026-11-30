"""Gerbang bentuk hasil untuk jawaban beberapa blok: bagian per tahun sah, kelengkapan tetap ditegakkan."""
import pytest

from app.services.result_shape_guard import (
    comparison_coverage_error, requested_comparison_years, requested_group_dimensions,
    requests_separate_parts, validate_requested_result_shape,
)

pytestmark = pytest.mark.contract

TERPISAH = 'tampilkan penjualan per bulan tahun 2023 dan 2024 masing-masing, lalu bandingkan keduanya'
BIASA = 'bandingkan penjualan 2023 vs 2024 per bulan'


def sql_tahun(tahun):
    return (f"SELECT EXTRACT(MONTH FROM p.tanggal)::int AS bulan, COUNT(p.nomor) AS unit_terjual, "
            f"SUM(p.hjakhir) AS total_omzet FROM untt_penjualan p WHERE p.batal = false AND p.retur = false "
            f"AND p.tanggal >= DATE '{tahun}-01-01' AND p.tanggal < DATE '{tahun + 1}-01-01' GROUP BY 1 ORDER BY 1")


def test_penghubung_kalimat_bukan_dimensi():
    assert requested_group_dimensions(TERPISAH) == ['month']
    assert 'lalu bandingkan' not in requested_group_dimensions('tampilkan penjualan per bulan 2023, lalu bandingkan')


def test_perbandingannya_dikenali_sebagai_perbandingan():
    assert requested_comparison_years('tampilkan data penjualan 2023 dan 2024, lalu berikan perbandingannya') == ['2023', '2024']


def test_permintaan_bagian_terpisah_dikenali():
    assert requests_separate_parts(TERPISAH)
    assert requests_separate_parts('tampilkan penjualan 2023 dan 2024, lalu berikan perbandingannya')
    assert not requests_separate_parts(BIASA)
    assert not requests_separate_parts('berapa penjualan 2023')


def test_query_satu_tahun_sah_sebagai_bagian_untuk_pertanyaan_perbandingan_mana_pun():
    # Tanpa kata kunci "masing-masing"/"terpisah": model yang memutuskan memecah per tahun.
    for pertanyaan in (TERPISAH, BIASA, 'bandingkan penjualan 2023 vs 2024'):
        assert validate_requested_result_shape(sql_tahun(2023), pertanyaan) is None
        assert validate_requested_result_shape(sql_tahun(2024), pertanyaan) is None


def test_kelengkapan_tahun_ditegakkan_pada_gabungan_hasil():
    assert comparison_coverage_error(TERPISAH, [sql_tahun(2023), sql_tahun(2024)]) is None
    assert 'tahun 2024' in comparison_coverage_error(TERPISAH, [sql_tahun(2023)])
    assert 'tahun 2023' in comparison_coverage_error(TERPISAH, [sql_tahun(2024)])


def test_satu_tahun_saja_tidak_pernah_menjawab_perbandingan():
    for pertanyaan in (TERPISAH, BIASA, 'bandingkan penjualan 2023 vs 2024'):
        assert comparison_coverage_error(pertanyaan, [sql_tahun(2023)]) is not None
        assert comparison_coverage_error(pertanyaan, [sql_tahun(2023), sql_tahun(2024)]) is None
    assert comparison_coverage_error('berapa penjualan 2023', [sql_tahun(2023)]) is None


def test_satu_query_berisi_kedua_tahun_tetap_menutup_perbandingan():
    dua = ("SELECT EXTRACT(YEAR FROM p.tanggal)::int AS tahun, COUNT(p.nomor) AS unit_terjual FROM untt_penjualan p "
           "WHERE p.batal = false AND p.retur = false AND p.tanggal >= DATE '2023-01-01' AND p.tanggal < DATE '2025-01-01' "
           "GROUP BY 1 ORDER BY 1")
    assert comparison_coverage_error('bandingkan penjualan 2023 vs 2024', [dua]) is None


def test_tampilkan_data_penjualan_dengan_perbandingan_bukan_daftar_transaksi():
    from app.services.result_shape_guard import _record_detail_requested
    assert not _record_detail_requested('tampilkan data penjualan 2023 dan 2024, lalu berikan perbandingannya')
    assert _record_detail_requested('tampilkan data penjualan 2023')
    assert _record_detail_requested('daftar transaksi penjualan 2023 dan 2024, lalu bandingkan')
    assert _record_detail_requested('rincian transaksi 2023 vs 2024')


def test_bagian_satu_tahun_ketat_tidak_menerima_rentang_berlabel_ganda():
    # Regresi: rentang 2024-2026 dengan kolom berlabel q2025 yang sebenarnya memfilter 2024
    # tidak boleh lolos sebagai "bagian satu tahun".
    palsu = ("WITH b AS (SELECT EXTRACT(YEAR FROM tglinvoice) AS year,nomor FROM untt_pembelian "
             "WHERE tglinvoice>='2024-01-01' AND tglinvoice<'2026-01-01'),"
             "a AS (SELECT COUNT(*) FILTER(WHERE year=2024) AS q2024,COUNT(*) FILTER(WHERE year=2024) AS q2025 FROM b) "
             "SELECT q2024,q2025 FROM a")
    assert validate_requested_result_shape(palsu, 'bandingkan jumlah pembelian 2024 vs 2025')
    # Satu query dua tahun penuh bukan bagian satu tahun; harus lolos lewat pemisahan proyeksi.
    dua_tahun_tanpa_pisah = sql_tahun(2023).replace("< DATE '2024-01-01'", "< DATE '2025-01-01'")
    assert validate_requested_result_shape(dua_tahun_tanpa_pisah, BIASA)
