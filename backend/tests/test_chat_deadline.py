import asyncio
from unittest.mock import AsyncMock,Mock
import pytest
from fastapi.testclient import TestClient
from app.services.chat_deadline import run_chat_operation, ChatRequestTimeout, ChatClientDisconnected,track_request_context,request_state


def test_fast_result_cancels_disconnect_listener_without_hanging():
    async def scenario():
        stopped=[]
        async def receive():
            try:await asyncio.sleep(30)
            finally:stopped.append(True)
        request=Mock(receive=receive)
        async def work():await asyncio.sleep(.002);return 7
        assert await run_chat_operation(work(),timeout_seconds=1,request=request)==7
        assert stopped==[True]
    asyncio.run(scenario())


@pytest.mark.parametrize('kind',['timeout','disconnect','caller_cancelled'])
def test_aborted_work_is_cancelled_and_cleanup_is_awaited(kind):
    async def scenario():
        stopped=[]
        async def work():
            try:await asyncio.sleep(30)
            finally:await asyncio.sleep(.001);stopped.append(True)
        async def receive():await asyncio.sleep(.005);return {'type':'http.disconnect'}
        task=asyncio.create_task(run_chat_operation(work(),timeout_seconds=.01 if kind=='timeout' else 1,
            request=Mock(receive=receive) if kind=='disconnect' else None))
        if kind=='caller_cancelled':await asyncio.sleep(.005);task.cancel()
        expected={'timeout':ChatRequestTimeout,'disconnect':ChatClientDisconnected,'caller_cancelled':asyncio.CancelledError}[kind]
        with pytest.raises(expected):await task
        assert stopped==[True]
    asyncio.run(scenario())

def test_failed_cleanup_is_not_reported_as_completed_cancellation():
    from app.services import chat_deadline
    async def scenario():
        async def work():
            try:await asyncio.sleep(30)
            finally:raise RuntimeError('connection cleanup failed')
        with pytest.raises(RuntimeError,match='pembersihan'):
            await run_chat_operation(work(),timeout_seconds=.005)
    asyncio.run(scenario())


def test_runtime_budget_is_authenticated_and_has_transport_grace(monkeypatch):
    from app.main import app
    from app.core.security import require_user_role
    from app.core.config import settings
    monkeypatch.setattr(settings,'chat_request_timeout_seconds',10)
    monkeypatch.setattr(settings,'vanna_answer_checks_enabled',True)
    monkeypatch.setattr(settings,'vanna_native_context_enabled',False)
    app.dependency_overrides[require_user_role]=lambda:{'user_id':1}
    try:
        response=TestClient(app).get('/chat/runtime-config')
        assert response.status_code==200 and response.json()=={'request_timeout_seconds':10,'client_timeout_seconds':40,
            'answer_checks_enabled':True,'sql_security_checks_enabled':True,'native_context_enabled':False}
    finally:app.dependency_overrides.clear()


def test_sse_disconnect_awaits_async_cleanup_before_audit(monkeypatch):
    """Exercise StreamingResponse cancellation through the real middleware."""
    import json
    from app.main import app
    from app.routers import chat
    from app.services import chat_anggaran
    from app.core.security import require_user_role
    from app.services import vanna_engine,chat_pipeline
    done=[];audit=AsyncMock();save=AsyncMock()
    monkeypatch.setattr(chat,'get_core_pool',AsyncMock(return_value=object()))
    monkeypatch.setattr(chat,'cek_rate_limit',AsyncMock(return_value=None))
    monkeypatch.setattr(chat_pipeline,'tulis_audit',audit)
    monkeypatch.setattr(vanna_engine,'_simpan_konteks_gagal_vanna',save)
    async def work(*args,lapor=None,**kwargs):
        track_request_context({'periods':['2024']})
        await lapor({'jenis':'status','pesan':'disconnect probe'})
        try:await asyncio.sleep(30)
        finally:
            await asyncio.sleep(.01)
            done.append(True)
    monkeypatch.setattr(vanna_engine,'jalankan_mode_vanna',work)
    app.dependency_overrides[require_user_role]=lambda:{'user_id':1,'allowed_branches':['TST_01'],'role':'user'}
    async def scenario():
        ready=asyncio.Event();received=False
        body=json.dumps({'question':'pembelian 2024','branch_code':'TST_01','mode':'vanna','conversation_id':5}).encode()
        async def receive():
            nonlocal received
            if not received:
                received=True
                return {'type':'http.request','body':body,'more_body':False}
            await ready.wait()
            return {'type':'http.disconnect'}
        async def send(event):
            if b'disconnect probe' in event.get('body',b''):ready.set()
        scope={'type':'http','asgi':{'version':'3.0','spec_version':'2.0'},'http_version':'1.1',
               'method':'POST','scheme':'http','path':'/chat/query-stream','raw_path':b'/chat/query-stream',
               'query_string':b'','root_path':'','headers':[(b'content-type',b'application/json'),(b'host',b'localhost')],
               'server':('127.0.0.1',8000),'client':('127.0.0.1',12345),'state':{}}
        await asyncio.wait_for(app(scope,receive,send),2)
        assert done==[True]
        assert audit.await_count==1 and save.await_count==1
    try:asyncio.run(scenario())
    finally:app.dependency_overrides.clear()
    assert TestClient(app).get('/chat/runtime-config').status_code in (401,403)


@pytest.mark.parametrize('value',[0,601,float('inf'),float('nan')])
def test_invalid_server_budget_is_rejected(value):
    from app.core.config import Settings
    from pydantic import ValidationError
    with pytest.raises(ValidationError):Settings(chat_request_timeout_seconds=value)


@pytest.mark.parametrize('enabled',[False,True])
@pytest.mark.parametrize('items',[None,[]])
def test_kb_tool_flag_is_authoritative_while_prompt_context_is_preserved(monkeypatch,enabled,items):
    from app.services.vanna_engine import _muat_agent_vanna_sdk
    module=_muat_agent_vanna_sdk();tool=Mock();enhancer=Mock(return_value='prompt-context')
    monkeypatch.setattr(module.kit,'pasang_kb_injector',tool)
    monkeypatch.setattr(module.kit,'buat_enhancer',enhancer)
    assert module.configure_kb_context(object(),[],kb_tool_enabled=enabled,runtime_kb=items)=='prompt-context'
    assert tool.call_count==int(enabled)
    assert enhancer.call_count==1 and enhancer.call_args.kwargs['runtime_items'] is items


def test_timeout_retains_resolved_request_context_and_writes_audit(monkeypatch):
    from app.routers import chat
    from app.services import chat_anggaran
    core=object();spec={'periods':['2024'],'reference':{'query_id':9,'operation':'explain_previous_result'}}
    save=AsyncMock();audit=AsyncMock()
    monkeypatch.setattr(chat.settings,'chat_request_timeout_seconds',.01)
    monkeypatch.setattr('app.services.vanna_engine._simpan_konteks_gagal_vanna',save)
    monkeypatch.setattr('app.services.chat_pipeline.tulis_audit',audit)
    async def work():track_request_context(spec);await asyncio.sleep(30)
    payload=chat.ChatQueryRequest(question='kenapa?',branch_code='TST_01',mode='vanna',conversation_id=5)
    with pytest.raises(ChatRequestTimeout):asyncio.run(chat_anggaran.jalankan_dengan_anggaran(work(),core,payload,{'user_id':1}))
    assert save.await_args.args[3]==spec
    assert audit.await_args.kwargs['ai_json_filter']['request_context']==spec


@pytest.mark.parametrize('stream',[False,True])
def test_rest_and_sse_deadlines_return_error_after_cleanup_and_audit(monkeypatch,stream):
    from app.main import app
    from app.routers import chat
    from app.services import chat_anggaran
    from app.core.security import require_user_role
    from app.services import vanna_engine,chat_pipeline
    done=[];core=object();audit=AsyncMock();save=AsyncMock()
    monkeypatch.setattr(chat,'get_core_pool',AsyncMock(return_value=core))
    monkeypatch.setattr(chat.settings,'chat_request_timeout_seconds',.02)
    monkeypatch.setattr(chat_pipeline,'tulis_audit',audit)
    monkeypatch.setattr(vanna_engine,'_simpan_konteks_gagal_vanna',save)
    monkeypatch.setattr(chat,'cek_rate_limit',AsyncMock(return_value=None))
    async def work(*args,lapor=None,**kwargs):
        track_request_context({'periods':['2024'],'resolved_question':'pembelian 2024'})
        if lapor:await lapor({'jenis':'status','pesan':'Menguji deadline'})
        try:await asyncio.sleep(30)
        finally:done.append(True)
    monkeypatch.setattr(vanna_engine,'jalankan_mode_vanna',work)
    app.dependency_overrides[require_user_role]=lambda:{'user_id':1,'allowed_branches':['TST_01'],'role':'user'}
    try:
        response=TestClient(app).post('/chat/query-stream' if stream else '/chat/query',json={'question':'pembelian 2024','branch_code':'TST_01','mode':'vanna'})
        if stream:
            assert response.status_code==200 and '"status": 504' in response.text
            assert response.text.count('"jenis": "galat"')==1 and '"jenis": "selesai"' not in response.text
        else:assert response.status_code==504
        assert done==[True] and audit.await_count==1
        assert save.await_args.args[3]['periods']==['2024']
    finally:app.dependency_overrides.clear()
