"""Current SQL evidence and answer completion are separate lifecycle states.

This never replays SQL, examines business meaning, or reads conversation memory.
An available result remains an incomplete answer when its provider turn failed.
"""

INCOMPLETE_ANSWER_NOTICE = (
    'Data berhasil diambil, tetapi AI gagal menyelesaikan jawaban. '
    'Hasil utama dari permintaan ini ditampilkan; jawaban belum selesai.'
)


def current_result_after_provider_failure(identity, attempts, executions):
    if (not isinstance(identity, dict) or identity.get('code') != 'provider_failure'
            or identity.get('stage') != 'provider' or not attempts or not executions):
        return None
    if any(item.get('result_id') for item in executions):
        from app.services.agent_results import select_current_result
        result=select_current_result(attempts,executions)
        if result is None:return None
        last=next((item for item in attempts if item.get('attempt_id')==result.get('attempt_id')),None)
        if last is None:return None
    else:
        last, result = attempts[-1], executions[-1]
    sql = result.get('sql')
    if (last.get('ok') is not True or last.get('meta') or result.get('meta')
            or not sql or last.get('executed_sql') != sql
            or sql not in {last.get('sql'), last.get('sql_final_verifier'), last.get('limit_dipaksa')}
            or result.get('tool') != 'run_sql' or result.get('tool_succeeded') is not True
            or result.get('cleanup_completed') is not True):
        return None
    return {'origin': 'current_request', 'data_available': True, 'answer_complete': False,
            'narrative_complete': False, 'reason': 'provider_failure_after_sql', 'cleanup_completed': True}


def incomplete_current_data(value):
    """An internal SDK marker, not a model declaration or client permission."""
    if not isinstance(value, dict):
        return False
    marker = value.get('answer_completion')
    return (isinstance(marker, dict) and marker.get('origin') == 'current_request'
            and marker.get('data_available') is True and marker.get('answer_complete') is False
            and marker.get('narrative_complete') is False and marker.get('cleanup_completed') is True
            and marker.get('reason') == 'provider_failure_after_sql')


def audit_report_notice(metadata):
    if not isinstance(metadata,dict):return None
    tabs=metadata.get('tab_answer_completion')
    markers=tabs.values() if isinstance(tabs,dict) else []
    if incomplete_current_data(metadata) or any(incomplete_current_data({'answer_completion':marker}) for marker in markers):
        return INCOMPLETE_ANSWER_NOTICE
    from app.services.query_failure import public_failure
    identity=public_failure(metadata.get('failure'))
    return identity['safe_reason'] if identity and identity['code']=='partial_result' else None
