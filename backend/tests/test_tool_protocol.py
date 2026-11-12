"""Official Agent protocol repair from audit13429, not SQL interpretation."""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock,MagicMock
import pytest
from app.services.vanna_engine import _muat_agent_vanna_sdk
from app.services.query_failure import failure,public_failure

_FIXTURE = Path(__file__).parent / 'fixtures/tool-argument-audit-13429.json'
if not _FIXTURE.exists():
    pytest.skip(f'fixture audit {_FIXTURE.name} tidak tersedia (gitignored)',
                allow_module_level=True)

AUDIT=json.loads(_FIXTURE.read_text(encoding='utf8'))


def test_real_malformed_json_reports_transport_failure_without_sql_missing_or_payload_leak():
    from app.services.tool_arguments import argument_issue,argument_feedback
    raw=AUDIT['calls'][0]['arguments']
    issue=argument_issue(raw)
    assert issue['code']=='invalid_json' and issue['position']==len(raw['_raw'])
    message=argument_feedback('run_sql',issue)
    assert 'JSON' in message and 'tingkat teratas' in message
    assert 'missing' not in message and 'SELECT' not in message and 'hjakhir' not in message
    assert 'untt_penjualan' not in str(issue)


@pytest.mark.parametrize('args',[{'_raw':'{"sql":"private"'}, {'value':[]}, {'value':None}])
def test_invalid_envelope_is_not_decoded_or_mutated_into_executable_arguments(args):
    from app.services.tool_arguments import argument_issue
    before=json.dumps(args)
    assert argument_issue(args)
    assert json.dumps(args)==before


def test_valid_native_arguments_are_not_repaired_or_rewritten():
    from app.services.tool_arguments import argument_issue
    assert argument_issue({'sql':'SELECT 1','result_role':'answer'}) is None


def test_too_deep_json_is_a_safe_protocol_error_not_an_uncaught_decoder_exception(monkeypatch):
    from app.services.tool_arguments import argument_issue,argument_feedback
    # The test runner may raise sys.recursionlimit; exercise the decoder's
    # error path without depending on that process-wide test setting.
    monkeypatch.setattr('app.services.tool_arguments.json.loads',MagicMock(side_effect=RecursionError))
    issue=argument_issue({'_raw':'['*1500+'0'+']'*1500})
    assert issue['code']=='invalid_json' and issue['reason']=='nesting_too_deep'
    assert 'terlalu dalam' in argument_feedback('run_sql',issue)


def test_protocol_audit_keeps_safe_identity_without_raw_arguments():
    from app.services.vanna_engine import _waktu_tahap_audit_aman
    audit=_waktu_tahap_audit_aman({'durasi_tahap':{'tool_rejections':[{'tool':'run_sql','kind':'arguments',
        'reason':'JSON invalid','argument_error':{'code':'invalid_json','position':3,'length':4,'_raw':'private payload'}}]}})
    assert audit['tool_rejections'][0]['argument_error']=={'code':'invalid_json','position':3,'length':4}
    assert 'private payload' not in str(audit)


def test_selection_schema_does_not_advertise_metadata_that_it_cannot_accept():
    from app.services.conversation_intent import build_conversation_tool
    tool=build_conversation_tool([],[],[],selection_only=True)
    schema=tool.get_args_schema().model_json_schema()
    assert set(schema['properties'])=={'kind','result_id','answer','supporting_answers'}
    assert 'supporting_answers' not in schema.get('required',[])
    args=tool.get_args_schema().model_validate({'kind':'data_answer','result_id':'r_owned',
        'supporting_answers':[{'result_id':'r_support','answer':'Pemeriksaan mengembalikan 1 baris.'}]})
    assert args.supporting_answers[0].result_id=='r_support'
    with pytest.raises(ValueError):tool.get_args_schema().model_validate({'kind':'data_answer','result_id':'r_owned','request_interpretation':{'periods':['2024']}})


def run(monkeypatch,*,exhaust=False,denied=False,provider_error=False):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    module=_muat_agent_vanna_sdk();requests=[]
    monkeypatch.setattr(module,'PAKAI_KB',False)
    async def provider(_self,request):
        requests.append(request);index=len(requests)-1
        if index and provider_error:
            import httpx
            from openai import APITimeoutError
            raise APITimeoutError(request=httpx.Request('POST','https://provider.invalid'))
        if exhaust:args=AUDIT['calls'][0]['arguments']
        elif index<2:
            args=AUDIT['calls'][index]['arguments']
            if index==1:
                feedback=next(m.content for m in reversed(request.messages) if m.role=='tool')
                assert 'JSON' in feedback and 'sql (missing)' not in feedback
        else:
            if index==2:
                feedback=next(m.content for m in reversed(request.messages) if m.role=='tool')
                assert 'sejajar' in feedback and 'request_interpretation.result_role' in feedback
                args={'sql':AUDIT['calls'][1]['arguments']['sql'],'result_role':'answer'}
            else:return LlmResponse(content='Hasil tersedia sesuai tabel.')
        return LlmResponse(tool_calls=[ToolCall(id=f't{index}',name='run_sql',arguments=args)])
    monkeypatch.setattr(module,'panggil_llm_vanna_async_transport',provider)
    async def verify(sql,*_a,**_kw):
        return ({'ok':False,'gate':'akses','reason':'denied','failure':failure('access_denied','validation','sql_guard',sql_executed=False)}
            if denied else {'ok':True,'detail':{'final_sql':sql+' LIMIT 500'}})
    checker=AsyncMock(side_effect=verify);monkeypatch.setattr('app.services.query_verifier.verify_query',checker)
    conn=SimpleNamespace(fetch=AsyncMock(return_value=[{'jumlah_unit':5,'omzet':350000007.1234}]),execute=AsyncMock())
    tx=MagicMock();tx.__aenter__=AsyncMock(return_value=conn);tx.__aexit__=AsyncMock(return_value=False);conn.transaction=MagicMock(return_value=tx)
    acquired=MagicMock();acquired.__aenter__=AsyncMock(return_value=conn);acquired.__aexit__=AsyncMock(return_value=False)
    pool=SimpleNamespace(acquire=MagicMock(return_value=acquired),release=AsyncMock())
    result=asyncio.run(module.jalankan_satu({},'Penjualan valid Februari hingga Maret 2024',0,{'tables':{}},tenant_pool=pool,
        ai_config={'api_key':'fake','model':'test'},answer_checks_enabled=False,allow_conversation=True))
    return result,checker,conn,requests


def test_malformed_then_misplaced_metadata_can_be_repaired_by_official_agent(monkeypatch):
    result,checker,conn,_=run(monkeypatch)
    assert result['status']=='OK' and result['sql_final_baris']==[{'jumlah_unit':5,'omzet':350000007.1234}]
    checker.assert_awaited_once();conn.fetch.assert_awaited_once()
    assert result['durasi_tahap']['tool_rejections'][0]['argument_error']['code']=='invalid_json'


def test_exhausted_invalid_json_is_an_explicit_protocol_failure_without_sql(monkeypatch):
    result,checker,conn,requests=run(monkeypatch,exhaust=True)
    assert result['status'].startswith('ERROR')
    assert result['failure']['stage']=='tool_arguments' and result['failure']['sql_executed'] is False
    assert result['failure']['cause']=='invalid_tool_arguments'
    assert public_failure(result['failure'])['safe_reason'].endswith('permintaan ini.')
    assert len(requests)==result['max_tool_iterations']
    checker.assert_not_awaited();conn.fetch.assert_not_awaited()
    assert not result.get('answer_completion')


def test_valid_repair_still_has_to_pass_sql_security(monkeypatch):
    result,checker,conn,_=run(monkeypatch,denied=True)
    assert result['failure']['code']=='access_denied'
    checker.assert_awaited_once();conn.fetch.assert_not_awaited()


def test_later_provider_failure_is_not_relabelled_as_argument_exhaustion(monkeypatch):
    result,checker,conn,_=run(monkeypatch,provider_error=True)
    assert result['failure']['code']=='provider_failure'
    checker.assert_not_awaited();conn.fetch.assert_not_awaited()


def test_repaired_social_response_is_not_overwritten_by_an_earlier_json_error(monkeypatch):
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    module=_muat_agent_vanna_sdk();calls=[]
    monkeypatch.setattr(module,'PAKAI_KB',False)
    async def provider(_self,request):
        calls.append(request)
        return LlmResponse(tool_calls=[ToolCall(id=f'social-{len(calls)}',name='respond_to_conversation',
            arguments={'_raw':'{"kind":"greeting"'} if len(calls)==1 else {'kind':'greeting'})])
    monkeypatch.setattr(module,'panggil_llm_vanna_async_transport',provider)
    result=asyncio.run(module.jalankan_satu({},'halo',0,{'tables':{}},tenant_pool=object(),
        ai_config={'api_key':'fake','model':'test'},answer_checks_enabled=False,allow_conversation=True))
    assert result['status']=='OK' and result['conversation_kind']=='greeting' and result['failure'] is None
    assert result['jumlah_sql_dieksekusi']==0 and len(calls)==2
