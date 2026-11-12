import pytest
from app.services.previous_result_context import previous_result_context
from app.services.summary_evidence import comparison_policy_examples

def values(missing):return {'missing_detail':missing,'null_header':'preserve','null_comparison':'distinct'}

def test_zero_missing_detail_keeps_null_header_distinct():
    examples=comparison_policy_examples(values('zero'))
    assert examples['hypothetical'] is True
    zero,null=examples['cases'][:2]
    assert zero['header']==0 and zero['detail_rows_present'] is False and zero['selected'] is False
    assert null['header'] is None and null['compared_detail']==0 and null['selected'] is True
    assert null['difference'] is None

def test_unavailable_detail_and_null_header_match_without_proving_completeness():
    examples=comparison_policy_examples(values('unavailable'))
    zero,null=examples['cases'][:2]
    assert zero['selected'] is True and zero['difference'] is None
    assert null['selected'] is False and null['compared_detail'] is None

def test_unknown_policy_does_not_invent_examples():
    assert comparison_policy_examples({'missing_detail':'zero'}) is None

def test_existing_all_null_detail_is_not_absence_of_detail():
    examples=comparison_policy_examples(values('zero'))
    existing_null=next(case for case in examples['cases'] if case['header'] is None
        and case['detail_rows_present'] and case['compared_detail'] is None)
    assert existing_null['selected'] is False
    assert existing_null['difference'] is None

def test_explanation_refresh_preserves_requested_policy_but_not_population_claim():
    context=previous_result_context({'source':'vanna','sql':'SELECT nomor FROM srvt_faktur','columns':['nomor'],'rows':[],'row_count':0,
        'request_context':{'domains':{'servis':{'comparison_values':values('zero')}}}})
    assert context['tabs'][0]['policy_examples']['servis']['cases'][1]['selected'] is True
    refreshed=previous_result_context({'source':'conversational','result_context':context})
    assert refreshed['tabs'][0]['policy_examples']==context['tabs'][0]['policy_examples']
    assert refreshed['tabs'][0]['observation_basis']['population_presence_proven'] is False

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
