"""Test Chat API (F3) — endpoint /chat/query + /chat/history tanpa DB nyata
dan tanpa LLM nyata.

Strategi:
- `require_user_role` di-override lewat app.dependency_overrides (guard role
  diuji terpisah pada TestGuardUserRole dengan token JWT nyata).
- `get_core_pool` & `get_tenant_pool_manager` pada modul router di-patch ke
  fake (pool core in-memory + fake pool tenant).
- `plan_query` pada modul chat_pipeline di-patch (fake planner; planner sendiri
  diuji di test_query_planner.py) — EXPLAIN verifier tetap jalan lewat fake
  koneksi sehingga "verifier tetap jalan" bisa dibuktikan dari catatan fetch.
"""
import asyncio
import copy
import json
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

import pytest
from conftest import SCHEMA_CONFIG_DEALER
from fastapi.testclient import TestClient
import jwt

from app.core.config import settings
from app.core.security import encrypt_credential, require_user_role
from app.services.chat_pipeline import (
    _siapkan_skema_efektif,
    normalisasi_pertanyaan,
)
from app.services.knowledge_base import validate_kb
from app.services.query_planner import build_user_prompt
from app.services.sql_composer import compose_sql

PAYLOAD_USER = {"user_id": 7, "username": "user_jkt", "role": "user",
                "allowed_branches": ["JKT_01"]}

RENCANA = {
    "tables": ["penjualan"],
    "columns": [{"agg": "SUM", "column": "penjualan.harga_deal",
                 "alias": "omzet"}],
    "time_range": {"field": "penjualan.tanggal", "preset": "this_month"},
}
NOW_TETAP = datetime(2026, 9, 1, 10, 0)


def _skema_besar(jumlah_pengisi: int = 200) -> dict:
    """Skema dealer + tabel pengisi sampai melewati ambang gagal-cepat (150)."""
    skema = copy.deepcopy(SCHEMA_CONFIG_DEALER)
    for i in range(jumlah_pengisi):
        skema["tables"][f"tabel_pengisi_{i}"] = {
            "columns": [{"name": "id", "type": "integer",
                         "nullable": True, "default": None}],
            "primary_key": ["id"], "foreign_keys": [], "sample_rows": [],
        }
    return skema


# ===========================================================================
# Fake infrastruktur
# ===========================================================================
class FakeTenantConn:
    """Koneksi tenant palsu — catat semua panggilan, EXPLAIN selalu murah."""

    def __init__(
        self,
        hasil: list[tuple[Any, ...]] | None = None,
        explain_error: Exception | None = None,
        kolom: tuple[str, ...] = ("omzet",),
    ):
        self.hasil = hasil or []
        self.explain_error = explain_error
        self.kolom = kolom
        self.catatan = []

    async def fetch(self, sql, *args):
        self.catatan.append(("fetch", sql))
        if self.explain_error is not None:
            raise self.explain_error
        plan = [{"Plan": {"Total Cost": 12.0, "Plan Rows": 3}}]
        return [(json.dumps(plan),)]

    async def execute(self, sql):
        self.catatan.append(("execute", sql))

    def transaction(self, readonly=False):
        self.catatan.append(("transaction", {"readonly": readonly}))
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def prepare(self, sql):
        self.catatan.append(("prepare", sql))

        class _Stmt:
            def __init__(self, kolom: tuple[str, ...]):
                self._kolom = kolom

            def get_attributes(self):
                class _A:
                    def __init__(self, name: str):
                        self.name = name

                return [_A(k) for k in self._kolom]

        return _Stmt(self.kolom)

    def cursor(self, sql, *args):
        self.catatan.append(("cursor", sql, args))
        fake = self

        class _AwaitableCursor:
            def __await__(self):
                if False:
                    yield
                return self

            async def fetch(self, n):
                return fake.hasil[:n]
        return _AwaitableCursor()


class FakeTenantPool:
    def __init__(self, conn):
        self.conn = conn

    async def acquire(self):
        return self.conn

    async def release(self, conn):
        pass


class FakeTenantPoolManager:
    def __init__(self, conn):
        self.conn = conn
        self.dipanggil = 0

    async def get_pool(self, db_conn_row):
        self.dipanggil += 1
        return FakeTenantPool(self.conn)


class FakeCorePool:
    """Pool DB core in-memory: tabel yang dipakai chat_pipeline + router."""

    def __init__(self):
        self.tenant = None          # baris join tenants+db_connections
        self.ai_configs = []
        self.sql_memory = []
        self.conversations = []
        self.messages = []
        self.audit_logs = []
        self.next_id = 100

    # -- tenants + db_connections -----------------------------------------
    def seed_tenant(self):
        self.tenant = {
            "tenant_id": 3, "branch_code": "JKT_01",
            "schema_config_json": json.dumps(SCHEMA_CONFIG_DEALER),
            "knowledge_base": None, "tenant_aktif": True,
            "branch_aktif": True, "company_aktif": True,
            "db_connection_id": 9, "db_host": "localhost", "db_port": 5433,
            "db_name": "dealer_dummy", "db_username": "u_ro",
            "db_password": encrypt_credential("p"), "koneksi_aktif": True,
        }

    # -- asyncpg-like API ---------------------------------------------------
    async def fetchrow(self, sql, *args):
        if "FROM tenants WHERE branch_code=$1" in sql:
            if not self.tenant or self.tenant["branch_code"] != args[0]:
                return None
            return {
                "branch_code": self.tenant["branch_code"],
                "daily_token_quota": self.tenant.get("daily_token_quota"),
                "daily_cost_quota_usd": self.tenant.get("daily_cost_quota_usd"),
                "monthly_cost_quota_usd": None,
                "quota_period": "daily", "quota_reset_time": datetime.min.time(),
                "quota_timezone": "Asia/Jakarta", "quota_manual_reset_at": None,
                "subscription_starts_at": None, "subscription_ends_at": None,
                "subscription_grace_days": 0, "subscription_suspended": False,
            }
        if "FROM tenants t" in sql:
            return dict(self.tenant) if (
                self.tenant and self.tenant["branch_code"] == args[0]) else None
        if "FROM ai_configs" in sql:
            scope, target = args
            for row in self.ai_configs:
                if row["scope"] == scope and row["target_id"] == target:
                    return dict(row)
            return None
        if "FROM sql_memory" in sql:
            if "WHERE id = $1 AND tenant_id = $2" in sql:
                # F4 ubah_status_memory: cari entri milik satu tenant
                memory_id, tenant_id = args
                for row in self.sql_memory:
                    if row["id"] == memory_id and row["tenant_id"] == tenant_id:
                        return row
                return None
            if "AND sql = $3" in sql:
                tenant_id, q_norm, sql_tersimpan = args
                for row in self.sql_memory:
                    if (row["tenant_id"] == tenant_id
                            and row["pertanyaan_ternormalisasi"] == q_norm
                            and row["sql"] == sql_tersimpan):
                        return row
                return None
            tenant_id, q_norm = args
            kandidat = [r for r in self.sql_memory
                        if r["tenant_id"] == tenant_id
                        and r["pertanyaan_ternormalisasi"] == q_norm
                        and r["status"] == "approved"]
            if not kandidat:
                return None
            return sorted(kandidat, key=lambda r: (-r["times_used"], r["id"]))[0]
        if "FROM conversations WHERE id = $1 AND user_id = $2" in sql:
            cid, uid = args
            for c in self.conversations:
                if c["id"] == cid and c["user_id"] == uid:
                    return dict(c)
            return None
        raise AssertionError(f"fetchrow tak dikenal: {sql[:90]}")

    async def fetchval(self, sql, *args):
        if "user_company_role_settings" in sql:
            return None
        if "FROM tenants WHERE branch_code" in sql:
            # F4 ubah_status_memory: pemetaan branch -> tenant_id
            return self.tenant["tenant_id"] if (
                self.tenant and self.tenant["branch_code"] == args[0]) else None
        if "SELECT id FROM conversations" in sql:
            if len(args) == 3:
                cid, user_id, branch_code = args
                cocok = [c for c in self.conversations
                         if c["id"] == cid and c["user_id"] == user_id and c["branch_code"] == branch_code]
                return cocok[0]["id"] if cocok else None
            user_id, branch_code = args
            cocok = [c for c in self.conversations
                     if c["user_id"] == user_id and c["branch_code"] == branch_code]
            return cocok[-1]["id"] if cocok else None
        if "INSERT INTO conversations" in sql:
            self.next_id += 1
            self.conversations.append({
                "id": self.next_id, "user_id": args[0],
                "branch_code": args[1], "title": args[2],
                "created_at": datetime.now(), "updated_at": datetime.now()})
            return self.next_id
        if "INSERT INTO sql_memory" in sql:
            tenant_id, q_norm, sql_txt, plan_json, sumber, fingerprint, \
                ringkasan, saran = args
            self.next_id += 1
            self.sql_memory.append({
                "id": self.next_id, "tenant_id": tenant_id,
                "pertanyaan_ternormalisasi": q_norm, "sql": sql_txt,
                "plan_json": plan_json, "status": "pending", "sumber": sumber,
                "times_used": 0, "last_used": None,
                "fingerprint_tabel": fingerprint,
                "ringkasan": ringkasan, "saran": saran})
            return self.next_id
        raise AssertionError(f"fetchval tak dikenal: {sql[:90]}")

    async def execute(self, sql, *args):
        if "UPDATE conversations SET updated_at" in sql:
            cid = args[0]
            for c in self.conversations:
                if c["id"] == cid:
                    c["updated_at"] = datetime.now()
            return "OK"
        if "DELETE FROM conversations WHERE id = $1" in sql:
            cid = args[0]
            self.conversations = [c for c in self.conversations if c["id"] != cid]
            self.messages = [m for m in self.messages if m["conversation_id"] != cid]
            return "OK"
        if "DELETE FROM conversations WHERE user_id = $1 AND branch_code = $2" in sql:
            uid, bcode = args
            cids_to_del = {c["id"] for c in self.conversations if c["user_id"] == uid and c["branch_code"] == bcode}
            self.conversations = [c for c in self.conversations if c["id"] not in cids_to_del]
            self.messages = [m for m in self.messages if m["conversation_id"] not in cids_to_del]
            return "OK"
        if "UPDATE sql_memory" in sql:
            mid = args[-1]
            for row in self.sql_memory:
                if row["id"] == mid:
                    if "times_used = times_used + 1" in sql:
                        row["times_used"] += 1
                    elif "status = 'stale'" in sql:
                        row["status"] = "stale"
                    elif "SET status = $1" in sql:
                        # F4 ubah_status_memory: pending -> approved/rejected
                        row["status"] = args[0]
                    elif "SET plan_json" in sql:
                        row["plan_json"], row["sumber"], row["fingerprint_tabel"] = args[0], args[1], args[2]
                    elif "SET ringkasan" in sql:
                        # F2.5 self-heal ringkasan replay
                        row["ringkasan"], row["saran"] = args[0], args[1]
            return "OK"
        if "INSERT INTO audit_logs" in sql:
            self.audit_logs.append({
                "user_id": args[0], "branch_code": args[1],
                "prompt_text": args[2], "ai_json_filter": args[3],
                "generated_sql": args[4], "execution_time_ms": args[5],
                "status": args[6], "error_message": args[7]})
            return "OK"
        if "INSERT INTO messages" in sql:
            self.next_id += 1
            self.messages.append({
                "id": self.next_id, "conversation_id": args[0],
                "role": args[1], "content": args[2],
                "created_at": datetime(2026, 9, 1, 10, 0)})
            return "OK"
        raise AssertionError(f"execute tak dikenal: {sql[:90]}")

    async def fetch(self, sql, *args):
        if "FROM conversations c" in sql:
            uid, bcode = args
            convs = [c for c in self.conversations if c["user_id"] == uid and c["branch_code"] == bcode]
            res = []
            for c in convs:
                cnt = sum(1 for m in self.messages if m["conversation_id"] == c["id"])
                res.append({
                    "id": c["id"],
                    "title": c.get("title", "Percakapan Baru"),
                    "created_at": c.get("created_at", datetime.now()),
                    "updated_at": c.get("updated_at", datetime.now()),
                    "message_count": cnt
                })
            return res
        if "FROM global_knowledge_base" in sql:
            return []
        if "FROM sql_memory" in sql:
            if "WHERE tenant_id = $1 AND status = 'approved'" in sql:
                tenant_id = args[0]
                limit = args[1] if len(args) > 1 else 3
                approved = [
                    {
                        "pertanyaan_ternormalisasi": r["pertanyaan_ternormalisasi"],
                        "plan_json": r["plan_json"],
                        "sql": r["sql"],
                        "sumber": r.get("sumber", "tier1"),
                    }
                    for r in self.sql_memory
                    if r.get("tenant_id") == tenant_id and r.get("status") == "approved"
                ]
                return approved[:limit]
        if "FROM messages" in sql:
            conv_id = args[0]
            rows = [dict(m) for m in self.messages
                    if m["conversation_id"] == conv_id]
            if len(args)>1 and args[1] is not None:rows=[m for m in rows if m['id']<args[1]]
            return sorted(rows, key=lambda m: -m["id"])[:51 if 'LIMIT 51' in sql else 50]
        raise AssertionError(f"fetch tak dikenal: {sql[:90]}")

    def seed_memory(self, *, q_norm, sql, plan_json=None, status="approved",
                    times_used=0, tenant_id=3, ringkasan=None, saran=None):
        self.next_id += 1
        self.sql_memory.append({
            "id": self.next_id, "tenant_id": tenant_id,
            "pertanyaan_ternormalisasi": q_norm, "sql": sql,
            "plan_json": plan_json, "status": status, "sumber": "tier1",
            "times_used": times_used, "last_used": None,
            "fingerprint_tabel": "penjualan",
            "ringkasan": ringkasan, "saran": saran})
        return self.sql_memory[-1]

    def seed_config_global(self):
        self.ai_configs.append({
            "id": 5, "scope": "global", "target_id": "", "provider": "openai",
            "model": "gpt-test", "api_key": encrypt_credential("sk-test"),
            "temperature": 0.1, "api_type": "openai", "base_url": ""})


@dataclass
class Lingkungan:
    client: TestClient
    core: FakeCorePool
    conn: FakeTenantConn
    tpm: FakeTenantPoolManager
    planner_catatan: list[dict[str, Any]]
    chat_router: Any


# ===========================================================================
# Fixture lingkungan
# ===========================================================================
@pytest.fixture
def lingkungan(monkeypatch):
    from app.main import app
    from app.routers import chat as chat_router
    from app.services import chat_pipeline, vanna_engine

    fake_core = FakeCorePool()
    fake_core.seed_tenant()
    conn = FakeTenantConn(hasil=[(Decimal("850000000"),)])
    fake_tpm = FakeTenantPoolManager(conn)
    planner_catatan = []

    async def _pool():
        return fake_core

    monkeypatch.setattr(chat_router, "get_core_pool", _pool)
    monkeypatch.setattr(chat_router, "get_tenant_pool_manager",
                        lambda: fake_tpm)
    monkeypatch.setattr(chat_router, "_chat_calls", defaultdict(deque))

    # Test di kelas ini adalah test PIPELINE yang memang memeriksa isi SQL,
    # jadi visibilitas dibuka eksplisit untuk role uji. Perilaku masking
    # sendiri diuji tersendiri (test_raw_sql_disenor_untuk_role_user di bawah
    # + tests/test_security_hardening_high.py).
    monkeypatch.setattr(settings, "sql_visible_roles", "admin,user")

    monkeypatch.setitem(
        app.dependency_overrides, require_user_role, lambda: dict(PAYLOAD_USER))
    client = TestClient(app)

    yield Lingkungan(
        client=client,
        core=fake_core,
        conn=conn,
        tpm=fake_tpm,
        planner_catatan=planner_catatan,
        chat_router=chat_router,
    )


def _post(client, question="omzet bulan ini", branch="JKT_01", headers=None):
    return client.post("/chat/query", json={"question": question,
                                            "branch_code": branch},
                       headers=headers)


def chat_router_sql_marker():
    """Penanda sensor SQL dari router (satu sumber kebenaran, tidak hard-code)."""
    from app.routers.chat import SQL_DISEMBUNYIKAN
    return SQL_DISEMBUNYIKAN


class TestRateLimitDanHistory:
    def test_rate_limit_429(self, lingkungan):
        for _ in range(10):
            lingkungan.chat_router._chat_calls[7].append(time.monotonic())
        resp = _post(lingkungan.client)
        assert resp.status_code == 429
        assert "Terlalu banyak" in resp.json()["detail"]

    def test_rate_limit_reset_antar_test(self, lingkungan):
        # fixture memasang dict baru — dict kosong => lolos
        resp = _post(lingkungan.client)
        assert resp.status_code != 429

    def test_history_50_terakhir_urut_lama_ke_baru(self, lingkungan):
        lingkungan.core.next_id += 1
        conv = {"id": lingkungan.core.next_id, "user_id": 7,
                "branch_code": "JKT_01", "title": "t"}
        lingkungan.core.conversations.append(conv)
        for i in range(60):
            lingkungan.core.next_id += 1
            lingkungan.core.messages.append({
                "id": lingkungan.core.next_id,
                "conversation_id": conv["id"], "role": "user",
                "content": f"pesan-{i}",
                "created_at": datetime(2026, 9, 1, 10, i)})
        resp = lingkungan.client.get("/chat/history", params={"branch_code": "JKT_01"})
        assert resp.status_code == 200
        messages = resp.json()["messages"]
        assert len(messages) == 50
        # 60 pesan -> 50 terakhir = pesan-10 .. pesan-59, urut lama->baru
        assert messages[0]["content"] == "pesan-10"
        assert messages[-1]["content"] == "pesan-59"

    def test_history_kosong(self, lingkungan):
        resp = lingkungan.client.get("/chat/history", params={"branch_code": "JKT_01"})
        assert resp.status_code == 200
        assert resp.json() == {"conversation_id": None, "messages": []}

    def test_history_branch_luar_403(self, lingkungan):
        resp = lingkungan.client.get("/chat/history", params={"branch_code": "SBY_02"})
        assert resp.status_code == 403

    def test_list_dan_manage_conversations(self, lingkungan):
        # 1. Tambah dua conversation manual ke core pool mock
        now = datetime.now()
        c1 = {"id": 101, "user_id": 7, "branch_code": "JKT_01", "title": "Obrolan Unit", "created_at": now, "updated_at": now}
        c2 = {"id": 102, "user_id": 7, "branch_code": "JKT_01", "title": "Obrolan Servis", "created_at": now, "updated_at": now}
        lingkungan.core.conversations.extend([c1, c2])
        lingkungan.core.messages.append({"id": 201, "conversation_id": 101, "role": "user", "content": "tanya 1", "created_at": datetime.now()})
        lingkungan.core.messages.append({"id": 202, "conversation_id": 101, "role": "assistant", "content": "jawab 1", "created_at": datetime.now()})

        # 2. GET /chat/conversations
        resp = lingkungan.client.get("/chat/conversations", params={"branch_code": "JKT_01"})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        titles = [d["title"] for d in data]
        assert "Obrolan Unit" in titles
        assert "Obrolan Servis" in titles

        # 3. GET /chat/conversations/{id}
        resp_c1 = lingkungan.client.get("/chat/conversations/101")
        assert resp_c1.status_code == 200
        assert len(resp_c1.json()["messages"]) == 2

        # 4. DELETE /chat/conversations/{id}
        resp_del = lingkungan.client.delete("/chat/conversations/101")
        assert resp_del.status_code == 200
        assert resp_del.json()["ok"] is True

        # Cek sisa 1 conversation
        resp_after = lingkungan.client.get("/chat/conversations", params={"branch_code": "JKT_01"})
        assert len(resp_after.json()) == 1

        # 5. DELETE /chat/conversations (clear all)
        resp_clear = lingkungan.client.delete("/chat/conversations", params={"branch_code": "JKT_01"})
        assert resp_clear.status_code == 200
        resp_empty = lingkungan.client.get("/chat/conversations", params={"branch_code": "JKT_01"})
        assert len(resp_empty.json()) == 0


def test_conversation_pagination_returns_all_messages_once_and_preserves_ownership(lingkungan):
    now=datetime.now()
    lingkungan.core.conversations.append({'id':101,'user_id':7,'branch_code':'JKT_01','title':'Long history','created_at':now,'updated_at':now})
    lingkungan.core.messages.extend({'id':i,'conversation_id':101,'role':'user','content':f'Pesan {i}','created_at':now} for i in range(1,131))
    pages=[];before=None
    while True:
        r=lingkungan.client.get('/chat/conversations/101',params={'before_id':before} if before else {})
        assert r.status_code==200
        b=r.json();ids=[m['id'] for m in b['messages']]
        assert ids==sorted(ids) and len(ids)<=50
        pages=ids+pages
        if not b['has_more']:break
        before=b['next_before_id']
    assert pages==list(range(1,131))
    assert lingkungan.client.get('/chat/conversations/101',params={'before_id':0}).status_code==422
    lingkungan.core.conversations[0]['user_id']=8
    assert lingkungan.client.get('/chat/conversations/101').status_code==404


class TestGuardUserRole:
    """Guard langsung (tanpa override): admin DITOLAK, user lolos."""

    def _creds(self, role):
        token = jwt.encode(
            {"sub": "1", "user_id": 1, "username": "u", "role": role,
             "allowed_branches": ["JKT_01"]},
            settings.secret_key, algorithm=settings.algorithm)
        from fastapi.security.http import HTTPAuthorizationCredentials
        return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    class _FakePool:
        def __init__(self, role):
            self.role = role

        async def fetchrow(self, sql, *args):
            return {"role": self.role, "is_active": True}

        async def fetchval(self, sql, *args):
            return None

        async def fetch(self, sql, *args):
            return [{"code": "JKT_01"}]

    def _patch(self, monkeypatch, role):
        pool = self._FakePool(role)

        async def _pool():
            return pool
        monkeypatch.setattr("app.core.database.get_core_pool", _pool)

    def test_admin_ditolak_403(self, monkeypatch):
        self._patch(monkeypatch, "admin")
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc:
            asyncio.run(require_user_role(self._creds("admin")))
        assert exc.value.status_code == 403
        assert "company role" in exc.value.detail

    def test_user_lolos_mengembalikan_payload(self, monkeypatch):
        self._patch(monkeypatch, "user")
        payload = asyncio.run(require_user_role(self._creds("user")))
        assert payload["user_id"] == 1
        assert payload["allowed_branches"] == ["JKT_01"]

    def test_token_rusak_401(self, monkeypatch):
        from fastapi import HTTPException
        from fastapi.security.http import HTTPAuthorizationCredentials
        with pytest.raises(HTTPException) as exc:
            asyncio.run(require_user_role(HTTPAuthorizationCredentials(
                scheme="Bearer", credentials="token-rusak")))
        assert exc.value.status_code == 401
