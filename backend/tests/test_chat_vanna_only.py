import pytest
from fastapi.testclient import TestClient

from app.core.security import require_user_role
from app.main import app


@pytest.mark.parametrize("legacy_mode", ["auto", "tier1", "tier2", "vanna", None])
def test_rest_chat_selalu_memanggil_vanna(monkeypatch, legacy_mode):
    import app.routers.chat as chat_router
    import app.services.vanna_engine as vanna_engine

    calls = []
    uid = 987100 + ["auto", "tier1", "tier2", "vanna", None].index(legacy_mode)
    app.dependency_overrides[require_user_role] = lambda: {
        "user_id": uid, "username": "vanna_only", "role": "user",
        "allowed_branches": ["TST_01"],
    }

    async def fake_pool():
        return object()

    async def fake_vanna(core_pool, tenant_pool_manager, user, question,
                         branch_code, *, conversation_id=None, lapor=None):
        calls.append((user, question, branch_code))
        return {"source": "vanna", "rows": [], "row_count": 0}

    monkeypatch.setattr(chat_router, "get_core_pool", fake_pool)
    monkeypatch.setattr(chat_router, "get_tenant_pool_manager", lambda: object())
    monkeypatch.setattr(vanna_engine, "jalankan_mode_vanna", fake_vanna)
    chat_router._chat_calls.clear()

    payload = {"branch_code": "TST_01", "question": "cek data"}
    if legacy_mode is not None:
        payload["mode"] = legacy_mode

    try:
        response = TestClient(app).post("/chat/query", json=payload)
    finally:
        app.dependency_overrides.pop(require_user_role, None)

    assert response.status_code == 200, response.text
    assert response.json()["source"] == "vanna"
    assert len(calls) == 1
    assert calls[0][0]["_use_vanna_sdk"] is True


def test_tenant_mode_legacy_endpoints_tidak_tersedia():
    client = TestClient(app)
    for path, payload in (
        ("/admin/tenants/TST_01/mode", {"mode": "tier1"}),
        ("/admin/tenants/TST_01/tier2", {"enabled": True}),
    ):
        response = client.post(path, json=payload)
        assert response.status_code == 404
