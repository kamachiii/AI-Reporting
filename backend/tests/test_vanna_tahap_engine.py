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


def _domain():
    return {"id": "penjualan", "title": "Penjualan", "prompt": "penjualan unit", "focus": "penjualan unit"}


def test_rakit_tab_gagal_tanpa_baris_dan_pesan_aman():
    tab = engine._rakit_tab_fanout(_domain(), {"status": "ERROR"}, "ERROR", "penjualan unit",
                                   engine.request_context("penjualan unit", "penjualan unit"), None)
    assert tab["rows"] == [] and tab["row_count"] == 0 and tab["_query_valid"] is False
    assert tab["error"] == "query tidak lolos verifikasi atau gagal dijalankan"
    assert tab["ringkasan"] == "" and tab["label"] == tab["title"]


def test_rakit_tab_timeout_dan_provider_memakai_pesan_masing_masing():
    spec = engine.request_context("penjualan unit", "penjualan unit")
    assert engine._rakit_tab_fanout(_domain(), {}, "TIMEOUT_QUEUE", "q", spec, None)["error"] == "waktu query habis"
    tab = engine._rakit_tab_fanout(_domain(), {"provider_unavailable": True}, "ERROR", "q", spec, None)
    assert tab["error"].startswith("Layanan AI sementara tidak tersedia")


def _tab_kosong(tab_id, hasil=None, **lain):
    return {"id": tab_id, "title": tab_id.title(), "_hasil_agent": hasil or {}, "_query_valid": False,
            "error": "", "rows": [], **lain}


def test_gabung_semua_tab_ditolak_scope_role_mengembalikan_none(monkeypatch):
    monkeypatch.setattr(engine, "_penolakan_hanya_scope_role", lambda hasil: True)
    monkeypatch.setattr(engine, "_punya_penolakan_scope_role", lambda hasil: True)
    tabs = [_tab_kosong("penjualan"), _tab_kosong("servis")]
    assert engine._gabung_tab_fanout(tabs, tabs, "q", "q", {}, "domain", 0.0) is None


def test_gabung_tanpa_data_menaikkan_galat_yang_sama():
    tabs = [_tab_kosong("penjualan", {"provider_unavailable": True}), _tab_kosong("servis")]
    with pytest.raises(engine.AIProviderUnavailableError):
        engine._gabung_tab_fanout(tabs, tabs, "q", "q", {}, "domain", 0.0)
    tabs = [_tab_kosong("penjualan"), _tab_kosong("servis")]
    with pytest.raises(engine.SqlGuardError, match="Semua laporan fanout"):
        engine._gabung_tab_fanout(tabs, tabs, "q", "q", {}, "domain", 0.0)


def test_fungsi_utama_mengisi_sql_sebelum_menyimpan_jawaban_fanout():
    src = inspect.getsource(engine._jalankan_mode_vanna_sdk)
    awal = src.index("gabungan = _gabung_tab_fanout(")
    assert src.index('sql = gabungan["response"]["sql"]', awal) < src.index("await _simpan_jawaban_fanout(", awal)
    assert src.index("verifier_trace = {", 0) < awal and src.index("fanout_attempts = {", 0) < awal
