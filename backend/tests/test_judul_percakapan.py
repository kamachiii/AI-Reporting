"""Judul arsip percakapan: layak dibaca, bukan potongan mentah."""
from app.services.chat_pipeline import judul_percakapan


def test_judul_terlalu_pendek_diganti():
    assert judul_percakapan("pe") == "Percakapan baru"
    assert judul_percakapan("   ") == "Percakapan baru"
    assert judul_percakapan(None) == "Percakapan baru"


def test_judul_dirapikan_dan_huruf_awal_besar():
    assert judul_percakapan("  gw   mau info  ") == "Gw mau info"
    assert judul_percakapan("tampilkan work order?") == "Tampilkan work order"


def test_judul_panjang_dipotong_pada_batas_kata():
    judul = judul_percakapan(
        "berapa total piutang pelanggan tahun ini dan bagaimana tren bulanannya dibanding tahun lalu ya")
    assert len(judul) <= 60
    assert judul.endswith("tren")
    assert not judul.endswith(" ")
