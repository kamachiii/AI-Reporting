"""Planner success, cost rejection, and unavailable preflight are different facts."""
import json
import pytest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from app.services.vanna_engine import SqlGuardError
from app.services.vanna_audit import _failure_evidence
from app.services.conversation_intent import CONVERSATION_ROUTING_INSTRUCTION
from app.services.query_failure import failure

@pytest.mark.parametrize('reason,code',[
 ('estimasi cost 118881 melebihi budget 100000','query_cost_exceeded'),
 ('estimasi baris 500001 melebihi budget 500000','query_rows_estimate_exceeded'),
])
def test_planned_query_rejection_is_not_a_planning_failure(reason,code):
    error=SqlGuardError(f'verifier menolak (gate explain): {reason}')
    error.verification_failure={'gate':'explain','reason':reason,'explain':{'total_cost':118880.68,'plan_rows':500001},
        'failure':failure(code,'preflight','postgresql',sql_executed=False)}
    evidence=_failure_evidence(error,'laporan 2024')
    assert evidence['failure_code']==code
    assert 'estimasi' in evidence['safe_reason'] and 'belum dijalankan' in evidence['safe_reason']
    assert 'tidak dapat merencanakan' not in evidence['safe_reason']

def test_unavailable_explain_does_not_invent_successful_plan_or_expose_private_error():
    error=SqlGuardError('verifier menolak (gate explain): EXPLAIN gagal: password=private-secret')
    error.verification_failure={'gate':'explain','reason':'EXPLAIN gagal: password=private-secret',
        'failure':failure('preflight_unavailable','preflight','postgresql',sql_executed=False)}
    evidence=_failure_evidence(error,'data')
    assert evidence['failure_code']=='preflight_unavailable'
    assert 'berhasil membuat rencana' not in evidence['safe_reason'] and 'private-secret' not in str(evidence)

def test_legacy_cost_error_remains_readable_without_structured_verdict():
    error=SqlGuardError('verifier menolak (gate explain): estimasi cost 118881 melebihi budget 100000')
    assert _failure_evidence(error,'data')['failure_code']=='query_check_failed'

def test_comparison_missing_detail_requires_a_specific_choice_without_redefining_plain_sum():
    assert 'perbandingan dengan sumber yang tidak memiliki baris' in CONVERSATION_ROUTING_INSTRUCTION
    assert 'jangan menanyakan ulang aturan SUM/COUNT standar' in CONVERSATION_ROUTING_INSTRUCTION

def test_cost_feedback_requires_structural_repair_without_rewriting_sql_or_scope():
    from app.services.vanna_engine import _muat_agent_vanna_sdk
    helper=_muat_agent_vanna_sdk().koreksi_verifier_untuk_agent
    verdict={'gate':'explain','reason':'estimasi cost 118881 melebihi budget 100000'}
    feedback=helper(verdict)
    assert feedback.startswith('[explain] estimasi cost 118881 melebihi budget 100000')
    assert 'kunci induk' in feedback and 'NULL' in feedback and 'populasi' in feedback
    assert verdict=={'gate':'explain','reason':'estimasi cost 118881 melebihi budget 100000'}
    for gate,reason in [('whitelist','kolom tidak diizinkan'),('explain','EXPLAIN gagal: tipe tidak cocok')]:
        assert helper({'gate':gate,'reason':reason})==f'[{gate}] {reason}'

def test_kb_argument_feedback_names_required_input_without_filling_it_from_other_chat():
    from app.services.vanna_engine import _muat_agent_vanna_sdk
    helper=_muat_agent_vanna_sdk().koreksi_argumen_tool_vanna
    assert 'field wajib pertanyaan' in helper('kb_domain_rules','Invalid arguments: missing',None)
    assert helper('kb_domain_rules','network unavailable',None)=='network unavailable'

def _core_anak(rows):
    return SimpleNamespace(fetch=AsyncMock(return_value=[{'elemen':e} for e in rows]))

@pytest.mark.anyio
async def test_legacy_failure_refresh_reads_only_its_owner_and_branch_audit():
    from app.services.vanna_audit import _refresh_recorded_sql_failure
    failure={'stage':'sql_check','audit_id':11813,'executed_queries':0,'safe_reason':'old','question':'2024'}
    core=_core_anak([{'ok':False,'gate':'explain','reason':'estimasi cost 118881 melebihi budget 100000'}])
    refreshed=await _refresh_recorded_sql_failure(core,{'user_id':7},'TST_01',failure)
    assert refreshed['failure_code']=='query_check_failed' and refreshed['audit_id']==11813
    assert failure['safe_reason']=='old'
    args=core.fetch.call_args.args
    assert args[1:]==(11813,7,'TST_01') and 'user_id=$2' in args[0] and 'branch_code=$3' in args[0]
    core.fetch=AsyncMock(return_value=[])
    assert await _refresh_recorded_sql_failure(core,{'user_id':8},'TST_02',failure) is failure

@pytest.mark.anyio
async def test_klasifikasi_ulang_memakai_baris_anak():
    """Percobaan SQL dibaca dari `audit_sql_percobaan` (tab '' tanpa baris tunggal, urut indeks), bukan dari JSON log."""
    from app.services.vanna_audit import _refresh_recorded_sql_failure
    failure={'stage':'sql_check','audit_id':11813,'executed_queries':0,'safe_reason':'old','question':'2024'}
    elemen=[{'ok':False,'gate':'whitelist','reason':'kolom tidak diizinkan'},{'ok':True,'gate':''},
            {'ok':False,'gate':'explain','reason':'estimasi cost 118881 melebihi budget 100000'},{'ok':True}]
    core=_core_anak([json.dumps(e) for e in elemen[:3]]+[elemen[3]])  # core DB tanpa codec jsonb: teks; dict juga diterima
    core.fetchval=AsyncMock(side_effect=AssertionError('ai_json_filter tidak boleh dibaca'))
    refreshed=await _refresh_recorded_sql_failure(core,{'user_id':7},'TST_01',failure)
    assert refreshed['failure_code']=='query_check_failed'  # penolakan terakhir (explain), bukan whitelist
    assert refreshed['admin_detail']['gate']=='explain'
    sql=core.fetch.call_args.args[0]
    assert 'FROM audit_sql_percobaan' in sql and "tab=''" in sql and 'NOT p.tunggal' in sql
    assert sql.rstrip().endswith('ORDER BY p.indeks') and 'ai_json_filter' not in sql
    # tanpa baris anak (log tanpa percobaan, termasuk yang hanya punya baris tunggal): dikembalikan apa adanya
    assert await _refresh_recorded_sql_failure(_core_anak([]),{'user_id':7},'TST_01',failure) is failure
    # semua percobaan lolos: tidak ada penolakan untuk dipakai ulang
    assert await _refresh_recorded_sql_failure(_core_anak([{'ok':True},{'ok':True}]),{'user_id':7},'TST_01',failure) is failure
    # teks JSON rusak tidak menggagalkan jawaban
    assert await _refresh_recorded_sql_failure(_core_anak(['{rusak']),{'user_id':7},'TST_01',failure) is failure

@pytest.mark.anyio
@pytest.mark.parametrize('extra',[{'failure_code':'estimated_cost'},{'executed_queries':1},{'audit_id':None}])
async def test_new_partial_or_unlinked_failure_does_not_read_arbitrary_audit(extra):
    from app.services.vanna_audit import _refresh_recorded_sql_failure
    failure={'stage':'sql_check','audit_id':11813,'executed_queries':0,**extra}
    core=SimpleNamespace(fetch=AsyncMock())
    assert await _refresh_recorded_sql_failure(core,{'user_id':7},'TST_01',failure) is failure
    core.fetch.assert_not_called()
