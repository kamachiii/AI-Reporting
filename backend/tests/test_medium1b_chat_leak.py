"""Regresi MEDIUM-1b: 5 endpoint chat lain tak membocorkan exception internal.

Pola MEDIUM-1 (fix /chat/explain di commit 8fd7a6a) diperluas ke 5 lokasi yang
masih mengirim `f"...{e}"` ke `detail` respons:
1. /chat/query      — TenantPoolError   -> 503 (dulu "Database tenant tidak tersedia: {e}")
2. /chat/query      — PlanningError     -> 502 (dulu "Perencana AI gagal: {e}")
3. /chat/query      — SqlComposerError  -> 502 (dulu "Perencana AI gagal (compose): {e}")
4. /chat/export-excel — Exception       -> 500 (dulu "Gagal mengekspor laporan Excel: {e}")
5. /chat/query-stream (SSE) — TenantPoolError -> 503 (kembaran #1 di jalur stream)

Kontrak per lokasi: status code TIDAK berubah, detail jadi generik, pesan
rahasia TIDAK ada di respons, dan logger server (app.routers.chat) tetap
merekam pesan rahasia itu (caplog).
"""
import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.security import require_user_role
from app.main import app
from app.services.query_planner import PlanningError
from app.services.sql_composer import SqlComposerError
from app.services.tenant_pool import TenantPoolError

PESAN_POOL = "Database tenant tidak tersedia. Silakan coba lagi."
PESAN_PLAN = "Perencana AI gagal. Silakan coba lagi."
PESAN_COMPOSE = "Perencana AI gagal menyusun query. Silakan coba lagi."
PESAN_EXCEL = "Gagal mengekspor laporan Excel. Silakan coba lagi."

# user_id unik per test agar rate limit in-memory modul tidak saling memukul.
_uid = [981001]


@pytest.fixture
def client_user(monkeypatch):
    uid = _uid[0]
    _uid[0] += 1
    app.dependency_overrides[require_user_role] = lambda: {
        "user_id": uid, "username": "tester_medium1b", "role": "user",
        "allowed_branches": ["TST_01"],
    }
    # Pool core palsu; query user tidak lagi membaca chat_mode tenant.
    fake_pool = AsyncMock()
    fake_pool.fetchrow = AsyncMock(return_value=None)
    monkeypatch.setattr("app.routers.chat.get_core_pool",
                        AsyncMock(return_value=fake_pool))
    # Tenant pool manager diteruskan ke Agent Vanna.
    monkeypatch.setattr("app.routers.chat.get_tenant_pool_manager",
                        lambda: MagicMock())
    client = TestClient(app, raise_server_exceptions=False)
    yield client
    app.dependency_overrides.clear()


def _query(client, question="omzet bulan ini"):
    return client.post("/chat/query",
                       json={"branch_code": "TST_01", "question": question})


def test_query_tenant_pool_error_tidak_bocor(client_user, caplog):
    secret = "LEAK_PROBE_XYZ_query_pool"
    with caplog.at_level(logging.ERROR, logger="app.routers.chat"):
        with patch("app.services.vanna_engine.jalankan_mode_vanna",
                   AsyncMock(side_effect=TenantPoolError(secret))):
            resp = _query(client_user)

    assert resp.status_code == 503, resp.text[:300]
    assert secret not in resp.text
    assert resp.json()["detail"] == PESAN_POOL
    assert secret in caplog.text


def test_query_planning_error_tidak_bocor(client_user, caplog):
    secret = "LEAK_PROBE_XYZ_query_plan"
    with caplog.at_level(logging.ERROR, logger="app.routers.chat"):
        with patch("app.services.vanna_engine.jalankan_mode_vanna",
                   AsyncMock(side_effect=PlanningError(secret))):
            resp = _query(client_user)

    assert resp.status_code == 502, resp.text[:300]
    assert secret not in resp.text
    assert resp.json()["detail"] == PESAN_PLAN
    assert secret in caplog.text


def test_query_compose_error_tidak_bocor(client_user, caplog):
    secret = "LEAK_PROBE_XYZ_query_compose"
    with caplog.at_level(logging.ERROR, logger="app.routers.chat"):
        with patch("app.services.vanna_engine.jalankan_mode_vanna",
                   AsyncMock(side_effect=SqlComposerError(secret))):
            resp = _query(client_user)

    assert resp.status_code == 502, resp.text[:300]
    assert secret not in resp.text
    assert resp.json()["detail"] == PESAN_COMPOSE
    assert secret in caplog.text


def test_export_excel_error_tidak_bocor(client_user, caplog):
    secret = "LEAK_PROBE_XYZ_export_excel"
    with caplog.at_level(logging.ERROR, logger="app.routers.chat"):
        with patch("app.services.report_exporter.generate_excel_report",
                   MagicMock(side_effect=RuntimeError(secret))):
            resp = client_user.post("/chat/export-excel", json={
                "branch_code": "TST_01",
                "question": "Laporan Data Dealer",
                "rows": [{"omzet": 1}],
                "columns": ["omzet"],
            })

    assert resp.status_code == 500, resp.text[:300]
    assert secret not in resp.text
    assert resp.json()["detail"] == PESAN_EXCEL
    assert secret in caplog.text


def test_query_stream_tenant_pool_error_tidak_bocor(client_user, caplog):
    secret = "LEAK_PROBE_XYZ_stream_pool"
    with caplog.at_level(logging.ERROR, logger="app.routers.chat"):
        with patch("app.services.vanna_engine.jalankan_mode_vanna",
                   AsyncMock(side_effect=TenantPoolError(secret))):
            resp = client_user.post("/chat/query-stream", json={
                "branch_code": "TST_01", "question": "omzet bulan ini"})

    # SSE selalu HTTP 200; galat dikirim sebagai event {"jenis":"galat",...}.
    assert resp.status_code == 200, resp.text[:300]
    assert secret not in resp.text
    assert "Database tenant tidak tersedia" in resp.text
    assert '"status": 503' in resp.text or '"status":503' in resp.text
    assert secret in caplog.text
