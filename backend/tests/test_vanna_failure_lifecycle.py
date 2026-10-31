"""Official Agent boundary: rejected candidates and pool cleanup evidence."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
import asyncpg
import pytest
from app.services.vanna_engine import _muat_agent_vanna_sdk
from app.services.query_failure import failure

def run_agent(monkeypatch,*,release_error=False,query_error=False,repeated=False,provider_error=None,empty_response=False,sdk_error=None,provider_after_sql=False,metadata_query=False,invalid_after_sql=False):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    module=_muat_agent_vanna_sdk()
    if sdk_error is not None:
        monkeypatch.setattr('vanna.core.agent.agent.Agent._send_llm_request',AsyncMock(side_effect=sdk_error))
    monkeypatch.setattr(module,'PAKAI_KB',False)
    calls=[]
    async def provider(_self,request):
        calls.append(request)
        if invalid_after_sql and len(calls)==2:
            return LlmResponse(tool_calls=[ToolCall(id='missing-sql',name='run_sql',arguments={})])
        if provider_error is not None and (not provider_after_sql or len(calls)>1):
            raise provider_error
        if empty_response:
            return LlmResponse(content=None, tool_calls=None, finish_reason='stop')
        if len(calls)<= (2 if repeated else 1):
            return LlmResponse(tool_calls=[ToolCall(id=f'query-{len(calls)}',name='run_sql',
                arguments={'sql':'SELECT table_name FROM information_schema.tables' if metadata_query else 'SELECT 1 AS n','sql_note':f'attempt-{len(calls)}'})])
        return LlmResponse(content='Permintaan belum berhasil.')
    monkeypatch.setattr(module,'panggil_llm_vanna_async_transport',provider)
    verdict={'ok':False,'gate':'explain','reason':'estimate exceeded',
        'detail':{'final_sql':'SELECT 1 AS n LIMIT 500'},
        'failure':failure('query_cost_exceeded','preflight','postgresql',sql_executed=False)} if repeated else {
        'ok':True,'detail':{'final_sql':'SELECT table_name FROM information_schema.tables LIMIT 500' if metadata_query else 'SELECT 1 AS n LIMIT 500'}}
    checker=AsyncMock(return_value=verdict)
    monkeypatch.setattr('app.services.query_verifier.verify_query',checker)
    conn=SimpleNamespace(fetch=AsyncMock(return_value=[{'n':1}]),execute=AsyncMock())
    if query_error:
        error=asyncpg.QueryCanceledError('canceling statement due to statement timeout')
        error.message='canceling statement due to statement timeout'
        conn.fetch.side_effect=error
    tx=MagicMock();tx.__aenter__=AsyncMock(return_value=conn);tx.__aexit__=AsyncMock(return_value=False)
    conn.transaction=MagicMock(return_value=tx)
    acquired=MagicMock();acquired.__aenter__=AsyncMock(return_value=conn)
    acquired.__aexit__=AsyncMock(side_effect=RuntimeError('pool release failed')) if release_error else AsyncMock(return_value=False)
    pool=SimpleNamespace(acquire=MagicMock(return_value=acquired),release=AsyncMock())
    result=asyncio.run(module.jalankan_satu({},'data',0,{'tables':{}},tenant_pool=pool,
        ai_config={'api_key':'fake','model':'test'},answer_checks_enabled=False))
    return result,checker,conn,acquired

def test_identical_rejected_candidate_is_not_rechecked_despite_changed_note(monkeypatch):
    result,checker,conn,_=run_agent(monkeypatch,repeated=True)
    assert checker.await_count==1
    conn.fetch.assert_not_awaited()
    assert any(item.get('duplicate_rejection') for item in result['verdict_per_sql'])

@pytest.mark.parametrize('query_error',[False,True])
def test_pool_release_failure_never_claims_cleanup_complete(monkeypatch,query_error):
    result,_,_,acquired=run_agent(monkeypatch,release_error=True,query_error=query_error)
    assert result['failure']['code']=='cleanup_failed'
    assert result['failure']['cleanup_completed'] is False
    assert result['failure']['sql_executed'] is True
    acquired.__aexit__.assert_awaited_once()

def test_native_timeout_reports_completion_only_after_pool_exit(monkeypatch):
    result,_,_,acquired=run_agent(monkeypatch,query_error=True)
    assert result['failure']['code']=='query_timeout'
    assert result['failure']['cleanup_completed'] is True
    acquired.__aexit__.assert_awaited_once()

@pytest.mark.parametrize('kind',['connection','timeout','bad_request'])
def test_sdk_caught_provider_exception_keeps_original_identity(monkeypatch,kind):
    import httpx
    from openai import APIConnectionError, APITimeoutError, BadRequestError
    request=httpx.Request('POST','https://provider.invalid/chat/completions')
    errors={'connection':APIConnectionError(request=request),
        'timeout':APITimeoutError(request=request),
        'bad_request':BadRequestError('secret provider body',response=httpx.Response(400,request=request),body=None)}
    result,checker,conn,_=run_agent(monkeypatch,provider_error=errors[kind])
    assert result['failure']['code']=='provider_failure'
    assert result['failure']['admin_detail']['exception_type']==type(errors[kind]).__name__
    assert result['failure']['sql_executed'] is False
    trace=result['durasi_tahap']['llm_call_trace'][0]
    assert trace['outcome']=='error'
    assert trace['failure_stage']=='provider'
    assert trace['exception_type']==type(errors[kind]).__name__
    assert 'secret provider body' not in str(result['failure'])
    checker.assert_not_awaited()
    conn.fetch.assert_not_awaited()

def test_empty_successful_provider_response_has_explicit_shape_evidence(monkeypatch):
    result,checker,_,_=run_agent(monkeypatch,empty_response=True)
    assert result['failure']['code']=='generation_failure'
    assert result['failure']['admin_detail']['reason']=='empty_response'
    trace=result['durasi_tahap']['llm_call_trace'][0]
    assert trace['outcome']=='empty'
    assert trace['has_content'] is False and trace['tool_call_count']==0
    checker.assert_not_awaited()

def test_sdk_exception_outside_provider_is_preserved_without_raw_message(monkeypatch):
    result,checker,_,_=run_agent(monkeypatch,sdk_error=LookupError('private error body'))
    assert result['failure']['code']=='generation_failure'
    assert result['failure']['stage']=='agent'
    assert result['failure']['admin_detail']=={'exception_type':'LookupError'}
    assert 'private' not in str(result['failure'])
    checker.assert_not_awaited()

def test_audit_call_evidence_keeps_shape_and_drops_payload_and_unknown_values():
    from app.services.vanna_engine import _waktu_tahap_audit_aman
    raw={'index':1,'duration_ms':10,'phase':'initial','outcome':'error',
         'failure_stage':'provider','exception_type':'APIConnectionError',
         'has_content':False,'tool_call_count':0,'finish_reason':'unknown',
         'http_status':502,'prompt':'private','message':'private','api_key':'private'}
    trace=_waktu_tahap_audit_aman({'durasi_tahap':{'llm_call_trace':[raw]}})['llm_call_trace'][0]
    assert trace['exception_type']=='APIConnectionError' and trace['http_status']==502
    assert trace['has_content'] is False and trace['tool_call_count']==0
    assert 'private' not in str(trace)
    raw.update(exception_type='secret key=abc',finish_reason='private',failure_stage='private',http_status=999)
    trace=_waktu_tahap_audit_aman({'durasi_tahap':{'llm_call_trace':[raw]}})['llm_call_trace'][0]
    assert trace['exception_type']=='UnknownError'
    assert 'http_status' not in trace and 'finish_reason' not in trace and 'failure_stage' not in trace

def test_usage_failure_and_quota_are_not_attributed_to_provider():
    from app.services.vanna_diagnostics import llm_exception_failure
    assert llm_exception_failure(RuntimeError('private'),'usage_recording',sql_executed=False)['code']=='application_failure'
    error=RuntimeError('quota')
    error.failure_info=failure('token_quota_exhausted','quota','application',sql_executed=False)
    assert llm_exception_failure(error,'usage_reservation',sql_executed=False)==error.failure_info

def test_failed_usage_write_does_not_replace_original_provider_exception(monkeypatch):
    import httpx
    from openai import APIConnectionError
    from app.services.ai_usage import usage_context
    from app.services.vanna_engine import _waktu_tahap_audit_aman
    meter=SimpleNamespace(begin_call=AsyncMock(return_value={}),
                          complete_call=AsyncMock(side_effect=RuntimeError('private ledger error')))
    token=usage_context.set(meter)
    try:
        result,_,_,_=run_agent(monkeypatch,provider_error=APIConnectionError(request=httpx.Request('POST','https://provider.invalid')))
    finally:
        usage_context.reset(token)
    assert result['failure']['code']=='provider_failure'
    assert result['failure']['admin_detail']['exception_type']=='APIConnectionError'
    trace=_waktu_tahap_audit_aman(result)['llm_call_trace'][0]
    assert trace['usage_recording_exception_type']=='RuntimeError'
    assert 'private' not in str(trace)


@pytest.mark.parametrize('invalid_after_sql',[False,True])
def test_provider_failure_after_current_data_keeps_result_without_claiming_completion(monkeypatch,invalid_after_sql):
    import httpx
    from openai import APITimeoutError
    error=APITimeoutError(request=httpx.Request('POST','https://provider.invalid'))
    result,_,conn,acquired=run_agent(monkeypatch,provider_error=error,provider_after_sql=True,invalid_after_sql=invalid_after_sql)
    assert result['status']!='OK' and result['failure']['code']=='provider_failure'
    assert result['answer_completion']=={'origin':'current_request','data_available':True,
        'answer_complete':False,'narrative_complete':False,'reason':'provider_failure_after_sql',
        'cleanup_completed':True}
    assert result['sql_final_baris']==[{'n':1}]
    conn.fetch.assert_awaited_once();acquired.__aexit__.assert_awaited_once()


@pytest.mark.parametrize('kind',['initial','metadata','query','cleanup'])
def test_provider_error_does_not_promote_missing_metadata_failed_or_unclean_data(monkeypatch,kind):
    import httpx
    from openai import APITimeoutError
    result,_,_,_=run_agent(monkeypatch,
        provider_error=APITimeoutError(request=httpx.Request('POST','https://provider.invalid')),
        provider_after_sql=kind!='initial',metadata_query=kind=='metadata',
        query_error=kind=='query',release_error=kind=='cleanup')
    assert not result.get('answer_completion')


def test_official_agent_serializes_verified_sql_for_success_and_execution_failure(monkeypatch):
    from app.services.vanna_engine import _percobaan_sql_untuk_audit
    for query_error in [False, True]:
        result, _, conn, _ = run_agent(monkeypatch, query_error=query_error)
        attempt = result['verdict_per_sql'][0]
        assert attempt['sql'] == 'SELECT 1 AS n'
        assert attempt['sql_final_verifier'] == 'SELECT 1 AS n LIMIT 500'
        assert _percobaan_sql_untuk_audit(result)[0]['final_sql'] == 'SELECT 1 AS n LIMIT 500'
        assert conn.fetch.await_args.args[0] == 'SELECT 1 AS n LIMIT 500'


def test_preflight_rejection_and_identical_retry_preserve_final_sql_without_execution(monkeypatch):
    from app.services.vanna_engine import _percobaan_sql_untuk_audit
    result, checker, conn, _ = run_agent(monkeypatch, repeated=True)
    assert len(result['verdict_per_sql']) == 2
    assert result['verdict_per_sql'][1]['duplicate_rejection']
    for attempt in _percobaan_sql_untuk_audit(result):
        assert not attempt['ok'] and attempt['gate'] == 'explain'
        assert attempt['final_sql'] == 'SELECT 1 AS n LIMIT 500'
    checker.assert_awaited_once()
    conn.fetch.assert_not_awaited()
