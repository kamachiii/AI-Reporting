"""Test pemetaan galat jalur vanna: verifier -> 422 beralasan, timeout -> 504.

Regresi insiden: penolakan verifier pasca-enforcement Fase B jatuh ke
500 generik di /query dan /query-stream (frontend sudah bisa merender
422 {gate, reason} — backend-nya yang tak pernah mengirim).
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

from app.core.security import require_admin_role, require_user_role
from app.main import app
from app.services.sql_guard import SqlGuardError


@pytest.fixture
def client_user(monkeypatch):
    app.dependency_overrides[require_user_role] = lambda: {
        "user_id": 4, "username": "tester01", "role": "user",
        "allowed_branches": ["TST_01"],
    }
    client = TestClient(app, raise_server_exceptions=False)
    yield client
    app.dependency_overrides.clear()


def _tanya(client_user):
    return client_user.post("/chat/query", json={
        "branch_code": "TST_01",
        "question": "tampilkan 5 model mobil terlaris galat mapper xyz",
        "mode": "vanna"})


def test_query_verifier_ditolak_jadi_422_beralasan(client_user):
    with patch("app.services.vanna_engine.jalankan_mode_vanna",
               side_effect=SqlGuardError(
                   "verifier menolak (gate profil): fungsi dilarang")):
        resp = _tanya(client_user)
    assert resp.status_code == 422, resp.text[:200]
    data = resp.json()["detail"]
    assert data["gate"] == "profil"
    assert "fungsi dilarang" in data["reason"]


def test_query_timeout_jadi_504(client_user):
    with patch("app.services.vanna_engine.jalankan_mode_vanna",
               side_effect=TimeoutError("Kueri membutuhkan waktu kalkulasi terlalu lama")):
        resp = _tanya(client_user)
    assert resp.status_code == 504, resp.text[:200]


def test_stream_verifier_ditolak_jadi_galat_422(client_user):
    with patch("app.services.vanna_engine.jalankan_mode_vanna",
               side_effect=SqlGuardError(
                   "verifier menolak (gate whitelist): tabel di luar whitelist")):
        resp = client_user.post("/chat/query-stream", json={
            "branch_code": "TST_01",
            "question": "tampilkan 5 model mobil terlaris galat stream xyz",
            "mode": "vanna"})
    assert resp.status_code == 200, resp.text[:200]
    assert '"status": 422' in resp.text or '"status":422' in resp.text
    assert "whitelist" in resp.text


def test_galat_verifier_422_tanpa_gate_tetap_422(client_user):
    from app.routers.chat import _galat_verifier_422
    exc = _galat_verifier_422(SqlGuardError("bentuk aneh tanpa pola"))
    assert exc.status_code == 422
    assert exc.detail["gate"] is None
    assert "bentuk aneh" in exc.detail["reason"]
