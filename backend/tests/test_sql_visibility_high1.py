"""Regresi HIGH-1 — visibilitas raw SQL ditentukan ROLE, bukan User-Agent.

Konteks (audit 2026-09-21): masking raw SQL pada respons /chat/query memakai
UA-sniffing ("mozilla", Origin, Sec-Fetch-*). Akibatnya klien non-browser
(curl/Postman/script) menerima SQL utuh, sementara browser disensor —
kontrol keamanan SEMU yang juga tidak konsisten.

Fix: keputusan murni server-side berdasarkan ROLE (env SQL_VISIBLE_ROLES,
default "admin"). User-Agent tidak pernah dibaca lagi.
"""
import pytest
from fastapi.testclient import TestClient

import app.routers.chat as chat_router
from app.core.config import settings
from app.core.security import require_user_role
from app.main import app


# ===========================================================================
# Keputusan berbasis ROLE, bukan User-Agent
# ===========================================================================
@pytest.mark.parametrize("ua", [
    "curl/8.4.0",
    "python-urllib/3.12",
    "Mozilla/5.0 (Windows NT 10.0) Chrome/120.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux) Firefox/121.0",
    "PostmanRuntime/7.36.0",
    "",
])
def test_sql_user_tidak_pernah_melihat_raw_sql_apa_pun_ua_nya(ua):
    """Role 'user' -> SQL disensor, TIDAK TERGANTUNG User-Agent."""
    hasil = {"sql": "SELECT kode, nama FROM glbm_cabang", "rows": [["JKT_01", "Jakarta"]]}
    user = {"role": "user", "user_id": 5}
    out = chat_router._mask_sql_if_needed(hasil, user)
    assert out["sql"] == chat_router.SQL_DISEMBUNYIKAN, f"UA={ua!r} membocorkan SQL"
    # Data tetap tersedia — yang disensor hanya detail implementasi SQL.
    assert out["rows"] == [["JKT_01", "Jakarta"]]


def test_sql_admin_melihat_raw_sql():
    """Role admin (default SQL_VISIBLE_ROLES) -> raw SQL utuh."""
    sql = "SELECT kode, nama FROM glbm_cabang"
    out = chat_router._mask_sql_if_needed({"sql": sql}, {"role": "admin"})
    assert out["sql"] == sql


@pytest.mark.parametrize("role", ["user", "direksi", "sales_manager",
                                  "service_manager", "finance_manager",
                                  "accounting_manager", "admin_head", ""])
def test_sql_role_non_admin_disenor(role):
    """Semua role selain yang diizinkan (termasuk role bisnis) disensor."""
    out = chat_router._mask_sql_if_needed({"sql": "SELECT 1"}, {"role": role})
    assert out["sql"] == chat_router.SQL_DISEMBUNYIKAN


def test_sql_boleh_dilihat_hanya_role_terdaftar(monkeypatch):
    """SQL_VISIBLE_ROLES menentukan siapa yang boleh; sisanya ditolak."""
    monkeypatch.setattr(settings, "sql_visible_roles", "admin,admin_head")
    assert chat_router.sql_boleh_dilihat({"role": "admin"}) is True
    assert chat_router.sql_boleh_dilihat({"role": "admin_head"}) is True
    assert chat_router.sql_boleh_dilihat({"role": "user"}) is False
    # Fail-closed: konfigurasi kosong = tidak ada yang boleh.
    monkeypatch.setattr(settings, "sql_visible_roles", "")
    assert chat_router.sql_boleh_dilihat({"role": "admin"}) is False
    # User tanpa role tidak boleh.
    assert chat_router.sql_boleh_dilihat({}) is False
    assert chat_router.sql_boleh_dilihat(None) is False


def test_sql_tabs_juga_disenor():
    """Multi-tab (fanout) -> sql tiap tab ikut disensor."""
    hasil = {"sql": "SELECT 1", "tabs": [
        {"tab_name": "A", "sql": "SELECT a FROM t"},
        {"tab_name": "B", "sql": "SELECT b FROM t2"},
    ]}
    out = chat_router._mask_sql_if_needed(hasil, {"role": "user"})
    assert out["sql"] == chat_router.SQL_DISEMBUNYIKAN
    assert all(t["sql"] == chat_router.SQL_DISEMBUNYIKAN for t in out["tabs"])
    # Tab non-dict tidak boleh bikin error
    out2 = chat_router._mask_sql_if_needed({"tabs": ["bukan-dict"]}, {"role": "user"})
    assert out2["tabs"] == ["bukan-dict"]


def test_sql_marker_bukan_sql_valid():
    """Penanda sensor tidak boleh berbentuk SQL/komentar yang bisa disalahartikan."""
    assert not chat_router.SQL_DISEMBUNYIKAN.strip().startswith("--")
    assert "SELECT" not in chat_router.SQL_DISEMBUNYIKAN.upper()


def test_endpoint_query_role_user_menyensor_sql_untuk_curl(monkeypatch):
    """Bukti di level HTTP: curl (non-browser) TIDAK dapat raw SQL.

    Sebelum fix, request ini mengembalikan SQL utuh hanya karena UA-nya bukan
    browser.
    """
    client = TestClient(app)
    app.dependency_overrides[require_user_role] = lambda: {
        "user_id": 5, "username": "tester02", "role": "user",
        "allowed_branches": ["TST_01"]}

    async def _fake_proses(*a, **kw):
        return {"source": "tier1", "confidence": "B",
                "sql": "SELECT kode FROM glbm_cabang",
                "rows": [["JKT_01"]], "row_count": 1,
                "question": "daftar cabang"}

    monkeypatch.setattr(chat_router, "proses_pertanyaan", _fake_proses)

    async def _fake_core_pool():
        class P:
            async def fetchrow(self, *a, **kw):
                return {"chat_mode": "tier1", "chat_tier2": False}
        return P()

    monkeypatch.setattr(chat_router, "get_core_pool", _fake_core_pool)
    chat_router._chat_calls.clear()

    resp = client.post("/chat/query",
                       json={"branch_code": "TST_01", "question": "daftar cabang"},
                       headers={"User-Agent": "curl/8.4.0"})
    app.dependency_overrides.pop(require_user_role, None)

    assert resp.status_code == 200, resp.text
    assert resp.json()["sql"] == chat_router.SQL_DISEMBUNYIKAN, (
        "curl/UA non-browser masih menerima raw SQL (regresi HIGH-1)")


def test_endpoint_query_tanpa_header_ua_tetap_disenor(monkeypatch):
    """Tanpa header UA sama sekali pun raw SQL tidak bocor ke role user."""
    client = TestClient(app)
    app.dependency_overrides[require_user_role] = lambda: {
        "user_id": 6, "username": "x", "role": "user",
        "allowed_branches": ["TST_01"]}

    async def _fake_proses(*a, **kw):
        return {"source": "tier1", "sql": "SELECT 1", "rows": [], "row_count": 0}

    monkeypatch.setattr(chat_router, "proses_pertanyaan", _fake_proses)

    async def _fake_core_pool():
        class P:
            async def fetchrow(self, *a, **kw):
                return {"chat_mode": "tier1", "chat_tier2": False}
        return P()

    monkeypatch.setattr(chat_router, "get_core_pool", _fake_core_pool)
    chat_router._chat_calls.clear()

    resp = client.post("/chat/query",
                       json={"branch_code": "TST_01", "question": "x"})
    app.dependency_overrides.pop(require_user_role, None)
    assert resp.status_code == 200, resp.text
    assert resp.json()["sql"] == chat_router.SQL_DISEMBUNYIKAN
