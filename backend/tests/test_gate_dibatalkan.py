"""Gate transaksi valid menerima permintaan eksplisit atas baris berflag.

Run #77 (PROGRES 3fa): "Berapa jumlah penjualan unit yang dibatalkan" dijawab Claude
dengan `batal = true` yang benar, tetapi ditolak tiga kali karena frasa itu tidak
dikenali sebagai permintaan eksplisit. Perbaikan tidak melonggarkan default-deny:
flag baru dianggap diminta bila pertanyaan menyebutnya secara positif (tanpa
negasi) DAN SQL benar-benar memfilter flag = TRUE pada sumber itu.
"""
import pytest

from app.services.result_shape_guard import _flag_diminta_positif, transaction_status_error

SKEMA = {'tables': {
    'untt_penjualan': {'columns': [{'name': c} for c in ['batal', 'retur', 'tanggal', 'hjakhir', 'nomor']]},
    'srvt_wo': {'columns': [{'name': c} for c in ['batal', 'tanggal', 'nomor']]},
}}
RENTANG = "p.tanggal >= '2025-01-01' AND p.tanggal < '2026-01-01'"


def _jual(filter_flag):
    return f"SELECT COUNT(p.nomor) FROM untt_penjualan p WHERE {RENTANG} AND {filter_flag}"


# --- diterima: penyebutan positif + SQL memilih flag = TRUE -----------------------

@pytest.mark.parametrize("filter_flag", [
    "p.batal = TRUE AND p.retur = FALSE",
    "p.batal IS TRUE AND NOT p.retur",
    "p.batal AND NOT COALESCE(p.retur, false)",
    "COALESCE(p.batal, false) AND p.retur = false",
    "TRUE = p.batal AND p.retur = false",
])
@pytest.mark.parametrize("pertanyaan", [
    "Berapa jumlah penjualan unit yang dibatalkan tahun 2025?",
    "Berapa penjualan yang batal tahun 2025",
    "jumlah pembatalan penjualan 2025",
])
def test_baris_batal_yang_diminta_eksplisit_diterima(pertanyaan, filter_flag):
    assert transaction_status_error(_jual(filter_flag), pertanyaan, SKEMA) is None


def test_wo_dibatalkan_diterima():
    sql = ("SELECT COUNT(DISTINCT nomor) FROM srvt_wo WHERE batal = TRUE "
           "AND tanggal >= '2025-01-01' AND tanggal < '2026-01-01'")
    assert transaction_status_error(sql, "Berapa jumlah work order servis yang dibatalkan tahun 2025?", SKEMA) is None


# --- tetap ditolak: default-deny tidak dilonggarkan -------------------------------

def test_tanpa_penyebutan_flag_tetap_wajib_dikecualikan():
    sql = _jual("p.batal = TRUE AND p.retur = FALSE")
    assert transaction_status_error(sql, "Berapa total penjualan unit tahun 2025?", SKEMA)


@pytest.mark.parametrize("pertanyaan", [
    "Berapa total penjualan tahun 2025, tanpa yang dibatalkan?",
    "penjualan 2025 tidak termasuk yang dibatalkan",
    "omzet penjualan 2025 kecuali yang batal",
    "penjualan 2025 selain yang dibatalkan",
    "penjualan yang tidak dibatalkan tahun 2025",
    "penjualan bukan yang batal 2025",
])
def test_penyebutan_bernegasi_artinya_dikecualikan_sehingga_batal_true_ditolak(pertanyaan):
    sql = _jual("p.batal = TRUE AND p.retur = FALSE")
    assert transaction_status_error(sql, pertanyaan, SKEMA)


def test_sql_yang_tidak_memfilter_flag_tetap_ditolak_walau_pertanyaan_menyebutnya():
    # Pertanyaan menyebut "dibatalkan" tetapi SQL tidak memilih baris batal sama sekali.
    sql = _jual("p.retur = FALSE")
    assert transaction_status_error(sql, "Berapa penjualan yang dibatalkan tahun 2025?", SKEMA)


def test_pilihan_batal_false_bukan_permintaan_baris_batal():
    sql = _jual("p.batal = FALSE AND p.retur = FALSE")
    assert transaction_status_error(sql, "Berapa penjualan yang dibatalkan tahun 2025?", SKEMA) is None
    # batal = false mengecualikan batal sehingga lolos sebagai transaksi valid biasa.


def test_or_dengan_valid_tidak_dianggap_memilih_baris_batal():
    sql = _jual("(p.batal = TRUE OR p.batal = FALSE) AND p.retur = FALSE")
    assert transaction_status_error(sql, "Berapa penjualan yang dibatalkan tahun 2025?", SKEMA)


def test_flag_retur_tetap_wajib_dikecualikan_bila_tidak_disebut():
    # Pertanyaan hanya menyebut batal: retur tetap harus dikecualikan oleh SQL.
    sql = _jual("p.batal = TRUE")
    assert transaction_status_error(sql, "Berapa penjualan yang dibatalkan tahun 2025?", SKEMA)


def test_retur_yang_diminta_eksplisit_diterima_dan_batal_tetap_wajib():
    sql = _jual("p.retur = TRUE AND p.batal = FALSE")
    assert transaction_status_error(sql, "Berapa penjualan yang diretur tahun 2025?", SKEMA) is None
    sql_tanpa_batal = _jual("p.retur = TRUE")
    assert transaction_status_error(sql_tanpa_batal, "Berapa penjualan yang diretur tahun 2025?", SKEMA)


def test_frasa_inklusi_lama_tetap_berfungsi():
    sql = _jual("p.retur = FALSE")
    assert transaction_status_error(sql, "penjualan termasuk batal tahun 2025", SKEMA) is None


# --- pembantu: deteksi penyebutan ------------------------------------------------

@pytest.mark.parametrize("pertanyaan,harapan", [
    ("yang dibatalkan", True), ("jumlah batal", True), ("pembatalan", True), ("dibatalin", True),
    ("tanpa yang dibatalkan", False), ("tidak termasuk batal", False),
    ("kecuali yang dibatalkan", False), ("bukan yang batal", False),
    ("total penjualan", False),
    # Negasi yang berlaku pada hal lain tidak membatalkan permintaan baris batal.
    ("yang dibatalkan, tidak termasuk yang retur", True),
])
def test_deteksi_penyebutan_flag_batal(pertanyaan, harapan):
    assert _flag_diminta_positif(pertanyaan, 'batal') is harapan


def test_pesan_penolakan_menyebut_filter_konkret_yang_harus_ditambahkan():
    # Run #86: pesan lama membuat Claude mengirim SQL yang sama empat kali tanpa menambah
    # filter retur. Pesan kini menyebut fragmen SQL yang dibutuhkan.
    sql = _jual("p.batal = TRUE")
    pesan = transaction_status_error(sql, "Berapa penjualan yang dibatalkan tahun 2025?", SKEMA)
    assert pesan and "untt_penjualan.retur" in pesan
    assert "p.retur = FALSE" in pesan and "NOT COALESCE(p.retur, false)" in pesan
