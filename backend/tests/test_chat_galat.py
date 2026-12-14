"""Test pemetaan galat jalur vanna: verifier -> 422 beralasan, timeout -> 504.

Regresi insiden: penolakan verifier pasca-enforcement Fase B jatuh ke
500 generik di /query dan /query-stream (frontend sudah bisa merender
422 {gate, reason} — backend-nya yang tak pernah mengirim).
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

from app.core.security import require_platform_admin, require_user_role
from app.main import app
from app.services.sql_guard import SqlGuardError
from app.services.conversation_intent import VannaOutputError


@pytest.fixture
def client_user(monkeypatch):
    monkeypatch.setattr('app.routers.chat.get_core_pool', AsyncMock(return_value=object()))
    monkeypatch.setattr('app.routers.chat.cek_rate_limit', AsyncMock(return_value=None))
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
    assert data["failure"]["code"] == "query_check_failed"
    assert "fungsi dilarang" not in resp.text


def test_query_timeout_jadi_504(client_user):
    with patch("app.services.vanna_engine.jalankan_mode_vanna",
               side_effect=TimeoutError("Kueri membutuhkan waktu kalkulasi terlalu lama")):
        resp = _tanya(client_user)
    assert resp.status_code == 504, resp.text[:200]


def test_vanna_tanpa_output_bukan_penolakan_keamanan(client_user):
    with patch("app.services.vanna_engine.jalankan_mode_vanna",
               side_effect=VannaOutputError("detail internal")):
        resp = _tanya(client_user)
    assert resp.status_code == 502, resp.text
    assert resp.json()["failure"]["code"] == "generation_failure"
    assert "detail internal" not in resp.text
    assert "keamanan" not in resp.text


def test_stream_vanna_tanpa_output_bukan_penolakan_keamanan(client_user):
    with patch("app.services.vanna_engine.jalankan_mode_vanna",
               side_effect=VannaOutputError("detail internal")):
        resp = client_user.post("/chat/query-stream", json={
            "branch_code": "TST_01", "question": "data xyz", "mode": "vanna"})
    assert resp.status_code == 200
    assert '"status": 502' in resp.text or '"status":502' in resp.text
    assert "generation_failure" in resp.text
    assert "detail internal" not in resp.text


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
    assert "query_check_failed" in resp.text


def test_galat_verifier_422_tanpa_gate_tetap_422(client_user):
    from app.routers.chat import _galat_verifier_422
    exc = _galat_verifier_422(SqlGuardError("bentuk aneh tanpa pola"))
    assert exc.status_code == 422
    assert exc.detail["gate"] is None
    assert exc.detail['failure']['code']=='query_check_failed'
    assert 'bentuk aneh' not in str(exc.detail)


def test_galat_verifier_422_pesan_humanized(client_user):
    """HIGH-5/T-2: user awam tidak boleh melihat jargon gate/reason 3 lapis."""
    from app.routers.chat import _galat_verifier_422, _pesan_verifier_humanis

    exc = _galat_verifier_422(SqlGuardError(
        "verifier menolak (gate profil): "
        "konstruksi di luar profil (v2): RegexpLike"),{'role':'admin'})
    assert exc.status_code == 422
    pesan = exc.detail["message"]
    # Jargon teknis TIDAK boleh muncul di pesan user.
    assert "RegexpLike" not in pesan
    assert "konstruksi di luar profil" not in pesan
    # Saran konkret justru wajib ada.
    assert exc.detail['failure']['code']=='query_check_failed'
    assert '5.000 KM' not in pesan
    # Gate/reason mentah hanya lewat debug_detail (admin panel / Detail Teknis).
    assert exc.detail["debug_detail"]["gate"] == "profil"
    assert "RegexpLike" in exc.detail["debug_detail"]["reason"]

    # Whitelist + kolom -> saran metrik lain, tanpa nama kolom mentah.
    p_kolom = _pesan_verifier_humanis(
        "whitelist", "kolom 'dk.tipe' tidak ada di tabel yang diizinkan")
    assert "dk.tipe" not in p_kolom
    assert "penjualan unit" in p_kolom

    # Budget + AST -> saran memecah pertanyaan, tanpa istilah AST.
    p_budget = _pesan_verifier_humanis(
        "budget", "kedalaman AST 33 melebihi budget 18")
    assert "AST" not in p_budget
    assert "pecah" in p_budget

    p_intent = _pesan_verifier_humanis(
        "intent", "hasil wajib mengelompokkan metrik berdasarkan dimensi 'model'")
    assert "rincian yang Anda minta" in p_intent
    assert "satu total" in p_intent
    assert "ubah kalimat" not in p_intent

    # Default fallback untuk kasus lain (tetap pesan awam).
    p_default = _pesan_verifier_humanis("bentuk", "Multi-statement tidak diizinkan")
    assert p_default
    assert "Multi-statement" not in p_default


def test_failure_payload_preserves_admin_verifier_details_only_for_admin():
    from app.routers.chat import _failure_payload, _galat_verifier_422

    error=SqlGuardError('verifier menolak (gate profil): RegexpLike')
    admin={'role':'admin'}
    user={'role':'user'}
    admin_detail=_galat_verifier_422(error,admin).detail
    user_detail=_galat_verifier_422(error,user).detail

    admin_payload=_failure_payload(error,admin_detail,admin)['detail']
    user_payload=_failure_payload(error,user_detail,user)['detail']
    assert admin_payload['debug_detail']=={'gate':'profil','reason':'RegexpLike'}
    assert 'debug_detail' not in user_payload
