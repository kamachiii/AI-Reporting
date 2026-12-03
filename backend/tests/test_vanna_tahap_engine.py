"""Review 4.1: tahap yang dikeluarkan dari `_jalankan_mode_vanna_sdk` tetap setara dengan kode sebelumnya.

Kesetaraan jalur bahagia dijaga tes rekaman pipeline (3.13). Tes ini menjaga jalur galat: penangan galat di fungsi
utama memakai `request_spec` terakhir yang sudah tersusun, jadi tahap 2 harus mengisinya bertahap.
"""
import inspect

import pytest

from app.services import vanna_engine as engine


class _StoreGagal:
    failure_context = None
    prompt_state = None

    async def load_state(self):
        raise RuntimeError("konteks native tidak bisa dibaca")


@pytest.mark.anyio
async def test_tahap_permintaan_gagal_tetap_meninggalkan_permintaan_tersusun():
    st = engine._PermintaanTersusun(None)
    with pytest.raises(RuntimeError, match="konteks native"):
        await engine._susun_permintaan(st, "penjualan unit bulan ini", [], _StoreGagal())
    assert st.intent_question
    assert st.request_spec == engine.request_context("penjualan unit bulan ini", st.intent_question)


@pytest.mark.anyio
async def test_tahap_permintaan_tanpa_native_sama_dengan_kontrak_langsung():
    st = engine._PermintaanTersusun(None)
    await engine._susun_permintaan(st, "penjualan unit bulan ini", [], None)
    assert st.request_spec == engine.request_context("penjualan unit bulan ini", st.intent_question)
    assert st.prior_result is None


def test_fungsi_utama_menyalin_permintaan_di_finally():
    src = inspect.getsource(engine._jalankan_mode_vanna_sdk)
    awal = src.index("await _susun_permintaan(st, question, history, native_store)")
    assert src.index("finally:", awal) < src.index("request_spec = st.request_spec", awal)


@pytest.mark.anyio
async def test_hidrasi_tanpa_percakapan_dan_tanpa_native_kosong():
    assert await engine._hidrasi_riwayat(None, {"user_id": 1}, "X", None, None, None) == (None, [])
