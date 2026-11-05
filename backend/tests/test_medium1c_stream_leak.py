"""Regresi MEDIUM-1c: SSE /chat/query-stream tak membocorkan exception internal.

Lanjutan MEDIUM-1b. Saat itu jalur REST /chat/query sudah memakai detail generik
untuk PlanningError (502) & SqlComposerError (502), tetapi jalur SSE
/chat/query-stream masih mengirim str(e) mentah ke event
{"jenis":"galat","detail":...} — terlihat di Network browser sebagai
"Rate limit provider — coba lagi sebentar".

Kontrak (sama seperti MEDIUM-1b):
- status code dipertahankan (502),
- detail event jadi generik,
- pesan rahasia TIDAK ada di stream,
- logger app.routers.chat tetap merekam detail asli (caplog).
"""
import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.security import require_user_role
from app.main import app
from app.services.query_planner import PlanningError
from app.services.sql_composer import SqlComposerError

PESAN_PLAN = "Perencana AI gagal. Silakan coba lagi."
PESAN_COMPOSE = "Perencana AI gagal menyusun query. Silakan coba lagi."
PESAN_GENERIK_500 = "Permintaan gagal diproses karena kendala aplikasi."

# user_id unik per test agar rate limit in-memory modul tidak saling memukul.
_uid = [982001]


@pytest.fixture
def client_user(monkeypatch):
    uid = _uid[0]
    _uid[0] += 1
    app.dependency_overrides[require_user_role] = lambda: {
        "user_id": uid, "username": "tester_medium1c", "role": "user",
        "allowed_branches": ["TST_01"],
    }
    # Pool core palsu; query stream tidak lagi membaca chat_mode tenant.
    fake_pool = AsyncMock()
    fake_pool.fetchrow = AsyncMock(return_value=None)
    monkeypatch.setattr("app.routers.chat.get_core_pool",
                        AsyncMock(return_value=fake_pool))
    monkeypatch.setattr("app.routers.chat.get_tenant_pool_manager",
                        lambda: MagicMock())
    client = TestClient(app, raise_server_exceptions=False)
    yield client
    app.dependency_overrides.clear()


def _stream(client):
    return client.post("/chat/query-stream", json={
        "branch_code": "TST_01", "question": "omzet bulan ini"})


def test_stream_planning_error_tidak_bocor(client_user, caplog):
    secret = "LEAK_PROBE_XYZ_stream_plan"
    with caplog.at_level(logging.ERROR, logger="app.routers.chat"):
        with patch("app.services.vanna_engine.jalankan_mode_vanna",
                   AsyncMock(side_effect=PlanningError(secret))):
            resp = _stream(client_user)

    # SSE selalu HTTP 200; galat dikirim sebagai event {"jenis":"galat",...}.
    assert resp.status_code == 200, resp.text[:300]
    assert secret not in resp.text
    assert PESAN_PLAN in resp.text
    assert '"status": 502' in resp.text or '"status":502' in resp.text
    # detail lama (str(e)) TIDAK boleh muncul.
    assert "Rate limit provider" not in resp.text
    assert secret in caplog.text


def test_stream_compose_error_tidak_bocor(client_user, caplog):
    secret = "LEAK_PROBE_XYZ_stream_compose"
    with caplog.at_level(logging.ERROR, logger="app.routers.chat"):
        with patch("app.services.vanna_engine.jalankan_mode_vanna",
                   AsyncMock(side_effect=SqlComposerError(secret))):
            resp = _stream(client_user)

    assert resp.status_code == 200, resp.text[:300]
    assert secret not in resp.text
    assert PESAN_COMPOSE in resp.text
    assert '"status": 502' in resp.text or '"status":502' in resp.text
    assert secret in caplog.text


def test_stream_generic_error_tidak_bocor_dan_tercatat(client_user, caplog):
    secret = "LEAK_PROBE_XYZ_stream_generic"
    with caplog.at_level(logging.ERROR, logger="app.routers.chat"):
        with patch("app.services.vanna_engine.jalankan_mode_vanna",
                   AsyncMock(side_effect=RuntimeError(secret))):
            resp = _stream(client_user)

    assert resp.status_code == 200, resp.text[:300]
    assert secret not in resp.text
    assert PESAN_GENERIK_500 in resp.text
    assert '"code": "application_failure"' in resp.text
    assert 'admin_detail' not in resp.text
    assert '"status": 500' in resp.text or '"status":500' in resp.text
    assert secret in caplog.text
