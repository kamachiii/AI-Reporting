from app.services.vanna_context import request_context
from app.services.vanna_request_state import inherit_request

QUESTION='Bandingkan nilai jasa header dan rincian faktur servis tahun 2024, hanya yang berbeda.'

def test_only_differences_is_an_explicit_selection_constraint():
    context=request_context(QUESTION,QUESTION)
    assert context['result_selection']['comparison']=='different_only'
    assert context['result_selection']['origin']=='user'

def test_month_modifier_preserves_selection_independently_of_raw_history_window():
    prior=request_context(QUESTION,QUESTION)
    result=inherit_request(request_context('perbulan','perbulan'),prior,'perbulan')
    assert result['result_selection']==prior['result_selection']

def test_explicit_include_matches_replaces_only_differences():
    q='Tampilkan yang cocok juga, jangan hanya yang berbeda.'
    prior=request_context(QUESTION,QUESTION)
    result=inherit_request(request_context(q,QUESTION+' '+q),prior,q)
    assert result['result_selection']['comparison']=='all_compared'
    assert result['domains']['servis']['periods']==['2024']

def test_new_topic_does_not_keep_reconciliation_selection():
    q='Lupakan sebelumnya. Berapa nilai penjualan 2024?'
    result=inherit_request(request_context(q,q),request_context(QUESTION,QUESTION),q)
    assert not result.get('result_selection')

def test_plain_comparison_or_transaction_total_has_no_added_selection():
    for q in ['Bandingkan penjualan 2024 vs 2025','Berapa total servis 2024?']:
        assert not request_context(q,q).get('result_selection')

def test_runtime_schema_keeps_nullability_as_a_fact_not_an_assumed_default():
    from app.services.vanna_context import runtime_kb_items
    items=runtime_kb_items({'tables':{'sample':{'columns':[{'name':'known','type':'numeric','nullable':False},
        {'name':'possible','type':'numeric','nullable':True},{'name':'unknown','type':'numeric'}]}}},{})
    document=next(item['isi'] for item in items if item['jenis']=='skema')
    # Format ringkas: tanpa tanda = NOT NULL, ? = boleh NULL, ~ = tidak diketahui (legenda ikut di teks).
    assert 'known:numeric,' in document and 'possible:numeric?' in document
    assert 'unknown:numeric~' in document and '~ = status NULL tidak diketahui' in document
