"""Review 1.11: timeout agent memakai SISA anggaran permintaan, bukan anggaran penuh.

Dengan anggaran penuh, pembatalan luar selalu menang sehingga jalur TIMEOUT terstruktur (hasil per tab, SQL
terakhir) tidak pernah terjadi, dan audit timeout menyimpan generated_sql=None padahal SQL sudah jalan.
"""
import inspect
import time

from app.services import chat_deadline, vanna_engine
from app.services.chat_deadline import request_state, sisa_waktu


def test_tanpa_tenggat_memakai_bawaan():
    token = request_state.set(None)
    try:
        assert sisa_waktu(300) == 300
    finally:
        request_state.reset(token)


def test_sisa_dikurangi_waktu_terpakai_dan_margin():
    token = request_state.set({'tenggat': time.monotonic() + 100})
    try:
        sisa = sisa_waktu(300)
        assert 100 - chat_deadline.MARGIN_PEMBERSIHAN_DETIK - 1 < sisa <= 100 - chat_deadline.MARGIN_PEMBERSIHAN_DETIK
    finally:
        request_state.reset(token)


def test_tenggat_lewat_tetap_minimal_satu_detik():
    token = request_state.set({'tenggat': time.monotonic() - 10})
    try:
        assert sisa_waktu(300) == 1.0
    finally:
        request_state.reset(token)


def test_engine_dan_router_memakai_tenggat():
    src = "".join(inspect.getsource(f) for f in (  # giliran dipecah per tahap (12 Des 2026)
        vanna_engine._jalankan_mode_vanna_sdk, vanna_engine._proses_giliran_vanna, vanna_engine._jalankan_fanout_vanna, vanna_engine._panggil_agent_tunggal, vanna_engine._jawab_hasil_tunggal, vanna_engine._catat_gagal_giliran_vanna))
    assert "timeout_seconds=settings.chat_request_timeout_seconds" not in src
    # Jalur tunggal memakai margin pembersihan biasa; tab fanout memakai margin fanout (review 1.11 lanjutan).
    assert src.count("timeout_seconds=sisa_waktu(settings.chat_request_timeout_seconds)") == 1
    assert src.count("settings.chat_request_timeout_seconds, margin=MARGIN_FANOUT_DETIK") == 2
    from app.routers import chat
    from app.services import chat_anggaran
    budget = inspect.getsource(chat_anggaran.jalankan_dengan_anggaran)
    assert "'tenggat':time.monotonic()" in budget and "generated_sql=state.get('sql_terakhir')" in budget


# ---------------------------------------------------------------------------
# Review 1.11 lanjutan: fanout parsial ketika satu tab lambat atau tertahan antrean.
# ---------------------------------------------------------------------------
def _nilai(tab, kolom):
    return tab["rows"][0][tab["columns"].index(kolom)]


def _tab_ok(baris):
    return {"status": "OK", "sql_final": "SELECT 1 AS bulan, 952 AS unit_terjual, 1 AS total_omzet LIMIT 500",
            "jumlah_lolos_verifier": 1, "jumlah_sql_dieksekusi": 1, "jumlah_sql_dicek_verifier": 1,
            "sql_final_kolom": ["bulan", "unit_terjual", "total_omzet"],
            "sql_final_baris": [{"bulan": 1, "unit_terjual": baris, "total_omzet": 1}], "sql_final_n_baris": 1,
            "verdict_per_sql": [{"sql": "SELECT 1 AS bulan", "ok": True}]}


def test_tab_fanout_tertahan_antrean_menjadi_timeout_dan_tab_lain_tetap_tampil(monkeypatch):
    import asyncio

    from tests.test_vanna_sdk_fanout import _siapkan_vanna_fanout

    monkeypatch.setattr(vanna_engine, "VANNA_SEMAPHORE", asyncio.Semaphore(1))
    dipanggil = []

    async def hasil(_cfg, _prompt, idx, _schema, **_kwargs):
        dipanggil.append(idx)
        await asyncio.sleep(1.6)  # memegang satu-satunya giliran melewati sisa tenggat tab berikutnya
        return {"status": "OK", "sql_final": "SELECT 12 AS kunjungan_15000km", "jumlah_lolos_verifier": 1,
                "jumlah_sql_dieksekusi": 1, "sql_final_kolom": ["kunjungan_15000km"],
                "sql_final_baris": [{"kunjungan_15000km": 12}], "sql_final_n_baris": 1,
                "verdict_per_sql": [{"sql": "SELECT 12 AS kunjungan_15000km", "ok": True}]}

    _agent, manager = _siapkan_vanna_fanout(monkeypatch, hasil)
    token = request_state.set({"tenggat": time.monotonic() + chat_deadline.MARGIN_FANOUT_DETIK + 1.0})
    try:
        hasil_akhir = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
            object(), manager, {"user_id": 5, "username": "tester01"},
            "servis 15000km vs penjualan pada tahun 2024", "TST_01"))
    finally:
        request_state.reset(token)

    assert dipanggil == [0]  # tab kedua tidak pernah mendapat giliran agent
    assert hasil_akhir["is_partial"] is True and len(hasil_akhir["tabs"]) == 1
    assert _nilai(hasil_akhir["tabs"][0], "kunjungan_15000km") == 12
    audit = vanna_engine.tulis_audit.await_args.kwargs["ai_json_filter"]
    gagal, = audit["tab_failures"]
    assert gagal["kind"] == "timeout"
    assert audit["tab_sql_attempts"][hasil_akhir["tabs"][0]["id"]][0]["sql"] == "SELECT 12 AS kunjungan_15000km"
    assert audit["tab_sql_attempts"][gagal["id"]] == []


def test_tab_lambat_memakai_margin_fanout_dan_tab_selesai_tetap_masuk_audit(monkeypatch):
    import asyncio

    from tests.test_vanna_sdk_fanout import _siapkan_vanna_fanout

    batas = {}

    async def hasil(_cfg, _prompt, idx, _schema, **kwargs):
        batas[idx] = kwargs["timeout_seconds"]
        if idx == 0:
            return {"status": "TIMEOUT >80s", "jumlah_lolos_verifier": 0, "jumlah_sql_dieksekusi": 1,
                    "verdict_per_sql": [{"sql": "SELECT lambat FROM srvt_wo", "ok": True}]}
        return _tab_ok(350)

    _agent, manager = _siapkan_vanna_fanout(monkeypatch, hasil)
    token = request_state.set({"tenggat": time.monotonic() + 100})
    try:
        hasil_akhir = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
            object(), manager, {"user_id": 5, "username": "tester01"},
            "berikan laporan perbandingan servis 20000 kilometer vs penjualan 2024", "TST_01"))
    finally:
        request_state.reset(token)

    assert all(100 - chat_deadline.MARGIN_FANOUT_DETIK - 2 < b <= 100 - chat_deadline.MARGIN_FANOUT_DETIK
               for b in batas.values())
    assert hasil_akhir["is_partial"] is True and _nilai(hasil_akhir["tabs"][0], "unit_terjual") == 350
    audit = vanna_engine.tulis_audit.await_args.kwargs["ai_json_filter"]
    gagal, = audit["tab_failures"]
    assert gagal["kind"] == "timeout"
    assert audit["tab_sql_attempts"][gagal["id"]][0]["sql"] == "SELECT lambat FROM srvt_wo"


def test_sql_terakhir_dicatat_per_tab_fanout_paralel():
    """Runner agent menulis SQL ke state bersama; id tab dari ContextVar per task membuat catatan tidak saling timpa."""
    import asyncio

    from app.services.agen import vanna_agen

    sumber = inspect.getsource(vanna_agen)
    assert "state.setdefault('sql_terakhir_bagian',{})[bagian_permintaan.get()]=sql" in sumber
    state = {}

    async def tab(nama, jeda):
        chat_deadline.bagian_permintaan.set(nama)
        await asyncio.sleep(jeda)
        # Tiruan baris yang sama di runner agent.
        state["sql_terakhir"] = f"SELECT {nama}"
        state.setdefault("sql_terakhir_bagian", {})[chat_deadline.bagian_permintaan.get()] = f"SELECT {nama}"

    async def utama():
        await asyncio.gather(tab("sub_mobil", 0.02), tab("sub_servis", 0.01))
    asyncio.run(utama())
    assert state["sql_terakhir_bagian"] == {"sub_mobil": "SELECT sub_mobil", "sub_servis": "SELECT sub_servis"}
    assert chat_deadline.bagian_permintaan.get() is None


def test_audit_timeout_luar_memuat_sql_terakhir_setiap_tab(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock

    import pytest

    from app.routers import chat
    from app.services import chat_anggaran
    from app.services.chat_deadline import ChatRequestTimeout

    audit = AsyncMock()
    monkeypatch.setattr(chat.settings, "chat_request_timeout_seconds", .05)
    monkeypatch.setattr("app.services.chat_pipeline.tulis_audit", audit)

    async def kerja():
        state = request_state.get()
        state["sql_terakhir"] = "SELECT servis"
        state["sql_terakhir_bagian"] = {"sub_mobil": "SELECT mobil", "sub_servis": "SELECT servis"}
        await asyncio.sleep(30)
    payload = chat.ChatQueryRequest(question="mobil vs servis", branch_code="TST_01", mode="vanna")
    with pytest.raises(ChatRequestTimeout):
        asyncio.run(chat_anggaran.jalankan_dengan_anggaran(kerja(), object(), payload, {"user_id": 1}))
    kwargs = audit.await_args.kwargs
    assert kwargs["generated_sql"] == "SELECT servis"
    assert kwargs["ai_json_filter"]["sql_terakhir_bagian"] == {"sub_mobil": "SELECT mobil",
                                                               "sub_servis": "SELECT servis"}
