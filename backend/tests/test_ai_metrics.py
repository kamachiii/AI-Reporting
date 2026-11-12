"""Test unit & integrasi untuk router admin ai_metrics (Overview, Timeline, Branch Usage, Update Quota)."""
from datetime import date, datetime
from decimal import Decimal
from app.services.ai_usage import LOCAL_ZONE
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient

from app.main import app
from app.core.security import require_admin_role
import pytest

pytestmark = pytest.mark.usefixtures('mock_admin_audit_pool')


def test_get_ai_metrics_overview():
    """Memastikan endpoint /admin/ai-metrics/overview mengembalikan agregasi dan estimasi token yang akurat."""
    app.dependency_overrides[require_admin_role] = lambda: {"role": "admin", "sub": "admin"}
    mock_pool = MagicMock()
    _audit_ringkas = {
        "total_queries": 20,
        "total_success": 18,
        "total_error": 1,
        "total_rejected": 1,
        "memory_hits": 6,
        "today_total": 10,
        "today_success": 9,
        "avg_latency_ms": 142.5,
        "reported_tokens": 7700, "fallback_tokens": 100, "unknown_calls": 1,
    }
    mock_pool.fetchrow = AsyncMock(side_effect=[
        _audit_ringkas,        # agregasi audit utama
        _audit_ringkas,        # baris metrik token (ai_usage_calls)
        # agregat kesehatan ringkasan (7 hari)
        {"total": 10, "accepted": 8, "rejected": 2},
        # agregat ulangan otomatis (7 hari)
        {"dicoba": 4, "berhasil": 3, "fanout_dicoba": 1},
    ])
    mock_pool.fetch = AsyncMock(return_value=[
        {"reason": "unsupported_numbers", "jumlah": 2},
        {"reason": "unsupported_money", "jumlah": 1},
    ])

    try:
        with patch("app.routers.admin.ai_metrics.get_core_pool", AsyncMock(return_value=mock_pool)):
            client = TestClient(app)
            res = client.get("/admin/ai-metrics/overview")
            assert res.status_code == 200
            data = res.json()

            assert data["total_queries"] == 20
            assert data["total_success"] == 18
            assert data["memory_hits"] == 6
            # llm_queries = 18 - 6 = 12
            assert data["llm_queries"] == 12
            # Reported 7700 + fallback 100, independent of query count
            assert data["tokens_estimated"] == 7800
            # Historical memory savings were not measured
            assert data["tokens_saved"] == 0
            assert data["reported_tokens"] == 7700
            assert data["fallback_tokens"] == 100
            # success_rate = (18 / 20) * 100 = 90.0%
            assert data["success_rate"] == 90.0
            assert data["avg_latency_ms"] == 142.5
            assert "AT TIME ZONE 'Asia/Jakarta'" in mock_pool.fetchrow.call_args_list[0].args[0]
            # Kesehatan penjaga ringkasan: diterima/ditolak + alasan teratas.
            assert data["summary_validation"] == {
                "window_days": 7, "total": 10, "accepted": 8, "rejected": 2,
                "accept_rate": 80.0,
                "top_rejection_reasons": [
                    {"reason": "unsupported_numbers", "count": 2},
                    {"reason": "unsupported_money", "count": 1}]}
            # Ulangan otomatis: 4 dicoba, 3 menyelamatkan permintaan.
            assert data["guard_retries"] == {
                "window_days": 7, "attempted": 4, "recovered": 3,
                "recovery_rate": 75.0, "fanout_queries_with_tab_retry": 1}
    finally:
        app.dependency_overrides.pop(require_admin_role, None)


def test_get_ai_metrics_timeline():
    """Memastikan endpoint /admin/ai-metrics/timeline mengembalikan deret waktu lengkap 7 hari."""
    app.dependency_overrides[require_admin_role] = lambda: {"role": "admin", "sub": "admin"}
    today = datetime.now(LOCAL_ZONE).date()
    mock_pool = MagicMock()
    mock_pool.fetch = AsyncMock(return_value=[
        {
            "query_date": today,
            "total_queries": 5,
            "success_queries": 4,
            "memory_hits": 2,
            "llm_queries": 2,
            "reported_tokens": 1200, "fallback_tokens": 100,
        }
    ])

    try:
        with patch("app.routers.admin.ai_metrics.get_core_pool", AsyncMock(return_value=mock_pool)):
            client = TestClient(app)
            res = client.get("/admin/ai-metrics/timeline?days=7")
            assert res.status_code == 200
            data = res.json()
            assert data["days"] == 7
            assert "GROUP BY (created_at AT TIME ZONE 'Asia/Jakarta')::date" in mock_pool.fetch.call_args_list[0].args[0]
            assert len(data["timeline"]) == 7

            today_entry = next((e for e in data["timeline"] if e["date"] == today.isoformat()), None)
            assert today_entry is not None
            assert today_entry["total_queries"] == 5
            assert today_entry["success_queries"] == 4
            assert today_entry["memory_hits"] == 2
            assert today_entry["estimated_tokens"] == 1300  # provider + explicit fallback
            assert today_entry["saved_tokens"] == 0      # no fabricated savings
    finally:
        app.dependency_overrides.pop(require_admin_role, None)


def test_get_branch_usage():
    """Memastikan endpoint /admin/ai-metrics/branch-usage menghitung kuota dan status cabang dengan benar."""
    app.dependency_overrides[require_admin_role] = lambda: {"role": "admin", "sub": "admin"}
    mock_pool = MagicMock()
    mock_pool.fetch = AsyncMock(return_value=[
        {
            "branch_code": "TST_01",
            "branch_name": "Cabang Test 01",
            "company_name": "PT Maju Mobil",
            "daily_token_quota": 50000,
            "daily_cost_quota_usd": "0.05",
            "today_cost_usd": "0.045",
            "usd_unknown_calls": 0,
            "is_active": True,
            "today_llm_queries": 10,
            "reported_tokens": 4800, "fallback_tokens": 200,
            "today_total_queries": 15,
            "all_time_queries": 120,
            "last_active_at": datetime(2026, 9, 5, 14, 30),
        },
        {
            "branch_code": "JKT_01",
            "branch_name": "Cabang Jakarta Pusat",
            "company_name": "PT Aleza Motor",
            "daily_token_quota": 10000,
            "is_active": True,
            "reported_tokens": 11000, "fallback_tokens": 0,
            "today_llm_queries": 22,  # measured 11.000 (exceeded)
            "today_total_queries": 25,
            "all_time_queries": 300,
            "last_active_at": datetime(2026, 9, 5, 15, 0),
        }
    ])

    try:
        with patch("app.routers.admin.ai_metrics.get_core_pool", AsyncMock(return_value=mock_pool)):
            client = TestClient(app)
            res = client.get("/admin/ai-metrics/branch-usage")
            assert res.status_code == 200
            data = res.json()
            assert len(data["branches"]) == 2

            tst = data["branches"][0]
            assert tst["branch_code"] == "TST_01"
            assert tst["today_tokens_used"] == 5000  # actual usage + fallback
            assert tst["token_quota_percentage"] == 10.0
            assert tst["usd_quota_percentage"] == 90.0
            assert tst["quota_percentage"] == 90.0
            assert tst["status"] == "critical"

            jkt = data["branches"][1]
            assert jkt["branch_code"] == "JKT_01"
            assert jkt["today_tokens_used"] == 11000
            assert jkt["quota_percentage"] == 110.0
            assert jkt["status"] == "exceeded"
    finally:
        app.dependency_overrides.pop(require_admin_role, None)


def test_update_branch_quota_success():
    """Memastikan kuota token cabang dapat diperbarui oleh admin."""
    app.dependency_overrides[require_admin_role] = lambda: {"role": "admin", "username": "superadmin"}
    mock_pool = MagicMock()
    mock_pool.fetchrow = AsyncMock(return_value={"branch_code": "TST_01"})
    mock_pool.execute = AsyncMock(return_value=None)

    try:
        with patch("app.routers.admin.ai_metrics.get_core_pool", AsyncMock(return_value=mock_pool)):
            client = TestClient(app)
            res = client.patch("/admin/ai-metrics/branch-quota/TST_01", json={"daily_token_quota": 100000, "daily_cost_quota_usd": "2.50"})
            assert res.status_code == 200
            data = res.json()
            assert data["success"] is True
            assert data["daily_token_quota"] == 100000
            assert data["daily_cost_quota_usd"] == "2.50"
            assert "berhasil diperbarui" in data["message"]
            assert mock_pool.execute.call_args.args[1:5] == (True, 100000, True, Decimal('2.50'))

            mock_pool.execute.assert_called_once()
    finally:
        app.dependency_overrides.pop(require_admin_role, None)


def test_update_usd_quota_without_changing_token_limit():
    app.dependency_overrides[require_admin_role] = lambda: {"role": "admin", "username": "superadmin"}
    mock_pool = MagicMock()
    mock_pool.fetchrow = AsyncMock(return_value={"branch_code": "TST_01"})
    mock_pool.execute = AsyncMock(return_value=None)

    try:
        with patch("app.routers.admin.ai_metrics.get_core_pool", AsyncMock(return_value=mock_pool)):
            response = TestClient(app).patch(
                "/admin/ai-metrics/branch-quota/TST_01",
                json={"daily_cost_quota_usd": "4.25"},
            )
        assert response.status_code == 200
        assert response.json()["daily_cost_quota_usd"] == "4.25"
        assert "daily_token_quota" not in response.json()
        assert mock_pool.execute.call_args.args[1:5] == (False, None, True, Decimal("4.25"))
    finally:
        app.dependency_overrides.pop(require_admin_role, None)


def test_update_branch_quota_not_found():
    """Memastikan update kuota cabang yang tidak terdaftar menghasilkan 404."""
    app.dependency_overrides[require_admin_role] = lambda: {"role": "admin", "username": "superadmin"}
    mock_pool = MagicMock()
    mock_pool.fetchrow = AsyncMock(return_value=None)

    try:
        with patch("app.routers.admin.ai_metrics.get_core_pool", AsyncMock(return_value=mock_pool)):
            client = TestClient(app)
            res = client.patch("/admin/ai-metrics/branch-quota/CABANG_GHAIB", json={"daily_token_quota": 20000})
            assert res.status_code == 404
            assert "tidak ditemukan" in res.json()["detail"]
    finally:
        app.dependency_overrides.pop(require_admin_role, None)


def test_update_branch_quota_validation_error():
    """Memastikan kuota di luar rentang integer PostgreSQL ditolak."""
    app.dependency_overrides[require_admin_role] = lambda: {"role": "admin", "username": "superadmin"}

    try:
        client = TestClient(app)
        # Kurang dari 1000
        res = client.patch("/admin/ai-metrics/branch-quota/TST_01", json={"daily_token_quota": 500})
        assert res.status_code == 422

        # Lebih dari batas signed INTEGER PostgreSQL
        res2 = client.patch("/admin/ai-metrics/branch-quota/TST_01", json={"daily_token_quota": 2147483648})
        assert res2.status_code == 422
        from app.routers.admin.ai_metrics import UpdateQuotaRequest
        maximum = UpdateQuotaRequest(daily_token_quota=2147483647)
        assert maximum.daily_token_quota == 2147483647
        assert client.patch("/admin/ai-metrics/branch-quota/TST_01", json={"daily_cost_quota_usd": 0}).status_code == 422
        assert client.patch("/admin/ai-metrics/branch-quota/TST_01", json={"daily_cost_quota_usd": "1.250000001"}).status_code == 422
        disabled = UpdateQuotaRequest(daily_token_quota=None, daily_cost_quota_usd=None)
        assert disabled.daily_token_quota is None and disabled.daily_cost_quota_usd is None
    finally:
        app.dependency_overrides.pop(require_admin_role, None)
