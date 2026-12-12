"""Supporting observations have their own owned reference and numeric scope."""
from copy import deepcopy
from pathlib import Path
import pytest

_FIXTURE = Path(__file__).parent / 'fixtures/supporting-summary-audit-13382.json'
if not _FIXTURE.exists():
    pytest.skip(f'fixture audit {_FIXTURE.name} tidak tersedia (gitignored)',
                allow_module_level=True)

MAIN_SQL='SELECT COUNT(*) AS jumlah_unit,SUM(hjakhir) AS omzet FROM untt_penjualan'
SUPPORT_SQL='SELECT COUNT(*) AS jumlah_batal FROM untt_penjualan WHERE batal<>0'


def results():
    attempts=[];executions=[]
    for name,role,sql,columns,rows in [
        ('main','answer',MAIN_SQL,['jumlah_unit','omzet'],[[1,7]]),
        ('check','supporting',SUPPORT_SQL,['jumlah_batal'],[[0]]),
    ]:
        attempts.append({'attempt_id':'a_'+name,'sql':sql,'executed_sql':sql,
                         'sql_final_verifier':sql,'ok':True,'result_role':role})
        executions.append({'result_id':'r_'+name,'attempt_id':'a_'+name,'sql':sql,
            'tool':'run_sql','tool_succeeded':True,'cleanup_completed':True,'result_role':role,
            'kolom':columns,'baris':[dict(zip(columns,row)) for row in rows],'n_baris':len(rows)})
    return attempts,executions


def supporting():
    from app.services.agent_results import supporting_result_evidence
    return supporting_result_evidence(*results())


def test_supporting_snapshot_uses_successful_owned_attempt_and_keeps_primary_separate():
    from app.services.agent_results import supporting_result_evidence,select_current_result
    attempts,executions=results();before=deepcopy((attempts,executions))
    evidence=supporting_result_evidence(attempts,executions)
    assert len(evidence)==1 and evidence[0]['result_id']=='r_check'
    assert evidence[0]['row_count']==1 and evidence[0]['rows']==[[0]]
    assert select_current_result(attempts,executions)['result_id']=='r_main'
    assert (attempts,executions)==before


@pytest.mark.parametrize('damage',['attempt','sql','role','metadata','tool','cleanup','duplicate'])
def test_failed_foreign_or_ambiguous_support_cannot_become_evidence(damage):
    from app.services.agent_results import supporting_result_evidence
    attempts,executions=results();check=executions[-1]
    if damage=='attempt':check['attempt_id']='foreign'
    elif damage=='sql':check['sql']='SELECT 999 AS fake'
    elif damage=='role':check['result_role']='answer'
    elif damage=='metadata':check['meta']=True
    elif damage=='tool':check['tool_succeeded']=False
    elif damage=='cleanup':check['cleanup_completed']=False
    elif damage=='duplicate':executions.append(deepcopy(check))
    assert supporting_result_evidence(attempts,executions)==[]


def test_count_zero_is_one_result_row_not_zero_result_rows():
    from app.services.supporting_evidence import validate_supporting_answers
    available=supporting()
    good=validate_supporting_answers([{'result_id':'r_check','answer':'Pemeriksaan mengembalikan 1 baris dengan jumlah 0 transaksi.'}],available)
    assert good[0]['validation']['decision']=='accepted'
    with pytest.raises(ValueError,match='r_check'):
        validate_supporting_answers([{'result_id':'r_check','answer':'Pemeriksaan mengembalikan 0 baris.'}],available)


@pytest.mark.parametrize('claim',[
    {'result_id':'r_foreign','answer':'Jumlah 0 transaksi.'},
    {'result_id':'r_main','answer':'Jumlah 1 transaksi.'},
    {'result_id':'r_check','answer':'Nilainya Rp 0.'},
    {'result_id':'r_check','answer':'Jumlah 7 transaksi.'},
])
def test_support_cannot_borrow_foreign_main_currency_or_quantity(claim):
    from app.services.supporting_evidence import validate_supporting_answers
    with pytest.raises(ValueError):validate_supporting_answers([claim],supporting())


def test_empty_result_and_null_are_not_count_zero_or_currency_zero():
    from app.services.supporting_evidence import validate_supporting_answers
    available=supporting();available[0].update(rows=[],row_count=0)
    assert validate_supporting_answers([{'result_id':'r_check','answer':'Pemeriksaan mengembalikan 0 baris.'}],available)
    with pytest.raises(ValueError):
        validate_supporting_answers([{'result_id':'r_check','answer':'Ada 0 transaksi dengan nilai Rp 0.'}],available)
    available[0].update(sql='SELECT SUM(hjakhir) AS omzet FROM untt_penjualan',columns=['omzet'],rows=[[None]],row_count=1)
    with pytest.raises(ValueError):
        validate_supporting_answers([{'result_id':'r_check','answer':'Nilainya Rp 0.'}],available)


def test_duplicate_claims_or_unavailable_source_do_not_mutate_evidence():
    from app.services.supporting_evidence import validate_supporting_answers
    available=supporting();before=deepcopy(available)
    claim={'result_id':'r_check','answer':'Jumlah 0 transaksi.'}
    with pytest.raises(ValueError):validate_supporting_answers([claim,claim],available)
    assert available==before


def test_support_value_never_enters_main_numeric_scope():
    from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
    proof={}
    shown=_ringkasan_vanna_sdk_aman('Penjualan','Terjual 0 unit.',[[1,7]],1,
        columns=['jumlah_unit','omzet'],sql=MAIN_SQL,diagnostics=proof,
        supporting_answers=[{**supporting()[0],'answer':'Jumlah 0 transaksi.'}])
    assert proof['decision']=='rejected' and 'Terjual 0 unit.' not in shown
    assert 'Jumlah 0 transaksi.' in shown


def test_valid_main_and_support_render_without_internal_ids():
    from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
    proof={}
    shown=_ringkasan_vanna_sdk_aman('Penjualan','Terjual 1 unit, omzet Rp 7.',[[1,7]],1,
        columns=['jumlah_unit','omzet'],sql=MAIN_SQL,diagnostics=proof,
        supporting_answers=[{**supporting()[0],'answer':'Pemeriksaan mengembalikan 1 baris dengan jumlah 0 transaksi.'}])
    assert proof['decision']=='accepted' and proof['supporting_answers'][0]['decision']=='accepted'
    assert 'Terjual 1 unit, omzet Rp 7.' in shown and 'jumlah 0 transaksi' in shown
    assert 'r_check' not in shown and SUPPORT_SQL not in shown


def test_support_context_survives_refresh_without_becoming_main_or_generic_numeric_evidence():
    from app.services.previous_result_context import previous_result_context,explanation_error,ExplainPreviousResultArgs
    ctx=previous_result_context({'source':'vanna','sql':MAIN_SQL,'columns':['jumlah_unit','omzet'],
        'rows':[[1,7]],'row_count':1})
    ctx['tabs'][0]['supporting_results']=supporting()
    ctx=previous_result_context({'source':'vanna','result_context':ctx})
    assert ctx['tabs'][0]['supporting_results'][0]['row_count']==1
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=[ctx['tabs'][0]['id']],
        explanation='Terjual 0 unit.'),answer_checks_enabled=False)
    args=ExplainPreviousResultArgs(tab_ids=[ctx['tabs'][0]['id']],explanation='Terjual 1 unit, omzet Rp 7.',
        supporting_answers=[{'result_id':'r_check','answer':'Pemeriksaan mengembalikan 1 baris dengan jumlah 0 transaksi.'}])
    assert explanation_error(ctx,args,answer_checks_enabled=False) is None
    args.supporting_answers[0].result_id='r_other_chat'
    assert explanation_error(ctx,args,answer_checks_enabled=False)


def test_actual_audit_distinguishes_zero_metric_from_zero_returned_rows():
    import json
    from pathlib import Path
    from app.services.database_source import source_scope
    from app.services.supporting_evidence import validate_supporting_answers
    fixture=json.loads((Path(__file__).parent/'fixtures/supporting-summary-audit-13382.json').read_text(encoding='utf8'))
    support=next(item for item in fixture['results'] if item['result_role']=='supporting')
    assert support['row_count']==1 and support['rows']==[[3,1,0]]
    with source_scope({'db_engine':fixture['db_engine']}):
        with pytest.raises(ValueError):
            validate_supporting_answers([{'result_id':support['result_id'],
                'answer':'Pemeriksaan pendukung: 0 baris.'}],[support])
        assert validate_supporting_answers([{'result_id':support['result_id'],
            'answer':'Pemeriksaan mengembalikan 1 baris untuk Maret 2024: 1 unit valid dan 0 unit batal/retur.'}],[support])


def test_supporting_reference_is_only_available_on_its_parent_tab():
    from app.services.previous_result_context import previous_result_context,explanation_error,ExplainPreviousResultArgs
    ctx=previous_result_context({'source':'vanna','tabs':[
        {'id':'sales','sql':MAIN_SQL,'columns':['jumlah_unit','omzet'],'rows':[[1,7]],'row_count':1},
        {'id':'other','sql':MAIN_SQL,'columns':['jumlah_unit','omzet'],'rows':[[2,9]],'row_count':1},
    ]})
    ctx['tabs'][0]['supporting_results']=supporting()
    args=ExplainPreviousResultArgs(tab_ids=['other'],explanation='Terjual 2 unit, omzet Rp 9.',
        supporting_answers=[{'result_id':'r_check','answer':'Jumlah 0 transaksi.'}])
    assert explanation_error(ctx,args,answer_checks_enabled=False)


def test_context_attachment_is_private_and_does_not_change_primary_table():
    from app.services.previous_result_context import attach_supporting_context
    response={'source':'vanna','sql':MAIN_SQL,'columns':['jumlah_unit','omzet'],'rows':[[1,7]],'row_count':1,'query_id':42}
    before=deepcopy(response)
    attach_supporting_context(response,{'result_0':supporting()})
    assert {k:response[k] for k in before}==before
    from app.routers.chat import _mask_sql_if_needed
    public=_mask_sql_if_needed(response,{'role':'user'})
    assert 'result_context' not in public and 'supporting_results' not in public

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
