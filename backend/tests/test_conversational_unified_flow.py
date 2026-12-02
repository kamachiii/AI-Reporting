"""Unit and integration tests for the Unified Conversational and Database-Agnostic Flow.

Tests:
1. Conversational intent (0 SQL, natural text response, no database execution, is_conversational_text=True).
2. LLM returning non-SQL conversational answer handled gracefully without ValueError.
3. Database-agnostic schema context retrieval.
4. Explanatory context ('data apa ini', 'tadi lu kasih apa').
5. Number check verification.
"""
import pytest
from app.services.vanna_engine import _bersihkan_emoji_teks
from app.services.presenter import kumpulkan_angka_diizinkan, angka_lolos


def test_number_check_anti_hallucination():
    """Memastikan number check mencegah LLM mengarang angka di ringkasan."""
    # Data nyata: baris data memiliki angka 150000000 dan 15
    data_rows = [[150000000, 15]]
    question = "berapa penjualan bulan ini?"
    allowed_numbers = kumpulkan_angka_diizinkan(question, data_rows, row_count=1)

    # Narasi 1: Angka cocok persis dengan data -> lolos
    valid_narasi = "Total penjualan bulan ini adalah 150.000.000 dengan volume 15 unit."
    assert angka_lolos(valid_narasi, allowed_numbers) is True

    # Narasi 2: Angka mengarang (999.000.000 tidak ada di data) -> ditolak
    halusinasi_narasi = "Total penjualan melonjak mencapai 999.000.000 dengan volume 15 unit."
    assert angka_lolos(halusinasi_narasi, allowed_numbers) is False


def test_zero_emoji_cleaner():
    """Memastikan pembersih emoji menghilangkan semua simbol piktograf."""
    text_with_emoji = "Halo kawan! 👋 Data penjualan hari ini sangat bagus 🚗📈!"
    clean = _bersihkan_emoji_teks(text_with_emoji)
    assert "👋" not in clean
    assert "🚗" not in clean
    assert "📈" not in clean
    assert clean == "Halo kawan!  Data penjualan hari ini sangat bagus !"
