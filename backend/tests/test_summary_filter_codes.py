import pytest
from app.services.summary_evidence import remove_supported_filter_codes

SQL="WITH unused AS(SELECT * FROM srvt_fakturdetail WHERE jenis=7) SELECT nomor_faktur FROM srvt_fakturdetail d WHERE d.jenis='3'"

def test_source_filter_code_is_not_a_measured_statistic():
    text,matches=remove_supported_filter_codes('Rincian jasa (jenis = 3). Ada 3 faktur.',SQL)
    assert 'jenis = 3' not in text
    assert 'Ada 3 faktur.' in text
    assert matches==[{'text':'jenis = 3','column':'jenis','value':'3'}]

@pytest.mark.parametrize('claim',['jenis = 4','jenis = 7','nomor_faktur = 3','Ada 3 faktur.'])
def test_wrong_or_unused_filter_does_not_authorize_numbers(claim):
    assert remove_supported_filter_codes(claim,SQL)==(claim,[])

def test_code_on_reachable_cte_filter_and_reversed_equality():
    text,matches=remove_supported_filter_codes('jenis = 3',"WITH jasa AS(SELECT * FROM srvt_fakturdetail WHERE '3'=jenis) SELECT * FROM jasa")
    assert len(matches)==1 and '3' not in text

def test_projection_constant_is_not_a_filter_code():
    assert remove_supported_filter_codes('jenis = 3','SELECT 3 AS jenis FROM srvt_fakturdetail')[1]==[]

def test_filter_list_masks_only_the_matching_code():
    text,matches=remove_supported_filter_codes('jenis = 3; jenis = 4',"SELECT * FROM srvt_fakturdetail WHERE jenis IN ('1','3')")
    assert len(matches)==1 and 'jenis = 4' in text

def test_previous_result_explanation_accepts_code_but_not_invented_count():
    from app.services.previous_result_context import previous_result_context,explanation_error,ExplainPreviousResultArgs
    context=previous_result_context({'source':'vanna','question':'rincian jasa tahun 2024',
        'sql':"SELECT nomor_faktur FROM srvt_fakturdetail WHERE jenis='3'",
        'columns':['nomor_faktur'],'rows':[],'row_count':0})
    explanation='Tidak ada perbedaan yang ditemukan pada rincian jasa (jenis = 3). Ini belum membuktikan kelengkapan rincian.'
    assert explanation_error(context,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation=explanation),answer_checks_enabled=False) is None
    assert explanation_error(context,ExplainPreviousResultArgs(tab_ids=['result_0'],explanation=explanation+' Ada 3 faktur.'),answer_checks_enabled=False)

def test_result_summary_uses_same_filter_code_evidence():
    from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
    sql="SELECT COUNT(*) AS faktur FROM srvt_fakturdetail WHERE jenis='3'"
    diagnostics={}
    draft='Rincian jasa (jenis = 3) berjumlah 10 faktur.'
    assert _ringkasan_vanna_sdk_aman('jumlah rincian jasa',draft,[[10]],1,
        columns=['faktur'],sql=sql,diagnostics=diagnostics)==draft
    assert diagnostics['matched_filter_codes']==[{'text':'jenis = 3','column':'jenis','value':'3'}]

def test_result_summary_does_not_allow_code_as_population_count():
    from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
    diagnostics={}
    _ringkasan_vanna_sdk_aman('jumlah rincian jasa','Rincian jasa (jenis = 3) berjumlah 3 faktur.',[[10]],1,
        columns=['faktur'],sql="SELECT COUNT(*) AS faktur FROM srvt_fakturdetail WHERE jenis='3'",diagnostics=diagnostics)
    assert diagnostics['rejected_numbers']==[3.0]

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
