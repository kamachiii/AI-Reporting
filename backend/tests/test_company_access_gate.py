"""Company parent-gate and explicit status endpoint regressions."""
import asyncio
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.galat_domain import GalatDomain
from fastapi import HTTPException


class AccessPool:
    def __init__(self, mode="own", company_active=True, branch_active=True,
                 connection_active=True, tenant_active=True):
        self.mode = mode
        self.company_active = company_active
        self.branch_active = branch_active
        self.connection_active = connection_active
        self.tenant_active = tenant_active
        self.calls = []
        self.branches = {"C_ACTIVE": (True, True), "C_PARENT_OFF": (True, False),
                         "C_BRANCH_OFF": (False, True)}
        self.assignments = ["C_ACTIVE", "C_PARENT_OFF", "C_BRANCH_OFF"]
        self.db_mappings = 2
        self.company_branch_flags = {"B1": True, "B2": False}

    async def fetchrow(self, sql, *args):
        self.calls.append(("fetchrow", sql, args))
        if "FROM users" in sql:
            return {"role": "user", "is_active": True}
        if "FROM role_permissions" in sql:
            if self.mode == "missing":
                raise RuntimeError("role permissions unavailable")
            return {"allowed_branches_mode": self.mode}
        if "FROM companies WHERE code" in sql:
            return {"is_active": self.company_active}
        if "FROM branches b JOIN companies c" in sql:
            return {"branch_aktif": self.branch_active,
                    "company_aktif": self.company_active}
        if "LEFT JOIN branches" in sql and "FROM tenants t" in sql:
            return {
                "db_connection_id": 19,
                "branch_active": self.branch_active,
                "company_active": self.company_active,
                "connection_active": self.connection_active,
            }
        if "UPDATE db_connections" in sql:
            return {"id": args[1], "name": "Registry", "is_active": args[0]}
        return None

    async def fetch(self, sql, *args):
        self.calls.append(("fetch", sql, args))
        assert "JOIN companies" in sql and "c.is_active = true" in sql.lower()
        if "FROM branches b" in sql:
            return [{"code": code} for code, (branch, company) in self.branches.items()
                    if branch and company]
        if "FROM user_branches ub" in sql:
            return [{"code": code} for code in self.assignments
                    if self.branches[code][0] and self.branches[code][1]]
        return []

    async def fetchval(self, sql, *args):
        self.calls.append(("fetchval", sql, args))
        if "COUNT(*) FROM tenants" in sql:
            return self.db_mappings
        if "SELECT 1 FROM companies" in sql:
            return 1
        return None

    async def execute(self, sql, *args):
        self.calls.append(("execute", sql, args))
        if "UPDATE companies SET" in sql:
            self.company_active = args[2]
        if "UPDATE tenants SET is_active" in sql:
            self.tenant_active = args[0]
        return "UPDATE 1"

    def acquire(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    @asynccontextmanager
    async def transaction(self):
        yield self


@pytest.mark.parametrize("mode", ["all", "own", "missing"])
def test_login_and_require_roles_only_return_effectively_active_branches(mode):
    import jwt
    from app.core.config import settings
    from app.core.security import require_roles
    from app.routers import auth

    pool = AccessPool(mode=mode)
    pool.fetchrow = _login_and_guard_fetchrow(pool, mode)
    credentials = MagicMock()
    credentials.credentials = jwt.encode(
        {"user_id": 7, "username": "branch-user", "role": "user"},
        settings.secret_key, algorithm=settings.algorithm)

    async def get_pool():
        return pool

    def verify_password(_password, _hash):
        return True

    request = MagicMock()
    request.client.host = f"192.0.2.{['all', 'own', 'missing'].index(mode) + 1}"
    with patch.object(auth, "get_core_pool", get_pool), \
         patch.object(auth, "verify_password", verify_password):
        login_result = asyncio.run(auth.login(
            auth.LoginRequest(username=f"user-{mode}", password="valid"), request))
    assert login_result.allowed_branches == ["C_ACTIVE"]

    async def call_guard():
        with patch("app.core.database.get_core_pool", get_pool):
            return await require_roles("user")(credentials)

    guarded = asyncio.run(call_guard())
    assert guarded["allowed_branches"] == ["C_ACTIVE"]
    branch_queries = [sql.lower() for kind, sql, _ in pool.calls
                      if kind == "fetch" and ("branches" in sql.lower())]
    assert branch_queries
    assert all("join companies" in sql and "c.is_active = true" in sql
               for sql in branch_queries)


def _login_and_guard_fetchrow(pool, mode):
    async def fetchrow(sql, *args):
        pool.calls.append(("fetchrow", sql, args))
        if "FROM users" in sql:
            return {"id": 7, "username": f"user-{mode}",
                    "password_hash": "fixture", "role": "user",
                    "is_active": True}
        if "FROM role_permissions" in sql:
            if mode == "missing":
                raise RuntimeError("missing permissions table")
            return {"allowed_branches_mode": mode}
        return None
    return fetchrow


@pytest.mark.parametrize("company_active,branch_active,connection_active,tenant_active",
                         [(False, True, True, True),
                          (True, False, True, True),
                          (True, True, False, True),
                          (True, True, True, False)])
def test_resolve_tenant_fails_closed_for_inactive_access_layers(
        company_active, branch_active, connection_active, tenant_active):
    from app.services.chat_pipeline import TenantTidakAda, resolve_tenant

    pool = AsyncMock()
    pool.fetchrow = AsyncMock(return_value={
        "tenant_aktif": tenant_active, "branch_aktif": branch_active,
        "company_aktif": company_active, "koneksi_aktif": connection_active,
    })
    with pytest.raises(TenantTidakAda):
        asyncio.run(resolve_tenant(pool, "C_ACTIVE"))
    sql = pool.fetchrow.await_args.args[0]
    assert "JOIN branches" in sql and "JOIN companies" in sql
    assert "JOIN db_connections" in sql


def test_resolve_tenant_accepts_only_when_all_access_layers_active():
    from app.services.chat_pipeline import resolve_tenant

    row = {"tenant_aktif": True, "branch_aktif": True,
           "company_aktif": True, "koneksi_aktif": True,
           "tenant_id": 5}
    pool = AsyncMock()
    pool.fetchrow = AsyncMock(return_value=row)
    assert asyncio.run(resolve_tenant(pool, "C_ACTIVE"))["tenant_id"] == 5


@pytest.mark.parametrize("company_active", [False, True])
def test_company_status_change_never_mutates_branch_statuses(monkeypatch,
                                                            company_active):
    from app.routers.admin import companies
    from app.services import admin_audit

    pool = AccessPool()
    monkeypatch.setattr(companies, "get_core_pool", AsyncMock(return_value=pool))
    monkeypatch.setattr(admin_audit, "get_core_pool", AsyncMock(return_value=pool))
    audit = AsyncMock()
    monkeypatch.setattr(admin_audit, "tulis_audit", audit)

    result = asyncio.run(companies.update_company(
        "CO", companies.CompanyUpdate(name="Company", is_active=company_active),
        user={"user_id": 2}))

    assert result["message"]
    assert pool.company_active is company_active
    assert pool.company_branch_flags == {"B1": True, "B2": False}
    sql_updates = [sql for kind, sql, _ in pool.calls if kind == "execute"]
    assert len(sql_updates) == 1 and "UPDATE companies" in sql_updates[0]
    assert audit.await_count == 1


@pytest.mark.parametrize("action", ["create", "replace"])
@pytest.mark.parametrize("company_active,branch_active", [(False, True), (True, False)])
def test_tenant_connection_rejects_inactive_parent_or_branch(
        monkeypatch, action, company_active, branch_active):
    from app.routers.admin import tenants
    from app.services import admin_audit

    pool = AccessPool(company_active=company_active,
                      branch_active=branch_active)
    monkeypatch.setattr(tenants, "get_core_pool", AsyncMock(return_value=pool))
    monkeypatch.setattr(admin_audit, "get_core_pool", AsyncMock(return_value=pool))
    monkeypatch.setattr(admin_audit, "tulis_audit", AsyncMock())

    async def invoke():
        if action == "create":
            return await tenants.create_tenant(
                tenants.TenantCreate(branch_code="B3", db_connection_id=19),
                user={})
        return await tenants.update_tenant(
            "B3", tenants.TenantCreate(branch_code="B3", db_connection_id=19),
            user={})

    with pytest.raises(HTTPException) as error:
        asyncio.run(invoke())
    assert error.value.status_code == 400
    assert not any(kind == "execute" and "INSERT INTO tenants" in sql
                   for kind, sql, _ in pool.calls)
    assert not any(kind == "execute" and "UPDATE tenants SET db_connection_id" in sql
                   for kind, sql, _ in pool.calls)


def test_create_branch_rejects_inactive_company(monkeypatch):
    from app.routers.admin import companies
    from app.services import admin_audit

    pool = AccessPool(company_active=False)
    monkeypatch.setattr(companies, "get_core_pool", AsyncMock(return_value=pool))
    monkeypatch.setattr(admin_audit, "get_core_pool", AsyncMock(return_value=pool))
    monkeypatch.setattr(admin_audit, "tulis_audit", AsyncMock())
    with pytest.raises(GalatDomain) as error:
        asyncio.run(companies.create_branch(
            companies.BranchCreate(code="B3", name="Branch", company_code="CO"),
            user={}))
    assert error.value.status_code == 400
    assert not any("INSERT INTO branches" in sql for _, sql, _ in pool.calls)


def test_registry_status_is_audited_and_preserves_tenant_mappings(monkeypatch):
    from app.routers.admin import db_connections
    from app.services import admin_audit

    pool = AccessPool()
    monkeypatch.setattr(db_connections, "get_core_pool", AsyncMock(return_value=pool))
    monkeypatch.setattr(admin_audit, "get_core_pool", AsyncMock(return_value=pool))
    audit = AsyncMock()
    monkeypatch.setattr(admin_audit, "tulis_audit", audit)

    result = asyncio.run(db_connections.set_db_connection_status(
        19, db_connections.DbConnectionStatusUpdate(is_active=False),
        user={"user_id": 2}))

    assert result["is_active"] is False
    assert result["used_by"] == 2
    assert "pemetaan tenant tetap tersimpan" in result["message"]
    assert pool.db_mappings == 2
    assert audit.await_count == 1
    assert not any("DELETE FROM tenants" in sql for _, sql, _ in pool.calls)


@pytest.mark.parametrize("company_active,branch_active,connection_active,enabled,expected",
                         [(True, True, True, True, 200),
                          (False, True, True, True, 400),
                          (True, False, True, True, 400),
                          (True, True, False, True, 400),
                          (False, False, False, False, 200)])
def test_tenant_status_requires_active_dependencies_only_when_enabling(
        monkeypatch, company_active, branch_active, connection_active,
        enabled, expected):
    from app.routers.admin import tenants
    from app.services import admin_audit

    pool = AccessPool(company_active=company_active,
                      branch_active=branch_active,
                      connection_active=connection_active)
    monkeypatch.setattr(tenants, "get_core_pool", AsyncMock(return_value=pool))
    monkeypatch.setattr(admin_audit, "get_core_pool", AsyncMock(return_value=pool))
    audit = AsyncMock()
    monkeypatch.setattr(admin_audit, "tulis_audit", audit)

    async def call():
        return await tenants.set_tenant_status(
            "C_ACTIVE", tenants.TenantStatusUpdate(is_active=enabled),
            user={"user_id": 2})

    if expected == 400:
        with pytest.raises(HTTPException) as error:
            asyncio.run(call())
        assert error.value.status_code == 400
        assert pool.tenant_active is True
    else:
        result = asyncio.run(call())
        assert result["is_active"] is enabled
        assert result["effective_access"] is (
            enabled and all((company_active, branch_active, connection_active)))
        assert pool.tenant_active is enabled
        assert audit.await_count == 1


def test_branches_with_tenants_exposes_separate_boolean_statuses(monkeypatch):
    from app.routers.admin import companies

    rows = [
        {
            "code": "B_PARENT_OFF", "name": "Branch", "company_code": "CO",
            "address": "", "is_active": True, "company_active": False,
            "tenant_active": False, "db_connection_active": True,
            "db_connection_id": 19, "db_name_label": "Registry",
            "db_host": "localhost", "db_port": 5432, "db_name": "tenant_db",
        },
        {
            "code": "B_UNMAPPED", "name": "Unmapped", "company_code": "CO",
            "address": "", "is_active": False, "company_active": True,
            "tenant_active": False, "db_connection_active": False,
            "db_connection_id": None, "db_name_label": None,
            "db_host": None, "db_port": None, "db_name": None,
        },
    ]
    pool = AsyncMock()
    pool.fetch = AsyncMock(return_value=rows)
    monkeypatch.setattr(companies, "get_core_pool", AsyncMock(return_value=pool))

    result = asyncio.run(companies.get_branches_with_tenants(user={}))
    sql = pool.fetch.await_args.args[0]

    assert "LEFT JOIN companies c" in sql
    assert "COALESCE(c.is_active, FALSE) AS company_active" in sql
    assert "COALESCE(t.is_active, FALSE) AS tenant_active" in sql
    assert "COALESCE(d.is_active, FALSE) AS db_connection_active" in sql
    assert "db_password" not in sql
    assert result[0]["is_active"] is True
    assert result[0]["company_active"] is False
    assert result[0]["tenant_active"] is False
    assert result[0]["db_connection_active"] is True
    assert all(isinstance(result[1][field], bool) for field in (
        "company_active", "tenant_active", "db_connection_active"))
    assert "db_password" not in result[0]


def test_branches_list_keeps_own_status_and_exposes_company_status(monkeypatch):
    from app.routers.admin import companies

    rows = [
        {"code": "B_PARENT_OFF", "name": "Branch", "company_code": "CO",
         "address": "", "is_active": True, "company_active": False},
        {"code": "B_BRANCH_OFF", "name": "Branch 2", "company_code": "CO2",
         "address": "", "is_active": False, "company_active": True},
    ]
    pool = AsyncMock()
    pool.fetch = AsyncMock(return_value=rows)
    monkeypatch.setattr(companies, "get_core_pool", AsyncMock(return_value=pool))

    result = asyncio.run(companies.get_branches(user={}))
    sql = pool.fetch.await_args.args[0]

    assert "LEFT JOIN companies c" in sql
    assert "COALESCE(c.is_active, FALSE) AS company_active" in sql
    assert result[0]["is_active"] is True
    assert result[0]["company_active"] is False
    assert result[1]["is_active"] is False
    assert result[1]["company_active"] is True


def test_resolve_tenant_blocks_shared_connection_without_verified_row_scope(monkeypatch):
    from app.services import chat_pipeline
    from app.services.chat_pipeline import TenantTidakAda

    pool = AsyncMock()
    pool.fetchrow = AsyncMock(return_value={
        "tenant_aktif": True, "branch_aktif": True,
        "company_aktif": True, "koneksi_aktif": True,
        "connection_tenant_count": 2,
    })
    audit = AsyncMock()
    monkeypatch.setattr(chat_pipeline, "tulis_audit", audit)

    with pytest.raises(TenantTidakAda, match="tanpa aturan isolasi baris"):
        asyncio.run(chat_pipeline.resolve_tenant(pool, "B_SHARED"))

    sql = pool.fetchrow.await_args.args[0]
    assert "connection_tenant_count" in sql
    audit.assert_awaited_once()
    assert audit.await_args.kwargs["status"] == "error"
    assert audit.await_args.kwargs["ai_json_filter"]["reason_code"] == (
        "shared_connection_without_verified_row_scope")
