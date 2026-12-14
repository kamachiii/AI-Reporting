"""Error-center normalization, best-effort persistence, and admin API tests."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.security import require_platform_admin
from app.services.admin_error_incidents import incident_fields, record_admin_error_incident
from app.services.chat_pipeline import tulis_audit


class IncidentPool:
    def __init__(self):
        self.execute = AsyncMock(return_value="INSERT 0 1")
        self.fetchval = AsyncMock(return_value=73)


@pytest.mark.parametrize("status,metadata", [
    ("success", {"category": "provider_error"}),
    ("rejected", {"category": "sql_error"}),
    ("error", {"failure": {"code": "partial_result"}}),
    ("failed", {"trace": {"failure": {"code": "partial_result"}}}),
])
def test_non_errors_and_partial_results_are_not_incidents(status, metadata):
    assert incident_fields(status=status, ai_json_filter=metadata,
                           branch_code="BR_01") is None


def test_incident_fingerprint_is_stable_and_groups_by_scope():
    event = {"category": "role_scope_configuration", "role": "sales_manager",
             "reason_code": "permission_row_missing"}
    first = incident_fields(status="error", ai_json_filter=event,
                            branch_code="BR_01")
    again = incident_fields(status="failed", ai_json_filter=event,
                            branch_code="BR_01")
    other_branch = incident_fields(status="error", ai_json_filter=event,
                                   branch_code="BR_02")
    assert first["fingerprint"] == again["fingerprint"]
    assert first["fingerprint"] != other_branch["fingerprint"]
    assert first["summary"] == "Verifikasi izin role gagal."
    assert first["reason_code"] == "permission_row_missing"


def test_shared_database_scope_incident_has_admin_safe_summary():
    fields = incident_fields(
        status="error",
        ai_json_filter={"category": "row_scope_configuration",
                        "reason_code": "shared_connection_without_verified_row_scope"},
        branch_code="BR_01")
    assert fields["category"] == "row_scope_configuration"
    assert fields["summary"] == "Isolasi data cabang belum dapat diverifikasi."


def test_sensitive_error_text_is_not_copied_into_incident_fields():
    secret = "password=never-store SELECT * FROM private_table"
    fields = incident_fields(
        status="error",
        ai_json_filter={"category": "provider_error", "role": "sales_manager",
                        "error": secret, "prompt": secret, "sql": secret},
        branch_code="BR_01")
    assert secret not in repr(fields)
    assert fields["summary"] == "Permintaan ke penyedia AI gagal."


@pytest.mark.anyio
async def test_tulis_audit_stores_failure_and_incident_with_atomic_audit_id():
    pool = IncidentPool()
    await tulis_audit(
        pool, user_id=2, branch_code="BR_01", prompt_text="[verifikasi scope role]",
        ai_json_filter={"category": "role_scope_configuration", "role": "sales_manager",
                        "reason_code": "permission_row_missing"},
        generated_sql=None, execution_time_ms=None, status="error",
        error_message="permission_row_missing")
    pool.fetchval.assert_awaited_once()
    assert "RETURNING id" in pool.fetchval.await_args.args[0]
    pool.execute.assert_awaited_once()
    query, *values = pool.execute.await_args.args
    assert "INSERT INTO admin_error_incidents" in query
    assert values[0] == incident_fields(
        status="error", ai_json_filter={"category": "role_scope_configuration",
                                         "role": "sales_manager",
                                         "reason_code": "permission_row_missing"},
        branch_code="BR_01")["fingerprint"]
    assert "password" not in repr(values)


@pytest.mark.anyio
async def test_tulis_audit_atomic_path_still_records_incident():
    """Kegagalan pipeline Vanna menulis audit dengan atomic_id=True.

    Tanpa ini, error "Jawaban belum terbentuk" hanya muncul di riwayat
    pertanyaan dan tidak pernah sampai ke Error & Alert.
    """
    pool = IncidentPool()
    result = await tulis_audit(
        pool, user_id=16, branch_code="TST_01", prompt_text="tampilkan piutang",
        ai_json_filter={"mode": "vanna_sdk", "category": "generation_error",
                        "exception_type": "VannaOutputError",
                        "failure": {"code": "generation_failure"}},
        generated_sql=None, execution_time_ms=153592, status="error",
        error_message="VannaOutputError: AI belum mengirim argumen tool yang valid.",
        atomic_id=True)
    assert result == 73
    pool.fetchval.assert_awaited_once()
    pool.execute.assert_awaited_once()
    query, *values = pool.execute.await_args.args
    assert "INSERT INTO admin_error_incidents" in query
    assert values[1] == "generation_error"


@pytest.mark.anyio
async def test_incident_storage_failure_does_not_fail_chat_audit(caplog):
    pool = IncidentPool()
    pool.execute.side_effect = RuntimeError("table unavailable")
    audit_insert = AsyncMock(return_value=73)
    pool.fetchval = audit_insert
    result = await tulis_audit(
        pool, user_id=2, branch_code="BR_01", prompt_text="safe",
        ai_json_filter={"category": "provider_error"}, generated_sql=None,
        execution_time_ms=None, status="error", error_message="raw provider detail")
    assert result == 73
    assert "Insiden admin gagal disimpan" in caplog.text


class ApiPool:
    def __init__(self):
        self.fetchrow = AsyncMock(return_value={
            "id": 8, "status": "resolved", "category": "role_scope_configuration",
            "branch_code": "BR_01", "role": "sales_manager", "last_audit_id": 30,
        })
        self.fetchval = AsyncMock(return_value=1)
        self.fetch = AsyncMock(return_value=[{
            "id": 8, "category": "role_scope_configuration", "code": "unknown",
            "cause_type": "unknown", "reason_code": "permission_row_missing",
            "branch_code": "BR_01", "role": "sales_manager",
            "summary": "Verifikasi izin role gagal.",
            "first_seen_at": datetime(2026, 11, 4, tzinfo=timezone.utc),
            "last_seen_at": datetime(2026, 11, 4, tzinfo=timezone.utc),
            "occurrence_count": 2, "status": "open", "last_audit_id": 30,
        }])
        self.execute = AsyncMock(return_value="INSERT 0 1")


def test_error_api_requires_admin_dependency():
    app.dependency_overrides.pop(require_platform_admin, None)
    client = TestClient(app)
    response = client.get("/admin/errors/summary")
    assert response.status_code == 403


def test_admin_can_list_incidents_and_update_status(monkeypatch):
    pool = ApiPool()
    app.dependency_overrides[require_platform_admin] = lambda: {"role": "admin", "user_id": 5}
    try:
        audit = AsyncMock()
        with patch("app.routers.admin.errors.get_core_pool", AsyncMock(return_value=pool)), \
             patch("app.routers.admin.errors.tulis_audit", audit):
            client = TestClient(app)
            pool.fetchrow.return_value = {
                "open_count": 1, "latest_id": 8, "latest_count": 2,
                "latest_seen_at": datetime(2026, 11, 4, tzinfo=timezone.utc),
            }
            summary = client.get("/admin/errors/summary")
            assert summary.status_code == 200
            assert summary.json()["open_count"] == 1
            assert summary.json()["latest_activity"]["occurrence_count"] == 2

            result = client.get("/admin/errors?status=open")
            assert result.status_code == 200
            assert result.json()["total"] == 1
            assert result.json()["data"][0]["summary"] == "Verifikasi izin role gagal."
            pool.fetchrow.return_value = {
                "id": 8, "status": "resolved", "category": "role_scope_configuration",
                "branch_code": "BR_01", "role": "sales_manager", "last_audit_id": 30,
            }
            updated = client.patch("/admin/errors/8/status", json={"status": "resolved"})
            assert updated.status_code == 200
            assert updated.json()["status"] == "resolved"
            assert pool.fetchrow.await_args.args[1:] == (8, "resolved", 5)
            audit.assert_awaited_once()
            assert client.patch("/admin/errors/8/status", json={"status": "invalid"}).status_code == 422
    finally:
        app.dependency_overrides.pop(require_platform_admin, None)
