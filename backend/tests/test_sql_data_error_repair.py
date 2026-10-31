"""Official Agent must retain a data fault instead of substituting another query."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
import asyncpg
import pytest
from app.services.query_failure import from_postgres
from app.services.vanna_engine import _muat_agent_vanna_sdk


def run(monkeypatch, error, *, batch=False, preflight=False):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    module=_muat_agent_vanna_sdk()
    monkeypatch.setattr(module,'PAKAI_KB',False)
    calls=[]
    first="SELECT CAST('S1' AS INTEGER) AS n"
    second="SELECT 'S1' AS n"
    async def provider(_self,request):
        calls.append(request)
        if len(calls)==1:
            tools=[ToolCall(id='original',name='run_sql',arguments={'sql':first})]
            if batch:tools.append(ToolCall(id='replacement',name='run_sql',arguments={'sql':second}))
            return LlmResponse(tool_calls=tools)
        if len(calls)==2:
            return LlmResponse(tool_calls=[ToolCall(id='replacement2',name='run_sql',arguments={'sql':second})])
        return LlmResponse(content='S1')
    monkeypatch.setattr(module,'panggil_llm_vanna_async_transport',provider)
    rejected={'ok':False,'gate':'explain','reason':'native conversion error',
              'failure':from_postgres(error,stage='preflight',sql_executed=False,cleanup_completed=True)}
    def verdict(sql,*args,**kwargs):
        if preflight and 'CAST(' in sql.upper():return rejected
        return {'ok':True,'detail':{'final_sql':sql+' LIMIT 500'}}
    checker=AsyncMock(side_effect=verdict)
    monkeypatch.setattr('app.services.query_verifier.verify_query',checker)
    conn=SimpleNamespace(execute=AsyncMock(),fetch=AsyncMock(side_effect=[error,[{'n':'S1'}],[{'n':'S1'}]]))
    tx=MagicMock();tx.__aenter__=AsyncMock(return_value=conn);tx.__aexit__=AsyncMock(return_value=False)
    conn.transaction=MagicMock(return_value=tx)
    acquired=MagicMock();acquired.__aenter__=AsyncMock(return_value=conn);acquired.__aexit__=AsyncMock(return_value=False)
    pool=SimpleNamespace(acquire=MagicMock(return_value=acquired),release=AsyncMock())
    result=asyncio.run(module.jalankan_satu({},'Cast S1 to integer; do not substitute another calculation.',0,{'tables':{}},
        tenant_pool=pool,ai_config={'api_key':'fake','model':'test'},answer_checks_enabled=False))
    return result,calls,conn,checker,acquired


@pytest.mark.parametrize('batch',[False,True])
def test_native_conversion_stops_repairs_and_same_batch_substitution(monkeypatch,batch):
    result,calls,conn,checker,acquired=run(monkeypatch,asyncpg.InvalidTextRepresentationError('private'),batch=batch)
    assert result['status']!='OK'
    assert result['failure']['cause']=='invalid_value_conversion'
    assert result['failure']['cleanup_completed'] is True
    assert result['sql_final'] is None and result['sql_final_baris']==[]
    assert len(calls)==1 and conn.fetch.await_count==1 and checker.await_count==1
    acquired.__aexit__.assert_awaited_once()


def test_preflight_native_conversion_does_not_execute_an_alternate_query(monkeypatch):
    result,calls,conn,checker,_=run(monkeypatch,asyncpg.InvalidTextRepresentationError('private'),preflight=True)
    assert result['status']!='OK' and result['failure']['stage']=='preflight'
    assert result['failure']['sql_executed'] is False
    assert len(calls)==1 and checker.await_count==1
    conn.fetch.assert_not_awaited()


def test_syntax_errors_remain_repairable_with_answer_checks_disabled(monkeypatch):
    result,calls,conn,_,_=run(monkeypatch,asyncpg.PostgresSyntaxError('syntax'))
    assert result['status']=='OK' and result['failure'] is None
    assert len(calls)>=2 and conn.fetch.await_count==2
