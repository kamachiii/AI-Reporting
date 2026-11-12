import pytest
runner = pytest.importorskip('scripts.verify_accuracy_ai')


@pytest.mark.parametrize('decision',['rejected','replaced'])
def test_required_narrative_is_not_passed_by_correct_table_alone(monkeypatch,decision):
    monkeypatch.setattr(runner,'compare_response',lambda *_:{'matched':True})
    audit={'ai_json_filter':{'summary_validation':{'decision':decision}}}
    with pytest.raises(AssertionError,match='narrative'):
        runner.validate_step({'require_supported_narrative':True},{'ringkasan':'fallback'},200,{'result':{}},audit)


def test_required_narrative_retains_independent_manual_review(monkeypatch):
    monkeypatch.setattr(runner,'compare_response',lambda *_:{'matched':True})
    report=runner.validate_step({'require_supported_narrative':True},{'ringkasan':'1 unit, Rp 7'},200,{'result':{}},
        {'ai_json_filter':{'summary_validation':{'decision':'accepted'}}})
    assert report['data_match'] and report['summary_numbers_checked'] and report['narrative_review_required']


def test_accepted_but_empty_required_narrative_is_incomplete(monkeypatch):
    monkeypatch.setattr(runner,'compare_response',lambda *_:{'matched':True})
    with pytest.raises(AssertionError,match='empty'):
        runner.validate_step({'require_supported_narrative':True},{'ringkasan':''},200,{'result':{}},
            {'ai_json_filter':{'summary_validation':{'decision':'accepted'}}})


def test_result_explanation_must_reference_results_instead_of_any_conversation():
    audit={'generated_sql':'-- conversation','ai_json_filter':{'stage_timing':{'sql_calls':0}}}
    for body in [{'ringkasan':'halo','conversation_kind':'greeting'},
                 {'ringkasan':'1 unit','conversation_kind':'result_explanation'}]:
        with pytest.raises(AssertionError):
            runner.validate_step({'explanation':True,'require_result_context':True},body,200,{},audit)
    report=runner.validate_step({'explanation':True,'require_result_context':True},
        {'ringkasan':'1 unit','conversation_kind':'result_explanation','referenced_query_id':42},200,{},
        {'generated_sql':None,'ai_json_filter':{'referenced_query_id':42,'referenced_tab_ids':['result_0']}})
    assert report['explanation_no_query'] and report['narrative_review_required']


def test_public_explanation_uses_audit_reference_because_private_context_is_stripped():
    audit={'generated_sql':None,'ai_json_filter':{'stage_timing':{'sql_calls':0},
        'referenced_query_id':42,'referenced_tab_ids':['result_0']}}
    body={'ringkasan':'1 unit','conversation_kind':'result_explanation','referenced_query_id':42}
    report=runner.validate_step({'explanation':True,'require_result_context':True},body,200,{},audit)
    assert report['explanation_no_query']
    for forged in [43,None]:
        with pytest.raises(AssertionError):
            runner.validate_step({'explanation':True,'require_result_context':True},{**body,'referenced_query_id':forged},200,{},audit)


def test_private_context_alone_does_not_replace_verified_audit_reference():
    body={'ringkasan':'1 unit','conversation_kind':'result_explanation','result_context':{'tabs':[{'rows':[[1,7]]}]}}
    with pytest.raises(AssertionError):
        runner.validate_step({'explanation':True,'require_result_context':True},body,200,{},
            {'generated_sql':None,'ai_json_filter':{}})
