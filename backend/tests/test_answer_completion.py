from copy import deepcopy
import pytest
from app.services.query_failure import failure


def evidence():
    sql='SELECT n FROM facts LIMIT 500'
    return failure('provider_failure','provider','provider',sql_executed=True),[
        {'ok':True,'sql':sql,'sql_final_verifier':sql,'executed_sql':sql,'meta':False}], [
        {'sql':sql,'kolom':['n'],'baris':[{'n':1}],'meta':False,'tool':'run_sql','tool_succeeded':True,'cleanup_completed':True}]


def test_partial_data_requires_current_run_sql_and_completed_cleanup():
    from app.services.answer_completion import current_result_after_provider_failure
    args=evidence()
    result=current_result_after_provider_failure(*args)
    assert result['data_available'] and not result['answer_complete']
    assert args==evidence()


@pytest.mark.parametrize('change',['later_rejection','later_metadata','diagnosis','cleanup','no_execution','sql_mismatch','wrong_failure'])
def test_old_candidate_or_diagnostic_is_never_promoted_to_current_answer(change):
    from app.services.answer_completion import current_result_after_provider_failure
    fault,attempts,executions=deepcopy(evidence())
    if change=='later_rejection':attempts.append({'ok':False,'sql':'SELECT forbidden FROM private'})
    elif change=='later_metadata':
        attempts.append({'ok':True,'sql':'SELECT table_name FROM information_schema.tables','meta':True})
    elif change=='diagnosis':executions[-1]['tool']='diagnose_previous_result'
    elif change=='cleanup':executions[-1]['cleanup_completed']=False
    elif change=='no_execution':executions=[]
    elif change=='sql_mismatch':attempts[-1]['executed_sql']='SELECT old FROM facts'
    elif change=='wrong_failure':fault=failure('cleanup_failed','cleanup','tenant_pool',sql_executed=True)
    assert current_result_after_provider_failure(fault,attempts,executions) is None


def test_export_notice_comes_from_recorded_completion_not_unknown_metadata():
    from app.services.answer_completion import audit_report_notice,INCOMPLETE_ANSWER_NOTICE,current_result_after_provider_failure
    marker=current_result_after_provider_failure(*evidence())
    assert audit_report_notice({'answer_completion':marker})==INCOMPLETE_ANSWER_NOTICE
    assert audit_report_notice({'tab_answer_completion':{'sales':marker}})==INCOMPLETE_ANSWER_NOTICE
    for legacy in (None,[],{}, {'tab_answer_completion':[]}, {'answer_completion':{'reason':'private body'}}):
        assert audit_report_notice(legacy) is None
