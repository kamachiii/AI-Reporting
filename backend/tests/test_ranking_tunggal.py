"""Ranking tunggal dibaca dari teks pertanyaan, bukan dari interpretasi model (10 Des 2026).

Run #1165: model mengosongkan `ranking.count` untuk "Bulan apa ... tertinggi", lalu SQL tanpa LIMIT 1 lolos karena
gerbang ranking hanya memeriksa bila count terisi. Korpus TST_01: 53 SQL salah yang dulu lolos kini ditolak, 0 SQL
benar ikut ditolak.
"""
import pytest

from app.services.agen.vanna_agen import periksa_makna_sql
from app.services.database_source import source_scope
from app.services.vanna_context import ranking_context, request_context, requested_count

SKEMA = {"tables": {
    "untt_penjualan": {"columns": [{"name": c} for c in ("nomor", "tanggal", "hjakhir", "batal", "retur")]},
    "srvt_wo": {"columns": [{"name": c} for c in ("nomor", "tanggal", "batal")]},
}}


@pytest.mark.parametrize("tanya, jumlah, arah", [
    ("Bulan apa omzet penjualan unit tertinggi pada tahun 2025?", 1, "desc"),
    ("Bulan apa work order servis paling banyak pada tahun 2025?", 1, "desc"),
    ("Bulan apa penjualan unit paling sedikit pada tahun 2024?", 1, "asc"),
    ("Tahun berapa omzet penjualan unit tertinggi antara 2019 sampai 2025?", 1, "desc"),
    ("Siapa salesman dengan penjualan terbanyak 2025?", 1, "desc"),
    ("Tipe apa yang paling laku tahun 2024?", 1, "desc"),
    ("Tampilkan 3 bulan dengan nilai faktur servis tertinggi tahun 2025", 3, "desc"),
    # Bukan ranking satu kelompok: daftar, nilai tunggal, atau tanpa superlatif.
    ("Bulan apa saja yang omzetnya tertinggi?", None, "desc"),
    ("Siapa saja pelanggan terbanyak?", None, "desc"),
    ("Berapa nilai tertinggi faktur servis 2025?", None, "desc"),
    ("Berapa omzet penjualan tahun 2025?", None, None),
    ("Bandingkan omzet tahun 2024 dan 2025", None, None),
])
def test_jumlah_dan_arah_ranking_dari_teks(tanya, jumlah, arah):
    assert requested_count(tanya) == jumlah
    assert ranking_context(tanya)["direction"] == arah


def test_ranking_tahun_diperingkat_sebagai_satu_kumpulan():
    rk = ranking_context("Tahun berapa omzet penjualan unit tertinggi antara 2019 sampai 2025?")
    assert rk["cohort"] == "shared" and rk["kelompok_periode"] is True
    assert "kelompok_periode" not in ranking_context("Bulan apa omzet tertinggi pada 2024 dan 2025?")


def _periksa(sql, tanya):
    with source_scope({"db_engine": "postgresql"}):
        hasil = periksa_makna_sql(sql, tanya, request_context(tanya, tanya), SKEMA)
    return (hasil or {}).get("reason")


@pytest.mark.parametrize("tanya, sql_tanpa_batas", [
    ("Bulan apa omzet penjualan unit tertinggi pada tahun 2025?",
     "SELECT EXTRACT(MONTH FROM tanggal) AS bulan, SUM(hjakhir) AS omzet FROM untt_penjualan "
     "WHERE COALESCE(batal, FALSE) = FALSE AND COALESCE(retur, FALSE) = FALSE "
     "AND tanggal >= '2025-01-01' AND tanggal < '2026-01-01' GROUP BY EXTRACT(MONTH FROM tanggal) ORDER BY omzet DESC"),
    ("Bulan apa work order servis paling banyak pada tahun 2025?",
     "SELECT EXTRACT(MONTH FROM tanggal) AS bulan, COUNT(nomor) AS jumlah_wo FROM srvt_wo "
     "WHERE COALESCE(batal, FALSE) = FALSE AND tanggal >= '2025-01-01' AND tanggal < '2026-01-01' "
     "GROUP BY EXTRACT(MONTH FROM tanggal) ORDER BY jumlah_wo DESC"),
    ("Tahun berapa omzet penjualan unit tertinggi antara 2019 sampai 2025?",
     "SELECT EXTRACT(YEAR FROM tanggal) AS tahun, SUM(hjakhir) AS omzet FROM untt_penjualan "
     "WHERE COALESCE(batal, FALSE) = FALSE AND COALESCE(retur, FALSE) = FALSE "
     "AND tanggal >= '2019-01-01' AND tanggal < '2026-01-01' GROUP BY EXTRACT(YEAR FROM tanggal) ORDER BY omzet DESC"),
])
def test_tanpa_limit_1_ditolak_dengan_limit_1_lolos(tanya, sql_tanpa_batas):
    alasan = _periksa(sql_tanpa_batas, tanya)
    assert alasan and "Ranking 1" in alasan and "`batas` = 1" in alasan
    assert _periksa(sql_tanpa_batas + " LIMIT 1", tanya) is None
