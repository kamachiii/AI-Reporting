"""Official Agent boundary: rejected candidates and pool cleanup evidence."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
import asyncpg
import pytest
from app.services.vanna_engine import _muat_agent_vanna_sdk
from app.services.query_failure import failure

def run_agent(monkeypatch,*,release_error=False,query_error=False,repeated=False):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    module=_muat_agent_vanna_sdk()
    monkeypatch.setattr(module,'PAKAI_KB',False)
    calls=[]
    async def provider(_self,request):
        calls.append(request)
        if len(calls)<= (2 if repeated else 1):
            return LlmResponse(tool_calls=[ToolCall(id=f'query-{len(calls)}',name='run_sql',
                arguments={'sql':'SELECT 1 AS n','sql_note':f'attempt-{len(calls)}'})])
        return LlmResponse(content='Permintaan belum berhasil.')
    monkeypatch.setattr(module,'panggil_llm_vanna_async_transport',provider)
    verdict={'ok':False,'gate':'explain','reason':'estimate exceeded',
        'failure':failure('query_cost_exceeded','preflight','postgresql',sql_executed=False)} if repeated else {
        'ok':True,'detail':{'final_sql':'SELECT 1 AS n LIMIT 500'}}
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
