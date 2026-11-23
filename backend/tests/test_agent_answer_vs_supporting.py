import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock,MagicMock
import pytest
from app.services.vanna_engine import _muat_agent_vanna_sdk


def run(monkeypatch,roles,*,select=False,provider_failure=False,reject_support=False,native=False,support_claim=False,repair_support=False,reject_gate='explain'):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    module=_muat_agent_vanna_sdk();calls=[]
    monkeypatch.setattr(module,'PAKAI_KB',False)
    async def provider(_self,request):
        calls.append(request)
        index=len(calls)-1
        if index<len(roles):
            name='jumlah_unit' if index==0 else 'diagnostic_count'
            return LlmResponse(tool_calls=[ToolCall(id=f'q{index}',name='run_sql',arguments={
                'sql':f'SELECT {4 if index==0 else 77} AS {name}',
                **({'request_interpretation':{'periods':['2024-01' if index==0 else '2025-06']}} if native else {}),
                **({'result_role':roles[index]} if roles[index] else {})})])
        if provider_failure:
            import httpx
            from openai import APITimeoutError
            raise APITimeoutError(request=httpx.Request('POST','https://provider.invalid/chat/completions'))
        if select or support_claim:
            import json
            # The Agent selects only from tool evidence, never invented IDs.
            payloads=[]
            for message in request.messages:
                if getattr(message,'role',None)=='tool':
                    try:payloads.append(json.loads(message.content))
                    except (ValueError,TypeError):pass
            reference=next(p['result_id'] for p in payloads if p.get('columns')==['jumlah_unit'])
            supporting=next((p['result_id'] for p in payloads if p.get('result_role')=='supporting'),None)
            claim='Pemeriksaan mengembalikan 1 baris.'
            if repair_support and index==len(roles):claim='Pemeriksaan mengembalikan 0 baris.'
            return LlmResponse(tool_calls=[ToolCall(id='choose-main',name='respond_to_conversation',
                arguments={'kind':'data_answer','result_id':reference,'answer':'Hasil utama dipilih.',
                    **({'supporting_answers':[{'result_id':supporting,'answer':claim}]} if support_claim else {})})])
        return LlmResponse(content='Hasil sesuai tabel.')
    monkeypatch.setattr(module,'panggil_llm_vanna_async_transport',provider)
    def verify(sql,*a,**k):
        if reject_support and 'diagnostic_count' in sql:
            return {'ok':False,'gate':reject_gate,'reason':'Supporting query failed'}
        return {'ok':True,'detail':{'final_sql':sql+' LIMIT 500'}}
    monkeypatch.setattr('app.services.query_verifier.verify_query',AsyncMock(side_effect=verify))
    conn=SimpleNamespace(execute=AsyncMock(),fetch=AsyncMock(side_effect=[[{'jumlah_unit':4}],[{'diagnostic_count':77}]]))
    tx=MagicMock();tx.__aenter__=AsyncMock(return_value=conn);tx.__aexit__=AsyncMock(return_value=False);conn.transaction=MagicMock(return_value=tx)
    acquired=MagicMock();acquired.__aenter__=AsyncMock(return_value=conn);acquired.__aexit__=AsyncMock(return_value=False)
    pool=SimpleNamespace(acquire=MagicMock(return_value=acquired),release=AsyncMock())
    from copy import deepcopy
    from vanna.integrations.local.storage import MemoryConversationStore
    class Store(MemoryConversationStore):
        prompt_state={}
        last_error=None
        async def patch_state(self,patch):self.prompt_state=deepcopy({**self.prompt_state,**patch})
    from app.services.vanna_context import request_context
    result=asyncio.run(module.jalankan_satu({},'Jumlah unit, bukan hitungan diagnostik.',0,{'tables':{}},tenant_pool=pool,
        ai_config={'api_key':'fake','model':'test'},answer_checks_enabled=False,allow_conversation=True,
        principal={'user_id':7,'username':'fixture'},
        request_spec=request_context('Penjualan Januari 2024','Penjualan Januari 2024'),
        conversation_store=Store() if native else None))
    return result,conn


def test_answer_followed_by_supporting_sql_does_not_become_the_diagnostic_table(monkeypatch):
    result,conn=run(monkeypatch,['answer','supporting'])
    assert result['status']=='OK'
    assert result['sql_final_kolom']==['jumlah_unit']
    assert result['sql_final_baris']==[{'jumlah_unit':4}]
    assert conn.fetch.await_count==2


def test_ambiguous_multiple_results_do_not_silently_pick_the_last_query(monkeypatch):
    result,_=run(monkeypatch,[None,None])
    assert result['status']!='OK'
    assert result['sql_final'] is None


def test_agent_can_explicitly_select_one_of_multiple_unlabelled_results(monkeypatch):
    result,_=run(monkeypatch,[None,None],select=True)
    assert result['status']=='OK'
    assert result['sql_final_kolom']==['jumlah_unit']
    assert result['selected_result_id']==result['result_catalog'][0]['result_id']
    assert result['jawaban_teks']=='Hasil utama dipilih.'


def test_provider_failure_after_supporting_sql_keeps_only_main_incomplete_result(monkeypatch):
    result,_=run(monkeypatch,['answer','supporting'],provider_failure=True)
    assert result['status'].startswith('ERROR')
    assert result['answer_completion']['answer_complete'] is False
    assert result['sql_final_kolom']==['jumlah_unit']


def test_failed_supporting_query_does_not_replace_main_or_claim_completion(monkeypatch):
    result,_=run(monkeypatch,['answer','supporting'],reject_support=True)
    assert result['status']=='PARTIAL'
    assert result['failure']['cause']=='supporting_query_failed'
    assert result['sql_final_kolom']==['jumlah_unit']


def test_supporting_query_outside_answer_contract_does_not_make_answer_partial(monkeypatch):
    # Audit 15210/15230: jawaban utama sesuai KB, lalu model menambah query
    # pembanding dasar tanggal lain yang ditolak gate intent. Query itu tidak
    # dieksekusi dan tidak diminta pengguna, jadi jawaban utama tetap utuh.
    result,conn=run(monkeypatch,['answer','supporting'],reject_support=True,reject_gate='intent')
    assert result['status']=='OK'
    assert result.get('failure') is None
    assert result['sql_final_kolom']==['jumlah_unit']
    assert result['sql_final_baris']==[{'jumlah_unit':4}]
    assert conn.fetch.await_count==1
    rejected=[r for r in result['verdict_per_sql'] if r.get('ok') is False]
    assert rejected and rejected[0]['gate']=='intent'


@pytest.mark.parametrize('gate',['explain','scope','eksekusi'])
def test_technical_supporting_rejection_still_reports_partial(monkeypatch,gate):
    result,_=run(monkeypatch,['answer','supporting'],reject_support=True,reject_gate=gate)
    assert result['status']=='PARTIAL'
    assert result['failure']['cause']=='supporting_query_failed'


@pytest.mark.parametrize('roles,select',[(['answer','supporting'],False),([None,None],True)])
def test_supporting_metadata_or_later_candidate_never_overwrites_selected_request(monkeypatch,roles,select):
    result,_=run(monkeypatch,roles,select=select,native=True)
    assert result['status']=='OK'
    assert result['request_context']['domains']['penjualan']['date_range']=={
        'start':'2024-01-01','end_exclusive':'2024-02-01'}
    assert result['verdict_per_sql'][1]['request_context']['domains']['penjualan']['date_range']['start']=='2025-06-01'


@pytest.mark.parametrize('repair',[False,True])
def test_supporting_reference_and_feedback_do_not_need_another_sql_execution(monkeypatch,repair):
    result,conn=run(monkeypatch,['answer','supporting'],support_claim=True,repair_support=repair,native=True)
    assert result['status']=='OK' and conn.fetch.await_count==2
    assert result['sql_final_baris']==[{'jumlah_unit':4}]
    assert result['supporting_results'][0]['columns']==['diagnostic_count']
    assert result['supporting_results'][0]['rows']==[[77]]
    assert result['supporting_answers'][0]['answer']=='Pemeriksaan mengembalikan 1 baris.'
    assert result['supporting_answers'][0]['validation']['decision']=='accepted'
    assert result['durasi_tahap']['llm_calls']==4 if repair else result['durasi_tahap']['llm_calls']==3
