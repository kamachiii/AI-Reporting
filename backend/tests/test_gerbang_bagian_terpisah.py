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


def test_query_satu_tahun_lolos_hanya_bila_bagian_terpisah_diminta():
    assert validate_requested_result_shape(sql_tahun(2023), TERPISAH) is None
    assert validate_requested_result_shape(sql_tahun(2024), TERPISAH) is None
    # Tanpa permintaan bagian terpisah, satu tahun saja tetap ditolak: perbandingan wajib memuat keduanya.
    assert 'perbandingan harus mempertahankan setiap tahun' in validate_requested_result_shape(sql_tahun(2023), BIASA)


def test_kelengkapan_tahun_ditegakkan_pada_gabungan_hasil():
    assert comparison_coverage_error(TERPISAH, [sql_tahun(2023), sql_tahun(2024)]) is None
    assert 'tahun 2024' in comparison_coverage_error(TERPISAH, [sql_tahun(2023)])
    assert 'tahun 2023' in comparison_coverage_error(TERPISAH, [sql_tahun(2024)])


def test_kelengkapan_tidak_diperiksa_untuk_perbandingan_biasa():
    assert comparison_coverage_error(BIASA, [sql_tahun(2023)]) is None
    assert comparison_coverage_error('berapa penjualan 2023', [sql_tahun(2023)]) is None


def test_tampilkan_data_penjualan_dengan_perbandingan_bukan_daftar_transaksi():
    from app.services.result_shape_guard import _record_detail_requested
    assert not _record_detail_requested('tampilkan data penjualan 2023 dan 2024, lalu berikan perbandingannya')
    assert _record_detail_requested('tampilkan data penjualan 2023')
    assert _record_detail_requested('daftar transaksi penjualan 2023 dan 2024, lalu bandingkan')
    assert _record_detail_requested('rincian transaksi 2023 vs 2024')
