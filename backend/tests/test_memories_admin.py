"""Test endpoint admin Kelola SQL Memory (QA2-01) + regresi save-pending.

Menguji:
1. GET /admin/memories (list, filter branch/status, status liar -> 400)
2. DELETE /admin/memories/{id} (sukses + audit, 404 + audit)
3. Guard require_admin_role (user -> 403)
4. Regresi QA2-01: save jawaban Vanna memakai status 'pending'
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock

from app.core.security import require_admin_role
from app.main import app


class FakeMemPool:
    def __init__(self):
        self.rows = [
            {"id": 1, "branch_code": "TST_01",
             "pertanyaan_ternormalisasi": "berapa omzet?",
             "sql": "SELECT 1", "status": "approved", "sumber": "vanna",
             "times_used": 5, "updated_at": None},
            {"id": 2, "branch_code": "TST_02",
             "pertanyaan_ternormalisasi": "berapa unit?",
             "sql": "SELECT 2", "status": "pending", "sumber": "vanna",
             "times_used": 1, "updated_at": None},
        ]
        self.audits = []

    async def fetchval(self, query, *args):
        if "COUNT(*)" in query:
            return len(self.rows)
        return 0

    async def fetch(self, query, *args):
        if "FROM sql_memory" in query and "JOIN tenants" in query:
            if "WHERE m.id = " in query:
                for r in self.rows:
                    if r["id"] == args[0]:
                        return r
                return None
            return list(self.rows)
        return []

    async def fetchrow(self, query, *args):
        if query.lstrip().startswith("UPDATE sql_memory"):
            for r in self.rows:
                if r["id"] == args[0] and r["status"] == "pending":
                    r["status"] = "approved" if "'approved'" in query else "rejected"
                    return {"id": r["id"]}
            return None
        if "WHERE m.id = $1" in query:
            for r in self.rows:
                if r["id"] == args[0]:
                    return r
            return None
        rows = await self.fetch(query, *args)
        if isinstance(rows, dict):
            return rows
        return rows[0] if rows else None

    async def execute(self, query, *args):
        if query.strip().startswith("DELETE FROM sql_memory"):
            before = len(self.rows)
            self.rows = [r for r in self.rows if r["id"] != args[0]]
            return "DELETE 1" if len(self.rows) < before else "DELETE 0"
        if "UPDATE sql_memory SET status" in query:
            for r in self.rows:
                if r["id"] == args[0]:
                    return "UPDATE 1"
            return "UPDATE 0"
        if query.strip().startswith("INSERT INTO audit_logs"):
            # Tiru constraint NOT NULL audit_logs.branch_code ($2):
            # audit tanpa cabang HARUS gagal seperti di Postgres asli.
            assert args[1] is not None, \
                "audit branch_code null melanggar NOT NULL"
            self.audits.append(args)
            return "INSERT 1"
        return "OK"


@pytest.fixture
def client_admin(monkeypatch):
    pool = FakeMemPool()
    from app.routers.admin import memories as mem_router

    async def _pool():
        return pool

    monkeypatch.setattr(mem_router, "get_core_pool", _pool)

    app.dependency_overrides[require_admin_role] = lambda: {
        "user_id": 1, "username": "admin", "role": "admin"
    }
    client = TestClient(app)
    yield client, pool
    app.dependency_overrides.clear()


def test_list_memories(client_admin):
    client, _ = client_admin
    resp = client.get("/admin/memories")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    assert data["items"][0]["branch_code"] in ("TST_01", "TST_02")


def test_list_memories_status_liar_ditolak(client_admin):
    client, _ = client_admin
    assert client.get("/admin/memories?status=rusak").status_code == 400


def test_delete_memory_sukses_dan_audit(client_admin):
    client, pool = client_admin
    resp = client.delete("/admin/memories/1")
    assert resp.status_code == 200
    assert "berhasil dihapus" in resp.json()["message"]
    assert all(r["id"] != 1 for r in pool.rows)
    assert len(pool.audits) == 1  # penghapusan tercatat di audit


def test_delete_memory_tidak_ada_404_dan_audit(client_admin):
    client, pool = client_admin
    assert client.delete("/admin/memories/999").status_code == 404
    assert len(pool.audits) == 1  # kegagalan pun tercatat


def test_pulihkan_stale_jadi_pending(client_admin):
    """Anti false-stale K1: stale -> pending (wajib konfirmasi ulang)."""
    client, pool = client_admin
    pool.rows.append({"id": 3, "branch_code": "TST_01",
                      "pertanyaan_ternormalisasi": "q?",
                      "sql": "SELECT 3", "status": "stale", "sumber": "vanna",
                      "times_used": 0, "updated_at": None})
    resp = client.post("/admin/memories/3/pulihkan")
    assert resp.status_code == 200
    assert resp.json()["status"] == "pending"


def test_pulihkan_bukan_stale_409(client_admin):
    client, _ = client_admin
    assert client.post("/admin/memories/1/pulihkan").status_code == 409


def test_pulihkan_tidak_ada_404(client_admin):
    client, _ = client_admin
    assert client.post("/admin/memories/999/pulihkan").status_code == 404


def test_memories_berada_di_belakang_guard_admin():
    """Endpoint wajib memakai require_admin_role (RBAC live dibuktikan 51/51
    + 2 endpoint baru di sweep QA Tahap 1)."""
    paths = set()
    for route in app.routes:
        path = getattr(route, "path", "")
        if path in ("/admin/memories", "/admin/memories/{memory_id}"):
            paths.add(path)
            dependant = getattr(route, "dependant", None)
            sub = getattr(dependant, "dependencies", []) if dependant else []
            calls = [getattr(d, "call", None) for d in sub]
            assert require_admin_role in calls, \
                f"{path} tidak memakai require_admin_role"
    assert paths == {"/admin/memories", "/admin/memories/{memory_id}"}


def test_save_vanna_memakai_status_pending():
    """Regresi QA2-01: jawaban Vanna baru WAJIB 'pending', bukan 'approved'."""
    src = (Path(__file__).parent.parent / "app" / "services"
           / "vanna_engine.py").read_text(encoding="utf-8")
    idx = src.find("INSERT INTO sql_memory")
    assert idx != -1, "query simpan memori hilang dari vanna_engine"
    blok = src[idx:idx + 600]
    assert "'pending'" in blok, "save Vanna harus status pending (QA2-01)"
    assert "'approved'" not in blok, "save Vanna dilarang auto-approved"


def test_admin_review_approve_verifikasi_ulang_dan_audit(client_admin, monkeypatch):
    client, pool = client_admin
    from app.routers.admin import memories as mem_router
    monkeypatch.setattr(
        mem_router, "_verifikasi_ulang_untuk_review",
        AsyncMock(return_value={"ok": True, "detail": {"explain": {}}}),
    )

    resp = client.post("/admin/memories/2/setujui")

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "approved"
    assert pool.rows[1]["status"] == "approved"
    assert any("memory-review-approve" in str(a) for a in pool.audits)


def test_admin_review_approve_gagal_verifier_tetap_pending(client_admin, monkeypatch):
    client, pool = client_admin
    from app.routers.admin import memories as mem_router
    monkeypatch.setattr(
        mem_router, "_verifikasi_ulang_untuk_review",
        AsyncMock(return_value={"ok": False, "gate": "whitelist",
                                "reason": "tabel tidak diizinkan"}),
    )

    resp = client.post("/admin/memories/2/setujui")

    assert resp.status_code == 422
    assert pool.rows[1]["status"] == "pending"
    assert any("memory-review-approve" in str(a) for a in pool.audits)


def test_admin_review_reject_pending_terminal_dan_audit(client_admin):
    client, pool = client_admin

    resp = client.post("/admin/memories/2/tolak")

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "rejected"
    assert pool.rows[1]["status"] == "rejected"
    assert any("memory-review-reject" in str(a) for a in pool.audits)


def test_admin_review_tidak_boleh_mengubah_status_non_pending(client_admin, monkeypatch):
    client, pool = client_admin
    from app.routers.admin import memories as mem_router
    verifier = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(mem_router, "_verifikasi_ulang_untuk_review", verifier)

    resp = client.post("/admin/memories/1/setujui")

    assert resp.status_code == 409
    verifier.assert_not_awaited()
    assert pool.rows[0]["status"] == "approved"


def test_admin_review_endpoints_memakai_guard_admin():
    expected = {
        ("/admin/memories/{memory_id}/setujui", "POST"),
        ("/admin/memories/{memory_id}/tolak", "POST"),
    }
    actual = set()
    for route in app.routes:
        key = (getattr(route, "path", ""), next(iter(getattr(route, "methods", set())), ""))
        if key in expected:
            actual.add(key)
            deps = getattr(getattr(route, "dependant", None), "dependencies", [])
            assert require_admin_role in [getattr(d, "call", None) for d in deps]
    assert actual == expected


@pytest.mark.anyio
async def test_verifikasi_review_hanya_menjalankan_explain(monkeypatch):
    from app.routers.admin import memories as mem_router

    class _Conn:
        def __init__(self):
            self.queries = []

        async def fetch(self, query):
            self.queries.append(query)
            return [("[{\"Plan\":{\"Total Cost\":1,\"Plan Rows\":1}}]",)]

    class _TenantPool:
        def __init__(self):
            self.conn = _Conn()
            self.released = []

        async def acquire(self):
            return self.conn

        async def release(self, conn):
            self.released.append(conn)

    tenant_pool = _TenantPool()

    async def _resolve(*_args):
        return {
            "branch_code": "TST_01",
            "schema_config_json": {"tables": {"t": {"columns": [{"name": "a"}]}}},
            "knowledge_base": {},
        }

    async def _kb(*_args):
        return {"tabel_dilarang": [], "tabel_diizinkan": [],
                "kolom_dikecualikan": []}

    class _Manager:
        async def get_pool(self, _tenant):
            return tenant_pool

    monkeypatch.setattr(mem_router, "resolve_tenant", _resolve)
    monkeypatch.setattr(mem_router, "muat_kb_gabungan", _kb)
    monkeypatch.setattr(mem_router, "get_tenant_pool_manager", lambda: _Manager())

    verdict = await mem_router._verifikasi_ulang_untuk_review(
        object(), "TST_01", "SELECT a FROM t")

    assert verdict["ok"] is True
    assert len(tenant_pool.conn.queries) == 1
    assert tenant_pool.conn.queries[0].startswith("EXPLAIN (FORMAT JSON) SELECT")
    assert tenant_pool.released == [tenant_pool.conn]
