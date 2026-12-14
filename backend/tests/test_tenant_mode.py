import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient

from app.main import app
from app.core.security import require_platform_admin

@pytest.fixture(autouse=True)
def override_admin():
    app.dependency_overrides[require_platform_admin] = lambda: {
        "user_id": 1, "role": "admin", "username": "admin"
    }
    yield
    app.dependency_overrides.pop(require_platform_admin, None)

def test_tenant_mode_legacy_api_tidak_tersedia():
    client = TestClient(app)
    assert client.post(
        "/admin/tenants/TST_01/mode", json={"mode": "tier1"}
    ).status_code == 404
    assert client.post(
        "/admin/tenants/TST_01/tier2", json={"enabled": True}
    ).status_code == 404

def test_switching_tenant_connection_clears_the_old_schema_snapshot():
    client = TestClient(app)
    fake_pool = AsyncMock()
    fake_pool.fetchval = AsyncMock(return_value=True)
    fake_pool.fetchrow = AsyncMock(side_effect=[
        {"branch_aktif": True, "company_aktif": True},
        {"db_connection_id": 1}, None])
    fake_pool.execute = AsyncMock(return_value="UPDATE 1")

    with patch("app.routers.admin.tenants.get_core_pool", return_value=fake_pool), \
         patch("app.services.admin_audit.get_core_pool", return_value=fake_pool), \
         patch("app.services.admin_audit.tulis_audit", new_callable=AsyncMock):
        response = client.put(
            "/admin/tenants/TST_01",
            json={"branch_code": "TST_01", "db_connection_id": 2},
        )

    assert response.status_code == 200
    update = fake_pool.execute.await_args.args[0]
    assert "schema_config_json = '{}'::jsonb" in update


@pytest.mark.anyio
async def test_shared_tenant_resolver_tidak_membaca_flag_engine_legacy():
    from app.services.chat_pipeline import resolve_tenant

    pool = AsyncMock()
    pool.fetchrow = AsyncMock(return_value={
        "tenant_aktif": True, "branch_aktif": True,
        "company_aktif": True, "koneksi_aktif": True,
    })

    await resolve_tenant(pool, "TST_01")

    sql = pool.fetchrow.await_args.args[0]
    assert "chat_mode" not in sql
    assert "chat_tier2" not in sql


def test_admin_tenants_response_dan_sql_tidak_membaca_mode_lama(monkeypatch):
    from app.routers.admin import tenants as tenants_router

    class Pool:
        sql = ""

        async def fetch(self, sql):
            self.sql = sql
            return [{
                "branch_code": "FIX_CH", "db_connection_id": 17,
                "db_name_label": "Fixture ClickHouse", "db_host": "127.0.0.1",
                "db_port": 8123, "db_name": "fixture_database",
                "db_username": "fixture_reader", "db_engine": "clickhouse",
                "is_active": False, "branch_active": True,
                "company_active": False, "db_connection_active": True,
            }]

    pool = Pool()

    async def get_pool():
        return pool

    monkeypatch.setattr(tenants_router, "get_core_pool", get_pool)
    response = TestClient(app).get("/admin/tenants")

    assert response.status_code == 200
    assert "chat_mode" not in pool.sql
    assert "chat_tier2" not in pool.sql
    assert "dc.db_username" in pool.sql
    assert "b.is_active AS branch_active" in pool.sql
    assert "c.is_active AS company_active" in pool.sql
    assert "dc.is_active AS db_connection_active" in pool.sql
    tenant = response.json()[0]
    assert tenant["is_active"] is False
    assert tenant["branch_active"] is True
    assert tenant["company_active"] is False
    assert tenant["db_connection_active"] is True
    assert "db_password" not in pool.sql
    assert "db_password" not in tenant
