"""Kebijakan retry tab fanout: hanya kegagalan generasi tanpa SQL."""
from app.services.vanna_engine import _tab_perlu_diulang


def test_generation_failure_without_sql_is_retried():
    assert _tab_perlu_diulang({
        "status": "ERROR", "jumlah_sql_dieksekusi": 0,
        "failure": {"code": "generation_failure", "cause": "invalid_tool_arguments"},
    })


def test_generation_failure_without_cause_is_retried():
    assert _tab_perlu_diulang({
        "status": "PARTIAL", "jumlah_sql_dieksekusi": 0,
        "failure": {"code": "generation_failure"},
    })


def test_retry_is_skipped_once_sql_was_executed():
    assert not _tab_perlu_diulang({
        "status": "ERROR", "jumlah_sql_dieksekusi": 1,
        "failure": {"code": "generation_failure", "cause": "invalid_tool_arguments"},
    })


def test_role_scope_and_verifier_rejections_are_not_retried():
    assert not _tab_perlu_diulang({
        "status": "ERROR", "jumlah_sql_dieksekusi": 0,
        "failure": {"code": "access_denied", "cause": "outside_permissions"},
    })
    assert not _tab_perlu_diulang({
        "status": "ERROR", "jumlah_sql_dieksekusi": 0,
        "failure": {"code": "query_check_failed"},
    })


def test_provider_failure_after_sql_is_retried():
    assert _tab_perlu_diulang({
        "status": "PARTIAL", "jumlah_sql_dieksekusi": 1,
        "answer_completion": {"origin": "current_request", "data_available": True,
                              "answer_complete": False, "narrative_complete": False,
                              "cleanup_completed": True,
                              "reason": "provider_failure_after_sql"},
    })


def test_single_path_helper_only_retries_before_sql():
    from app.services.vanna_engine import _kegagalan_generasi_tanpa_sql
    assert _kegagalan_generasi_tanpa_sql({
        "status": "ERROR", "jumlah_sql_dieksekusi": 0,
        "failure": {"code": "generation_failure", "cause": "invalid_tool_arguments"}})
    assert not _kegagalan_generasi_tanpa_sql({
        "status": "ERROR", "jumlah_sql_dieksekusi": 2,
        "failure": {"code": "generation_failure"}})
    assert not _kegagalan_generasi_tanpa_sql({
        "status": "PARTIAL", "jumlah_sql_dieksekusi": 1,
        "answer_completion": {"origin": "current_request", "data_available": True,
                              "answer_complete": False, "narrative_complete": False,
                              "cleanup_completed": True,
                              "reason": "provider_failure_after_sql"}})
    assert not _kegagalan_generasi_tanpa_sql({
        "status": "ERROR", "jumlah_sql_dieksekusi": 0,
        "failure": {"code": "access_denied"}})


def test_unknown_shape_is_not_retried():
    assert not _tab_perlu_diulang(None)
    assert not _tab_perlu_diulang({"status": "OK", "jumlah_sql_dieksekusi": 1})
