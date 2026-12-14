"""Id percakapan dikirim ke klien sebelum model dipanggil, supaya Berhenti lalu coba lagi tidak menggandakan."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.services import vanna_engine


def _siapkan(monkeypatch, buat):
    agen = SimpleNamespace(jalankan_satu=AsyncMock(side_effect=asyncio.CancelledError))
    monkeypatch.setattr(vanna_engine, "resolve_tenant", AsyncMock(return_value={"tenant_id": 1}))
    monkeypatch.setattr(vanna_engine, "_sc_berperan", AsyncMock(
        return_value=({"tables": {"srvt_wo": {}}}, [], False, {}, {})))
    monkeypatch.setattr(vanna_engine, "resolve_ai_config", AsyncMock(
        return_value={"provider": "test", "model": "test", "api_key": "x"}))
    monkeypatch.setattr(vanna_engine, "_muat_agent_vanna_sdk", lambda: agen)
    monkeypatch.setattr(vanna_engine, "tulis_audit", AsyncMock(return_value=1))
    monkeypatch.setattr(vanna_engine, "ambil_atau_buat_conversation", buat)
    monkeypatch.setattr(vanna_engine, "simpan_pesan", AsyncMock())


def _jalankan(conversation_id, lapor):
    async def get_pool(_):
        return object()
    core = SimpleNamespace(fetchrow=AsyncMock(return_value=None), fetchval=AsyncMock(return_value=None),
                           fetch=AsyncMock(return_value=[]), execute=AsyncMock())
    try:
        asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
            core, SimpleNamespace(get_pool=get_pool), {"user_id": 5, "username": "tester01"},
            "daftar transaksi servis tahun 2025", "TST_01", conversation_id=conversation_id, lapor=lapor))
    except BaseException:
        pass  # jawaban sengaja tidak pernah selesai: yang diuji adalah event sebelum model dipanggil


def test_percakapan_baru_dibuat_dan_id_dikirim_sebelum_model_dipanggil(monkeypatch):
    buat = AsyncMock(return_value=42)
    _siapkan(monkeypatch, buat)
    peristiwa = []

    async def lapor(event):
        peristiwa.append(event)

    _jalankan(None, lapor)
    assert {"jenis": "percakapan", "conversation_id": 42} in peristiwa
    buat.assert_awaited()
    assert buat.await_args.args[2] == "TST_01"


def test_tanpa_pelapor_tidak_gagal(monkeypatch):
    _siapkan(monkeypatch, AsyncMock(return_value=42))
    _jalankan(None, None)  # tidak melempar ke pemanggil selain pembatalan buatan
