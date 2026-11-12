"""An internal tenant-path error is not evidence of a PostgreSQL failure."""
import asyncio
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock,MagicMock
import asyncpg
import pytest
from app.services.database_source import source_scope
from app.services.database_adapters import TenantDatabaseError
from app.services.query_failure import from_postgres,public_failure,failure

_FIXTURE = Path(__file__).parent / 'fixtures/tenant-failure-audit-13477.json'
if not _FIXTURE.exists():
    pytest.skip(f'fixture audit {_FIXTURE.name} tidak tersedia (gitignored)',
                allow_module_level=True)

ENGINES=['postgresql','mysql','mariadb','sqlserver','clickhouse']


def test_actual_audit_application_fault_keeps_source_distinct_from_legacy_pg_label():
    import json
    from pathlib import Path
    from app.services.query_failure import from_tenant_exception
    record=json.loads((Path(__file__).parent/'fixtures/tenant-failure-audit-13477.json').read_text(encoding='utf8'))
    assert record['source_engine']=='clickhouse' and record['recorded_failure']['component']=='postgresql'
    assert record['recorded_failure']['admin_detail']['exception_type']=='RuntimeError'
    with source_scope({'db_engine':record['source_engine']}):
        fixed=from_tenant_exception(RuntimeError(record['recorded_tool_error']),stage='result_metadata',
            sql_executed=record['recorded_failure']['sql_executed'],cleanup_completed=True)
    assert fixed['component']=='application' and fixed['admin_detail']['source_engine']=='clickhouse'
    assert fixed['cause']=='result_metadata_unavailable'


@pytest.mark.parametrize('engine',ENGINES)
def test_unknown_application_exception_is_not_a_postgres_driver_error(engine):
    from app.services.query_failure import from_tenant_exception
    with source_scope({'db_engine':engine}):
        error=RuntimeError('Metadata hanya tersedia setelah eksekusi terverifikasi; password=secret')
        value=from_tenant_exception(error,stage='result_metadata',sql_executed=True,cleanup_completed=True)
        legacy=from_postgres(error,stage='result_metadata',sql_executed=True,cleanup_completed=True)
    assert value==legacy
    assert value['component']=='application' and value['code']=='application_failure'
    assert value['cause']=='result_metadata_unavailable' and value['stage']=='result_metadata'
    assert value['sql_executed'] is True and value['cleanup_completed'] is True
    assert value['admin_detail']['source_engine']==engine
    assert 'secret' not in str(public_failure(value,admin=True))
    assert 'kolom' in public_failure(value)['safe_reason']


@pytest.mark.parametrize('engine',ENGINES)
@pytest.mark.parametrize('stage,executed',[('preflight',False),('execution',True)])
def test_generic_error_preserves_actual_operation_without_inventing_native_diagnostics(engine,stage,executed):
    from app.services.query_failure import from_tenant_exception
    with source_scope({'db_engine':engine}):
        error=RuntimeError('sql syntax error 42501 in provider private text')
        error.sqlstate='42501'  # A foreign object's attribute is not a PG driver exception.
        value=from_tenant_exception(error,stage=stage,sql_executed=executed)
    assert value['code']==('preflight_unavailable' if stage=='preflight' else 'application_failure')
    assert value['component']=='application' and value['stage']==stage
    assert value['sql_executed']==executed and 'cleanup_completed' not in value
    assert not value['admin_detail'].get('sqlstate')


@pytest.mark.parametrize('engine,native,code',[
    ('mysql',RuntimeError(1142,'private'),'access_denied'),
    ('mariadb',RuntimeError(3024,'private'),'query_timeout'),
    ('sqlserver',RuntimeError('22018','conversion failure (245)'),'sql_invalid'),
    ('clickhouse',RuntimeError('private'),'sql_invalid'),
])
def test_existing_native_failure_identity_and_sqlstate_are_preserved(engine,native,code):
    from app.services.query_failure import from_tenant_exception
    if engine=='clickhouse':native.code=6
    wrapped=TenantDatabaseError(engine,native,executed=True)
    before=deepcopy(wrapped.failure_info)
    value=from_tenant_exception(wrapped,stage='execution',sql_executed=True,cleanup_completed=True)
    assert value['component']==engine and value['code']==code
    assert value['admin_detail']==before['admin_detail'] and wrapped.failure_info==before
    assert value['cleanup_completed'] is True
    if code=='sql_invalid':assert value['cause']=='invalid_value_conversion'


def test_real_postgres_driver_error_keeps_native_category_and_conversion_cause():
    from app.services.query_failure import from_tenant_exception
    for raw,code in [(asyncpg.InvalidTextRepresentationError('private'),'sql_invalid'),
                     (asyncpg.InsufficientPrivilegeError('private'),'access_denied')]:
        value=from_tenant_exception(raw,stage='preflight',sql_executed=False)
        assert value['component']=='postgresql' and value['code']==code
        assert value['admin_detail']['sqlstate']==raw.sqlstate


def test_a_cleanup_failure_is_not_downgraded_to_execution_or_claimed_complete():
    from app.services.query_failure import from_tenant_exception
    error=RuntimeError('private')
    error.failure_info=failure('cleanup_failed','cleanup','tenant_pool',sql_executed=True,cleanup_completed=False)
    value=from_tenant_exception(error,stage='execution',sql_executed=True,cleanup_completed=True)
    assert value['stage']=='cleanup' and value['cleanup_completed'] is False


def fake_pool(*,query_error=None,release_error=None,acquire_error=None):
    conn=SimpleNamespace(prepare=AsyncMock(side_effect=query_error),execute=AsyncMock())
    transaction=MagicMock();transaction.__aenter__=AsyncMock(return_value=conn);transaction.__aexit__=AsyncMock(return_value=False)
    conn.transaction=MagicMock(return_value=transaction)
    pool=SimpleNamespace(acquire=AsyncMock(return_value=conn,side_effect=acquire_error),
        release=AsyncMock(side_effect=release_error))
    return pool,conn


@pytest.mark.parametrize('engine',ENGINES)
def test_executor_metadata_error_is_application_with_confirmed_release(engine):
    from app.services.query_executor import execute_tenant_query
    pool,_=fake_pool(query_error=RuntimeError('private metadata error'))
    with source_scope({'db_engine':engine}):
        with pytest.raises(RuntimeError) as caught:asyncio.run(execute_tenant_query(pool,'SELECT 1 AS n'))
    identity=caught.value.failure_info
    assert identity['component']=='application' and identity['cause']=='result_metadata_unavailable'
    assert identity['sql_executed'] is False and identity['cleanup_completed'] is True
    pool.release.assert_awaited_once()


@pytest.mark.parametrize('operation_error',[False,True])
def test_executor_release_error_keeps_cleanup_failure_and_original_fault(operation_error):
    from app.services.query_executor import execute_tenant_query
    pool,conn=fake_pool(query_error=RuntimeError('metadata private') if operation_error else None,
        release_error=RuntimeError('pool private'))
    if not operation_error:
        conn.prepare.return_value=SimpleNamespace(get_attributes=lambda:[])
        conn.cursor=AsyncMock(return_value=SimpleNamespace(fetch=AsyncMock(return_value=[])))
    with pytest.raises(RuntimeError) as caught:asyncio.run(execute_tenant_query(pool,'SELECT 1 AS n'))
    identity=caught.value.failure_info
    assert identity['code']=='cleanup_failed' and identity['component']=='tenant_pool'
    assert identity['cleanup_completed'] is False and identity['sql_executed']==(not operation_error)
    if operation_error:assert identity['admin_detail']['operation_failure']['cause']=='result_metadata_unavailable'
    assert 'private' not in str(public_failure(identity,admin=True))


def test_executor_connection_failure_has_no_false_query_or_cleanup_evidence():
    from app.services.query_executor import execute_tenant_query
    pool,_=fake_pool(acquire_error=RuntimeError('private connection fault'))
    with pytest.raises(RuntimeError) as caught:asyncio.run(execute_tenant_query(pool,'SELECT 1 AS n'))
    identity=caught.value.failure_info
    assert identity['component']=='application' and identity['sql_executed'] is False
    assert 'cleanup_completed' not in identity
    pool.release.assert_not_awaited()


@pytest.mark.parametrize('engine',ENGINES)
@pytest.mark.parametrize('phase',['acquire','explain'])
def test_verifier_generic_failure_is_application_and_still_fail_closed(engine,phase):
    from app.services.query_verifier import verify_query
    error=RuntimeError('private preflight error')
    conn=SimpleNamespace(fetch=AsyncMock(side_effect=error))
    factory=AsyncMock(return_value=conn,side_effect=error if phase=='acquire' else None)
    schema={'source':{'db_engine':engine,'database':'fixture','schemas':['dbo' if engine=='sqlserver' else 'fixture' if engine in {'mysql','mariadb','clickhouse'} else 'public']},
        'tables':{'sales':{'columns':[{'name':'nomor','type':'String'}]}}}
    verdict=asyncio.run(verify_query('SELECT nomor FROM sales',schema,factory))
    assert verdict['ok'] is False and verdict['gate']=='explain'
    identity=verdict['failure']
    assert identity['component']=='application' and identity['code']=='preflight_unavailable'
    assert identity['sql_executed'] is False and identity['admin_detail']['source_engine']==engine
    assert 'private' not in str(public_failure(identity))


def run_agent_fault(monkeypatch,*,supporting=False,native=False,cleanup_error=False):
    from app.services.vanna_engine import _muat_agent_vanna_sdk
    from vanna.core.llm.models import LlmResponse
    from vanna.core.tool.models import ToolCall
    module=_muat_agent_vanna_sdk();calls=[]
    monkeypatch.setattr(module,'PAKAI_KB',False)
    async def provider(_self,request):
        calls.append(request)
        if supporting and len(calls)==1:
            args={'sql':'SELECT 1 AS jumlah_unit','result_role':'answer'}
        elif len(calls)==(2 if supporting else 1):
            args={'sql':'SELECT nomor FROM facts WHERE 1=0','result_role':'supporting' if supporting else 'answer'}
        else:
            args={'sql':'SELECT 99 AS jumlah_unit','result_role':'answer'}
        return LlmResponse(tool_calls=[ToolCall(id='q'+str(len(calls)),name='run_sql',arguments=args)])
    monkeypatch.setattr(module,'panggil_llm_vanna_async_transport',provider)
    monkeypatch.setattr('app.services.query_verifier.verify_query',AsyncMock(side_effect=lambda sql,*a,**k:{'ok':True,'detail':{'final_sql':sql+' LIMIT 500'}}))
    fault=RuntimeError('Metadata hanya tersedia setelah eksekusi terverifikasi; password=private')
    if native:
        raw=RuntimeError('private native conversion');raw.code=6
        fault=TenantDatabaseError('clickhouse',raw,executed=True)
    conn=SimpleNamespace(fetch=AsyncMock(side_effect=[[{'jumlah_unit':1}],[]] if supporting else [[]]),
        execute=AsyncMock(),prepare=AsyncMock(side_effect=fault))
    tx=MagicMock();tx.__aenter__=AsyncMock(return_value=conn);tx.__aexit__=AsyncMock(return_value=False)
    conn.transaction=MagicMock(return_value=tx)
    acquired=MagicMock();acquired.__aenter__=AsyncMock(return_value=conn)
    acquired.__aexit__=AsyncMock(side_effect=[False,RuntimeError('private cleanup')]) if cleanup_error else AsyncMock(return_value=False)
    pool=SimpleNamespace(acquire=MagicMock(return_value=acquired),release=AsyncMock())
    result=asyncio.run(module.jalankan_satu({},'Data utama dan pemeriksaannya',0,
        {'source':{'db_engine':'clickhouse','database':'fixture','schemas':['fixture']},'tables':{}},tenant_pool=pool,
        ai_config={'api_key':'fake','model':'test'},answer_checks_enabled=False,allow_conversation=True))
    return result,conn,calls


@pytest.mark.parametrize('supporting',[False,True])
@pytest.mark.parametrize('native',[False,True])
def test_terminal_execution_fault_does_not_call_ai_to_replace_sql(monkeypatch,supporting,native):
    result,conn,calls=run_agent_fault(monkeypatch,supporting=supporting,native=native)
    assert len(calls)==(2 if supporting else 1)
    assert conn.fetch.await_count==(2 if supporting else 1)
    if supporting:
        assert result['status']=='PARTIAL' and result['sql_final_baris']==[{'jumlah_unit':1}]
        assert result['failure']['code']=='partial_result' and result['failure']['cause']=='supporting_query_failed'
        original=result['failure']['parts'][0]['failure']
    else:
        assert result['status'].startswith('ERROR') and not result.get('sql_final_baris')
        original=result['failure']
    assert original['code']==('sql_invalid' if native else 'application_failure')
    assert original['component']==('clickhouse' if native else 'application')
    assert original['cleanup_completed'] is True
    assert original['cause']==('invalid_value_conversion' if native else 'result_metadata_unavailable')
    assert 'private' not in str(public_failure(result['failure'],admin=True))


def test_failed_supporting_cleanup_never_becomes_a_safe_partial_success(monkeypatch):
    result,_,calls=run_agent_fault(monkeypatch,supporting=True,cleanup_error=True)
    assert len(calls)==2 and result['status'].startswith('ERROR')
    assert result['failure']['code']=='cleanup_failed' and result['failure']['cleanup_completed'] is False
    assert not result.get('sql_final_baris')


def test_failure_explanation_includes_verified_part_reason_without_technical_payload():
    from app.services.conversation_intent import build_conversation_tool,ConversationResponseArgs
    original=failure('application_failure','result_metadata','application',sql_executed=True,
        cause='result_metadata_unavailable',admin_detail={'raw_sql':'private SQL','password':'private'})
    evidence=failure('partial_result','supporting_query','vanna',sql_executed=True,cause='supporting_query_failed',
        parts=[{'id':'supporting','title':'Pemeriksaan tambahan','failure':original}])
    records=[];tool=build_conversation_tool(records,[],[],failure_context=evidence,question='Kenapa pemeriksaannya gagal?')
    result=asyncio.run(tool.execute(None,ConversationResponseArgs(kind='failure_explanation')))
    assert result.success and 'kolom' in result.result_for_llm and 'Pemeriksaan tambahan' in result.result_for_llm
    assert 'private' not in result.result_for_llm and 'postgresql' not in result.result_for_llm


def test_nested_domain_failure_explains_leaf_reason_without_exposing_raw_payload():
    from app.services.query_failure import failure_explanation_message
    leaf=failure('application_failure','result_metadata','application',cause='result_metadata_unavailable',
        admin_detail={'message':'private driver text'})
    nested=failure('partial_result','supporting_query','vanna',cause='supporting_query_failed',
        parts=[{'title':'Pemeriksaan tambahan','failure':leaf}])
    top=failure('partial_result','fanout','vanna',parts=[{'title':'Servis','failure':nested}])
    text=failure_explanation_message(top)
    assert 'Servis / Pemeriksaan tambahan' in text and 'kolom' in text
    assert 'private' not in text


def test_terminal_tool_feedback_does_not_keep_private_exception_text(monkeypatch):
    result,_,calls=run_agent_fault(monkeypatch)
    assert len(calls)==1
    feedback=result['durasi_tahap'].get('tool_rejections') or []
    assert feedback and 'kolom' in str(feedback)
    assert 'private' not in str(feedback) and 'password=' not in str(feedback)


@pytest.mark.parametrize('code,component,expected',[
    ('application_failure','application','application'),('sql_invalid','clickhouse','database'),
    ('query_timeout','mysql','timeout'),('provider_failure','provider','provider'),
])
def test_saved_failure_kind_follows_evidence_not_a_provider_default(monkeypatch,code,component,expected):
    import json
    from app.services import vanna_engine as engine
    writer=AsyncMock();monkeypatch.setattr(engine,'simpan_pesan',writer)
    error=RuntimeError('private')
    error.failure_evidence=failure(code,'execution',component,sql_executed=True)
    asyncio.run(engine._simpan_konteks_gagal_vanna(object(),42,'Data',{'resolved_question':'Data'},error))
    saved=json.loads(writer.await_args_list[-1].args[-1])
    assert saved['error_kind']==expected and saved['failure']['code']==code
