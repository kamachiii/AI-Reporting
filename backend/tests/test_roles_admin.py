"""Test endpoint admin Kelola Izin Role (Fase C)."""
import pytest
from fastapi.testclient import TestClient

from app.core.security import require_platform_admin
from app.main import app
from app.routers.admin import roles as roles_router


class FakeRolePool:
    def __init__(self):
        self.rows = {
            "sales_manager": {
                "role": "sales_manager",
                "permission_mode": "allow",
                "allowed_tables": ["untt_penjualan"],
                "denied_tables": [],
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
        if query.strip().startswith("UPDATE role_permissions SET denied_columns"):
            r = self.rows.get(args[2])
            if r:
                r["denied_columns"] = args[0]
                r["allowed_branches_mode"] = args[1]
                return "UPDATE 1"
            return "UPDATE 0"
        if query.strip().startswith("UPDATE role_permissions"):
            r = self.rows.get(args[5])
            if r:
                r["permission_mode"] = args[0]
                r["allowed_tables"] = args[1]
                r["denied_tables"] = args[2]
                r["denied_columns"] = args[3]
                r["allowed_branches_mode"] = args[4]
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
    app.dependency_overrides[require_platform_admin] = lambda: {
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
    # Hanya role yang telah terdaftar dapat diubah.
    assert client.put("/admin/roles/superhero", json={
        "allowed_tables": ["a"], "denied_columns": [],
        "allowed_branches_mode": "own"}).status_code == 404


def test_schema_catalog_filters_invalid_and_normalizes_columns():
    catalog = roles_router._parse_catalog({
        "tables": {
            "sales_header": {"columns": [
                {"name": "id"}, {"name": "net_total"}, {"name": "bad-name"},
            ]},
            "bad-table-name": {"columns": [{"name": "id"}]},
        },
    })
    assert catalog == [{"name": "sales_header", "columns": ["id", "net_total"]}]
    assert roles_router._parse_catalog("not-json") == []


@pytest.mark.anyio
async def test_save_mapping_validates_catalog_and_records_exact_permission(monkeypatch):
    class SourcePool:
        def __init__(self):
            self.writes = []

        async def fetchrow(self, query, *args):
            if "FROM db_connections" in query:
                return {"id": 8, "name": "Dealer Demo", "db_name": "dealer_demo"}
            return None

        async def fetchval(self, query, *args):
            if "schema_config_json" in query:
                return {"tables": {"sales_header": {"columns": [
                    {"name": "id"}, {"name": "net_total"}, {"name": "cost"},
                ]}}}
            if "role_registry" in query or "FROM db_connections" in query:
                return 1
            return None

        async def execute(self, query, *args):
            self.writes.append((query, args))
            return "INSERT 1"

    pool = SourcePool()
    async def _pool():
        return pool
    monkeypatch.setattr(roles_router, "get_core_pool", _pool)
    result = await roles_router.update_role_source(
        "branch_analyst", 8,
        roles_router.RoleSourceUpdate(
            permission_mode="allow",
            allowed_tables=["sales_header"],
            denied_tables=[],
            denied_columns=["sales_header.cost"],
        ),
        {"user_id": 7},
    )
    mapping_write = next(write for write in pool.writes if "role_source_permissions" in write[0])
    assert result["allowed_tables"] == ["sales_header"]
    assert mapping_write[1][2:] == (
        "allow", ["sales_header"], [], ["sales_header.cost"])


@pytest.mark.anyio
async def test_save_mapping_rejects_table_outside_selected_source(monkeypatch):
    from fastapi import HTTPException

    class SourcePool:
        async def fetchrow(self, query, *args):
            if "FROM db_connections" in query:
                return {"id": 8, "name": "Dealer Demo", "db_name": "dealer_demo"}
            return None

        async def fetchval(self, query, *args):
            if "schema_config_json" in query:
                return {"tables": {"sales_header": {"columns": [{"name": "id"}]}}}
            return None

    async def _pool():
        return SourcePool()
    monkeypatch.setattr(roles_router, "get_core_pool", _pool)
    with pytest.raises(HTTPException) as rejected:
        await roles_router.update_role_source(
            "branch_analyst", 8,
            roles_router.RoleSourceUpdate(
                permission_mode="allow", allowed_tables=["payroll_private"]),
            {"user_id": 7},
        )
    assert rejected.value.status_code == 400


def test_update_role_validasi_400(client_admin):
    client, _ = client_admin
    base = {"permission_mode": "allow", "allowed_tables": ["untt_penjualan"],
            "denied_tables": [], "denied_columns": [],
            "allowed_branches_mode": "own"}
    assert client.put("/admin/roles/sales_manager", json={
        **base, "allowed_tables": []}).status_code in (400, 422)
    assert client.put("/admin/roles/sales_manager", json={
        **base, "permission_mode": "mystery"}).status_code == 400
    assert client.put("/admin/roles/sales_manager", json={
        **base, "allowed_tables": ["tabel rusak!"]}).status_code == 400
    assert client.put("/admin/roles/sales_manager", json={
        **base, "denied_columns": ["bukan format"]}).status_code == 400
    assert client.put("/admin/roles/sales_manager", json={
        **base, "denied_columns": ["hjpokok"]}).status_code == 400
    assert client.put("/admin/roles/sales_manager", json={
        **base, "allowed_branches_mode": "semua"}).status_code == 400
    assert client.put("/admin/roles/sales_manager", json={
        **base, "permission_mode": "unrestricted",
        "allowed_tables": [], "denied_tables": ["untt_penjualan"]
    }).status_code == 400
    deny_response = client.put("/admin/roles/sales_manager", json={
        **base, "permission_mode": "deny", "allowed_tables": [],
        "denied_tables": ["untt_penjualan"]
    })
    assert deny_response.status_code == 200
    assert deny_response.json()["denied_tables"] == ["untt_penjualan"]


@pytest.mark.anyio
async def test_sumber_mode_kategori_hanya_menyimpan_kolom_terlarang(monkeypatch):
    """Untuk sumber mode kategori, aturan tabel tidak boleh berubah dari sini.

    Nilai permission_mode/allowed_tables/denied_tables yang tersimpan
    dipertahankan; payload tabel dari UI diabaikan supaya tidak ada dua
    sumber kebenaran untuk akses tabel.
    """
    class SourcePool:
        def __init__(self):
            self.writes = []

        async def fetchval(self, query, *args):
            if "sumber_kategori_aktif" in query:
                return "kategori"
            if "schema_config_json" in query:
                return {"tables": {"sales_header": {"columns": [
                    {"name": "id"}, {"name": "cost"}]}}}
            if "role_registry" in query or "FROM db_connections" in query:
                return 1
            return None

        async def fetchrow(self, query, *args):
            if "FROM db_connections" in query:
                return {"id": 8, "name": "Dealer Demo", "db_name": "dealer_demo"}
            if "FROM role_source_permissions" in query:
                return {"permission_mode": "allow",
                        "allowed_tables": ["sales_header"], "denied_tables": []}
            return None

        async def execute(self, query, *args):
            self.writes.append((query, args))
            return "INSERT 1"

    pool = SourcePool()

    async def _pool():
        return pool

    monkeypatch.setattr(roles_router, "get_core_pool", _pool)
    result = await roles_router.update_role_source(
        "branch_analyst", 8,
        roles_router.RoleSourceUpdate(
            permission_mode="deny",
            allowed_tables=[], denied_tables=["tabel_lain"],
            denied_columns=["sales_header.cost"]),
        {"user_id": 7},
    )
    tulis = next(w for w in pool.writes if "role_source_permissions" in w[0])
    assert tulis[1][2:] == ("allow", ["sales_header"], [], ["sales_header.cost"])
    assert result["mode"] == "kategori"
    assert result["allowed_tables"] == ["sales_header"]

def test_cakupan_role_baca_dan_simpan(client_admin):
    client, pool = client_admin
    awal = client.get("/admin/roles/sales_manager/cakupan")
    assert awal.status_code == 200
    assert awal.json()["denied_columns"] == ["untt_penjualan.hjpokok"]
    assert awal.json()["allowed_branches_mode"] == "own"

    resp = client.put("/admin/roles/sales_manager/cakupan", json={
        "allowed_branches_mode": "all",
        "denied_columns": ["untt_penjualan.hjpokok", "pelanggan.telepon"],
    })
    assert resp.status_code == 200
    assert resp.json()["allowed_branches_mode"] == "all"
    assert resp.json()["denied_columns"] == ["untt_penjualan.hjpokok", "pelanggan.telepon"]
    assert pool.rows["sales_manager"]["allowed_branches_mode"] == "all"
    assert pool.audits == 1


def test_cakupan_role_tolak_mode_dan_kolom_tidak_valid(client_admin):
    client, _ = client_admin
    assert client.put("/admin/roles/sales_manager/cakupan", json={
        "allowed_branches_mode": "semua", "denied_columns": [],
    }).status_code == 400
    assert client.put("/admin/roles/sales_manager/cakupan", json={
        "allowed_branches_mode": "own", "denied_columns": ["bukan format"],
    }).status_code == 400
    assert client.put("/admin/roles/sales_manager/cakupan", json={
        "allowed_branches_mode": "own", "denied_columns": ["a.b.c"],
    }).status_code == 400


def test_cakupan_role_tidak_dikenal_404(client_admin):
    client, _ = client_admin
    assert client.get("/admin/roles/superhero/cakupan").status_code == 404
    assert client.put("/admin/roles/superhero/cakupan", json={
        "allowed_branches_mode": "own", "denied_columns": [],
    }).status_code == 404


@pytest.mark.anyio
async def test_role_tanpa_aturan_sumber_tidak_dilaporkan_semua_tabel(monkeypatch):
    """Review 3.19 (K4): sumber tanpa aturan role dilaporkan belum diatur, bukan 'unrestricted'."""
    class SourcePool:
        async def fetchrow(self, query, *args):
            if "FROM db_connections" in query:
                return {"id": 8, "name": "Dealer Demo", "db_name": "dealer_demo"}
            return None

        async def fetchval(self, query, *args):
            if "schema_config_json" in query:
                return {"tables": {"sales_header": {"columns": [{"name": "id"}]}}}
            if "role_registry" in query:
                return 1
            if "sumber_kategori_aktif" in query:
                return None
            return None

    pool = SourcePool()

    async def _pool():
        return pool
    monkeypatch.setattr(roles_router, "get_core_pool", _pool)
    result = await roles_router.get_role_source("branch_analyst", 8, {"user_id": 7})
    assert result["is_mapped"] is False
    assert result["permission_mode"] is None
