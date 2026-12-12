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
    src = "".join(inspect.getsource(f) for f in (  # giliran dipecah per tahap (12 Des 2026)
        engine._jalankan_mode_vanna_sdk, engine._proses_giliran_vanna, engine._jalankan_fanout_vanna, engine._panggil_agent_tunggal, engine._jawab_hasil_tunggal, engine._catat_gagal_giliran_vanna))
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
    src = "".join(inspect.getsource(f) for f in (  # giliran dipecah per tahap (12 Des 2026)
        engine._jalankan_mode_vanna_sdk, engine._proses_giliran_vanna, engine._jalankan_fanout_vanna, engine._panggil_agent_tunggal, engine._jawab_hasil_tunggal, engine._catat_gagal_giliran_vanna))
    awal = src.index("gabungan = _gabung_tab_fanout(")
    assert src.index('sql = gabungan["response"]["sql"]', awal) < src.index("await _simpan_jawaban_fanout(", awal)
    assert src.index("verifier_trace = {", 0) < awal and src.index("fanout_attempts = {", 0) < awal


def test_status_agent_urutan_galat_tetap():
    with pytest.raises(engine.AIConfigError):
        engine._periksa_status_agent({"provider_access_denied": True, "status": "TIMEOUT"}, "TIMEOUT", False)
    with pytest.raises(engine.AIProviderUnavailableError):
        engine._periksa_status_agent({"provider_unavailable": True}, "TIMEOUT", False)
    with pytest.raises(TimeoutError):
        engine._periksa_status_agent({}, "TIMEOUT_QUEUE", False)
    with pytest.raises(engine.SqlGuardError, match="gate intent"):
        engine._periksa_status_agent({}, "DITOLAK", False)
    with pytest.raises(RuntimeError, match="tidak menghasilkan jawaban: ERROR"):
        engine._periksa_status_agent({}, "ERROR", False)
    assert engine._periksa_status_agent({}, "OK", False) is False
    assert engine._periksa_status_agent({}, "ERROR", True) is False


def test_status_agent_penolakan_scope_role_dijawab_fungsi_utama(monkeypatch):
    monkeypatch.setattr(engine, "_penolakan_hanya_scope_role", lambda hasil: True)
    assert engine._periksa_status_agent({}, "DITOLAK", False) is True
    src = "".join(inspect.getsource(f) for f in (  # giliran dipecah per tahap (12 Des 2026)
        engine._jalankan_mode_vanna_sdk, engine._proses_giliran_vanna, engine._jalankan_fanout_vanna, engine._panggil_agent_tunggal, engine._jawab_hasil_tunggal, engine._catat_gagal_giliran_vanna))
    awal = src.index("if _periksa_status_agent(hasil, status, incomplete_answer):")
    assert src.index('"refusal", mulai, origin="role_scope"', awal) < src.index("_rakit_jawaban_tunggal(", awal)


def _kunci_konteks_stub(sumber, nama):
    import re
    awal = sumber.index(f"return await {nama}(")
    blok = sumber[sumber.index("SimpleNamespace(", awal):sumber.index("))", awal)]
    return set(re.findall(r"\b(\w+)=\1\b", blok))


@pytest.mark.parametrize("kelas, metode, nama", [
    ("LlmTerukur", "send_request", "_kirim_permintaan_llm_terukur"),
    ("VerifierRegistry", "transform_args", "_verifikasi_argumen_sql"),
    ("LlmTerukur", "stream_request", "_stream_llm_terukur"),
    ("VerifierRegistry", "execute", "_jalankan_tool_terverifikasi"),
    ("RunnerAman", "run_sql", "_run_sql_runner_aman"),
    ("RunnerPoolAman", "run_sql", "_run_sql_pool_aman"),
    ("RunSqlToolChat", "execute", "_jalankan_run_sql_chat"),
    ("ConversationEnhancer", "enhance_system_prompt", "_perkaya_prompt_sistem"),
])
def test_bangun_agent_mengirim_semua_nama_closure_ke_tahap(kelas, metode, nama):
    """Tahap 6a/6b: konteks yang dikirim metode = nama yang dibongkar fungsi tahap = closure metode di bangun_agent.

    Metode yang memakai `super()` mengirim `_super=super()`, dan badan yang dipindah tidak lagi memanggil `super()`.
    """
    import re

    from app.services.agen import vanna_agen
    sumber_bangun = inspect.getsource(vanna_agen.bangun_agent)
    sumber_tahap = inspect.getsource(getattr(vanna_agen, nama))
    dikirim = _kunci_konteks_stub(sumber_bangun, nama)
    dibongkar = set(re.findall(r"^    (\w+) = ctx\.\1$", sumber_tahap, re.M)) - {"_super"}
    kode_kelas = next(c for c in vanna_agen.bangun_agent.__code__.co_consts
                      if hasattr(c, "co_code") and c.co_name == kelas)
    kode_metode = next(c for c in kode_kelas.co_consts if hasattr(c, "co_code") and c.co_name == metode)
    assert dikirim == dibongkar == set(kode_metode.co_freevars) - {"__class__"}
    assert dikirim
    pakai_super = "__class__" in kode_metode.co_freevars
    awal = sumber_bangun.index(f"return await {nama}(")
    assert ("_super=super()" in sumber_bangun[awal:sumber_bangun.index("))", awal)]) == pakai_super
    assert ("_super = ctx._super" in sumber_tahap) == pakai_super and "super()" not in sumber_tahap
