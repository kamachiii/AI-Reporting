"""Test endpoint admin Kelola Izin Role (Fase C)."""
import pytest
from fastapi.testclient import TestClient

from app.core.security import require_admin_role
from app.main import app


class FakeRolePool:
    def __init__(self):
        self.rows = {
            "sales_manager": {
                "role": "sales_manager",
                "allowed_tables": ["untt_penjualan"],
                "denied_columns": ["untt_penjualan.hjpokok"],
                "allowed_branches_mode": "own",
                "updated_at": None,
            },
        }
        self.audits = 0

    async def fetch(self, query, *args):
        if "FROM role_permissions" in query and "WHERE role" not in query:
            return list(self.rows.values())
        return []

    async def fetchrow(self, query, *args):
        if "FROM role_permissions" in query and "WHERE role" in query:
            return self.rows.get(args[0])
        return None

    async def fetchval(self, query, *args):
        if "FROM role_permissions" in query:
            return args[0] if args[0] in self.rows else None
        return 0

    async def execute(self, query, *args):
        if query.strip().startswith("UPDATE role_permissions"):
            r = self.rows.get(args[3])
            if r:
                r["allowed_tables"] = args[0]
                r["denied_columns"] = args[1]
                r["allowed_branches_mode"] = args[2]
                return "UPDATE 1"
            return "UPDATE 0"
        if query.strip().startswith("INSERT INTO audit_logs"):
            self.audits += 1
            return "INSERT 1"
        return "OK"


@pytest.fixture
def client_admin(monkeypatch):
    pool = FakeRolePool()
    from app.routers.admin import roles as roles_router

    async def _pool():
        return pool
    monkeypatch.setattr(roles_router, "get_core_pool", _pool)
    app.dependency_overrides[require_admin_role] = lambda: {
        "user_id": 1, "username": "admin", "role": "admin"
    }
    client = TestClient(app)
    yield client, pool
    app.dependency_overrides.clear()


def test_list_roles(client_admin):
    client, _ = client_admin
    resp = client.get("/admin/roles")
    assert resp.status_code == 200
    assert resp.json()["items"][0]["role"] == "sales_manager"


def test_update_role_ok_dan_audit(client_admin):
    client, pool = client_admin
    resp = client.put("/admin/roles/sales_manager", json={
        "allowed_tables": ["untt_penjualan", "srvt_wo"],
        "denied_columns": ["untt_*"],
        "allowed_branches_mode": "own"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["allowed_tables"] == ["untt_penjualan", "srvt_wo"]
    assert data["denied_columns"] == ["untt_*"]
    assert pool.audits == 1


def test_update_role_tak_dikenal_400(client_admin):
    client, _ = client_admin
    assert client.put("/admin/roles/superhero", json={
        "allowed_tables": ["a"], "denied_columns": [],
        "allowed_branches_mode": "own"}).status_code == 400


def test_update_role_validasi_400(client_admin):
    client, _ = client_admin
    base = {"allowed_tables": ["untt_penjualan"], "denied_columns": [],
            "allowed_branches_mode": "own"}
    assert client.put("/admin/roles/sales_manager", json={
        **base, "allowed_tables": []}).status_code in (400, 422)
    assert client.put("/admin/roles/sales_manager", json={
        **base, "allowed_tables": ["tabel rusak!"]}).status_code == 400
    assert client.put("/admin/roles/sales_manager", json={
        **base, "denied_columns": ["bukan format"]}).status_code == 400
    assert client.put("/admin/roles/sales_manager", json={
        **base, "allowed_branches_mode": "semua"}).status_code == 400
