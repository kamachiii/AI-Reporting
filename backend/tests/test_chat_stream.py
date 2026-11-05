"""Test endpoint SSE /chat/query-stream (napas progresif).

1. Guard cabang keluar SEBELUM stream (403, bukan event).
2. Alur vanna: status -> ... -> selesai membawa jawaban utuh.
3. Galat pipeline -> event galat (bukan exception HTTP di tengah stream).
"""
import json

import pytest
from fastapi.testclient import TestClient

from app.core.security import require_user_role
from app.main import app


def _klien(user):
    app.dependency_overrides[require_user_role] = lambda: user
    client = TestClient(app)
    return client


def _teardown():
    app.dependency_overrides.clear()


def _bingkai(resp):
    events = []
    for line in resp.text.split("\n"):
        if line.startswith("data: "):
            events.append(json.loads(line[6:]))
    return events


def test_stream_tolak_cabang_asing_sebelum_stream(monkeypatch):
    import app.routers.chat as chat_router

    async def _pool():
        raise AssertionError("tidak boleh menyentuh DB saat guard gagal")

    monkeypatch.setattr(chat_router, "get_core_pool", _pool)
    client = _klien({"user_id": 999, "username": "t",
                     "allowed_branches": ["TST_01"]})
    try:
        r = client.post("/chat/query-stream", json={
            "branch_code": "TST_02", "question": "halo", "mode": "auto"})
        assert r.status_code == 403
    finally:
        _teardown()


@pytest.mark.parametrize("legacy_mode", ["auto", "tier1", "tier2", "vanna", None])
def test_stream_chat_selalu_memanggil_vanna(monkeypatch, legacy_mode):
    import app.routers.chat as chat_router
    import app.services.vanna_engine as ve

    async def _pool():
        return object()

    async def _palsu(core_pool, tpm, user, question, branch_code,
                     conversation_id=None, lapor=None):
        assert lapor is not None
        await lapor({"jenis": "status", "tahap": "mulai",
                     "pesan": "Memahami pertanyaan…"})
        await lapor({"jenis": "tab", "id": "sub_a", "judul": "A",
                     "baris": 2, "galat": None})
        return {"ok": True, "rows": [[1]]}

    monkeypatch.setattr(chat_router, "get_core_pool", _pool)
    monkeypatch.setattr(ve, "jalankan_mode_vanna", _palsu)
    client = _klien({"user_id": 998, "username": "t",
                     "allowed_branches": ["TST_02"]})
    payload = {"branch_code": "TST_02", "question": "halo"}
    if legacy_mode is not None:
        payload["mode"] = legacy_mode
    try:
        r = client.post("/chat/query-stream", json=payload)
        assert r.status_code == 200
        assert "text/event-stream" in r.headers["content-type"]
        events = _bingkai(r)
        jenis = [e["jenis"] for e in events]
        assert jenis[0] == "status"
        assert "tab" in jenis
        assert jenis[-1] == "selesai"
        assert events[-1]["jawaban"]["ok"] is True
        assert events[-1]["jawaban"]["rows"] == [[1]]
        assert events[-1]["jawaban"]["usage"]["calls"] == 0
    finally:
        _teardown()


def test_stream_galat_pipeline_jadi_event(monkeypatch):
    import app.routers.chat as chat_router
    import app.services.vanna_engine as ve
    from app.services.chat_pipeline import TenantTidakAda

    async def _pool():
        return object()

    async def _gagal(*a, **k):
        raise TenantTidakAda("Cabang 'XX' belum terhubung.")

    monkeypatch.setattr(chat_router, "get_core_pool", _pool)
    monkeypatch.setattr(ve, "jalankan_mode_vanna", _gagal)
    client = _klien({"user_id": 997, "username": "t",
                     "allowed_branches": ["TST_02"]})
    try:
        r = client.post("/chat/query-stream", json={
            "branch_code": "TST_02", "question": "halo", "mode": "vanna"})
        assert r.status_code == 200
        events = _bingkai(r)
        assert events[-1]["jenis"] == "galat"
        assert events[-1]["status"] == 409
    finally:
        _teardown()
