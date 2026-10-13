import asyncio
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from app.services.vanna_engine import _muat_agent_vanna_sdk

def test_official_adapter_provider_request_cancels_and_closes_before_return(monkeypatch):
    module=_muat_agent_vanna_sdk();events=[]
    async def scenario():
        started=asyncio.Event()
        class AsyncClient:
            def __init__(self,**kwargs):self.chat=SimpleNamespace(completions=self)
            async def __aenter__(self):return self
            async def __aexit__(self,*_):await asyncio.sleep(.001);events.append('closed')
            async def create(self,**kwargs):
                started.set()
                try:await asyncio.sleep(30)
                finally:events.append('cancelled')
        monkeypatch.setattr('openai.AsyncOpenAI',AsyncClient)
        service=module.buat_layanan_llm_vanna(model='configured-model',api_key='test-not-real')
        monkeypatch.setattr(service,'_build_payload',lambda request:{'model':'configured-model','messages':[]})
        service._client.chat.completions.create=Mock(side_effect=AssertionError('Synchronous provider call must not run'))
        task=asyncio.create_task(module.panggil_llm_vanna_nonblocking(service,object()))
        await asyncio.wait_for(started.wait(),.1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):await task
        assert events==['cancelled','closed']
    asyncio.run(scenario())
