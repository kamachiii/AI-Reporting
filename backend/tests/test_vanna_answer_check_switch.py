"""Answer checks may be off locally; SQL security and execution remain mandatory."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
import pytest
from app.services import vanna_engine
from app.core.config import Settings


def test_answer_check_setting_is_explicit_boolean_and_safe_default(monkeypatch):
    monkeypatch.delenv('VANNA_ANSWER_CHECKS_ENABLED',raising=False)
    assert Settings().vanna_answer_checks_enabled is True
    monkeypatch.setenv('VANNA_ANSWER_CHECKS_ENABLED','false')
    assert Settings().vanna_answer_checks_enabled is False


def test_disabled_answer_checks_still_call_security_and_explain(monkeypatch):
    module=vanna_engine._muat_agent_vanna_sdk()
    security=AsyncMock(return_value={'ok':True,'detail':{'final_sql':'SELECT 1 LIMIT 500'}})
    monkeypatch.setattr('app.services.query_verifier.verify_query',security)
    verifier=module.PenghubungVerifier({}, {'tables':{}},tenant_pool=object(),
        result_shape_question='penjualan 2024 per model',sql_contract='service_20k',
        request_spec={'ranking':{'count':10},'periods':['2024','2025']},answer_checks_enabled=False)
    result=asyncio.run(verifier.verifikasi('SELECT 1'))
    assert result['ok'] is True
    security.assert_awaited_once()


@pytest.mark.parametrize('sql',['DELETE FROM permitted','SELECT id FROM forbidden','SELECT pg_sleep(1)'])
def test_disabled_answer_checks_never_disable_sql_security(monkeypatch,sql):
    module=vanna_engine._muat_agent_vanna_sdk()
    # Real offline guard runs; rejected queries never reach EXPLAIN.
    conn=SimpleNamespace(fetch=AsyncMock(),execute=AsyncMock())
    pool=SimpleNamespace(acquire=AsyncMock(return_value=conn),release=AsyncMock())
    verifier=module.PenghubungVerifier({}, {'tables':{'permitted':{'columns':[{'name':'id','type':'integer'}]}}},
        tenant_pool=pool,result_shape_question='penjualan 2024 per model',answer_checks_enabled=False)
    result=asyncio.run(verifier.verifikasi(sql))
    assert result['ok'] is False and result['gate'] not in ('intent','ambiguity')
    conn.fetch.assert_not_awaited()


def test_platform_rejects_global_security_bypass(monkeypatch):
    module=vanna_engine._muat_agent_vanna_sdk()
    monkeypatch.setattr(module,'PAKAI_VERIFIER',False)
    with pytest.raises(RuntimeError,match='Pengaman SQL platform'):
        asyncio.run(module.jalankan_satu({},'penjualan',0,{'tables':{}},tenant_pool=object(),answer_checks_enabled=False))


@pytest.mark.parametrize('tool_name',['run_sql','diagnose_previous_result'])
def test_native_vanna_does_not_force_result_blockers_when_off(monkeypatch,tool_name):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    from vanna.integrations.openai import OpenAILlmService
    module=vanna_engine._muat_agent_vanna_sdk()
    monkeypatch.setattr(module,'PAKAI_KB',False)
    from app.services.previous_result_context import previous_result_context
    previous=previous_result_context({'source':'vanna','question':'jumlah penjualan 2024','sql':'SELECT COUNT(*) AS n FROM untt_penjualan',
        'columns':['n'],'rows':[[0]],'row_count':1}) if tool_name=='diagnose_previous_result' else None
    calls=[]
    async def provider(_self,request):
        calls.append(request)
        if len(calls)==1:
            args={'sql':'SELECT 1 AS n'}
            if previous:args['tab_id']=previous['tabs'][0]['id']
            return LlmResponse(tool_calls=[ToolCall(id='query',name=tool_name,arguments=args)])
        return LlmResponse(content='Data tersedia pada hasil query.')
    monkeypatch.setattr(module,'panggil_llm_vanna_async_transport',provider)
    security=AsyncMock(return_value={'ok':True,'detail':{'final_sql':'SELECT 1 AS n LIMIT 500'}})
    monkeypatch.setattr('app.services.query_verifier.verify_query',security)
    monkeypatch.setattr('app.services.result_shape_guard.unrequested_result_limit_error',lambda *_:pytest.fail('answer check ran'))
    monkeypatch.setattr('app.services.result_shape_guard.service_package_result_error',lambda *_:pytest.fail('answer check ran'))
    conn=SimpleNamespace(fetch=AsyncMock(return_value=[{'n':1}]),execute=AsyncMock())
    acquired=MagicMock()
    acquired.__aenter__=AsyncMock(return_value=conn)
    acquired.__aexit__=AsyncMock(return_value=False)
    conn.transaction=MagicMock(return_value=acquired)
    pool=SimpleNamespace(acquire=MagicMock(return_value=acquired),release=AsyncMock())
    result=asyncio.run(module.jalankan_satu({},'mekanik terbaik berdasarkan jumlah kunjungan 2024',0,{'tables':{}},tenant_pool=pool,
        ai_config={'api_key':'fake','model':'test'},allow_conversation=True,
        intent_question='mekanik terbaik berdasarkan jumlah kunjungan 2024',answer_checks_enabled=False,
        previous_result=previous,current_question='kok bisa nol?'))
    assert result['jumlah_sql_dieksekusi']==1
    if tool_name=='run_sql':assert result['status']=='OK'
    else:
        # A diagnosis ran successfully with semantic checks OFF, but a raw
        # diagnosis table is not the requested main answer or an explanation.
        assert result['status']=='ERROR: Answer result not selected'
        assert result['sql_final'] is None
        assert result['failure']['stage']=='answer_selection'
    assert result['answer_checks_enabled'] is False and result['verifier_aktif'] is True
    assert result['jumlah_ditolak_verifier']==0 and len(calls)==2
    security.assert_awaited_once()
