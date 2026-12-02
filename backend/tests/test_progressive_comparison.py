import pytest
from app.services.fanout_engine import _ekstrak_dua_periode
from app.services.vanna_engine import _bersihkan_emoji_teks


def test_ekstrak_dua_periode():
    assert _ekstrak_dua_periode("bandingkan penjualan 2024 vs 2025") == ("2024", "2025")
    assert _ekstrak_dua_periode("pembelian tahun 2025 dan 2026") == ("2025", "2026")
    assert _ekstrak_dua_periode("komparasi semester 1 vs semester 2") == ("semester 1", "semester 2")
    assert _ekstrak_dua_periode("data tahun 2025 saja") is None


def test_bersihkan_emoji_teks():
    teks_dengan_emoji = "📊 Ringkasan Penjualan: Rp 1,5 M 🚀 Naik 20% ✨"
    bersih = _bersihkan_emoji_teks(teks_dengan_emoji)
    assert "📊" not in bersih
    assert "🚀" not in bersih
    assert "✨" not in bersih
    assert "Ringkasan Penjualan: Rp 1,5 M" in bersih


def test_ekstrak_periode_waktu_3_dan_4_tahun():
    from app.services.fanout_engine import _ekstrak_periode_waktu
    res_3 = _ekstrak_periode_waktu("sekarang coba bandingkan 2020 vs 2021 vs 2022")
    assert res_3 == ["2020", "2021", "2022"]

    res_4 = _ekstrak_periode_waktu("tampilkan rincian transaksi 2020, 2021, 2022, dan 2023 terpisah")
    assert res_4 == ["2020", "2021", "2022", "2023"]


# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
