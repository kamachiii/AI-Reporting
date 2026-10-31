from decimal import Decimal
from app.services.ai_usage import normalize_cached_input, manual_cost


def test_dashboard_two_calls_keep_total_and_discount_cache():
    pricing = dict(input_per_million='0.18',output_per_million='0.75',cached_input_per_million='0.0035',currency='USD')
    a = dict(input=4573+21504,output=406,cached_input=21504)
    b = dict(input=21530,output=629,cached_input=0)
    assert a['input']+a['output']+b['input']+b['output'] == 48642
    assert manual_cost(a,pricing)+manual_cost(b,pricing) == Decimal('0.005550054')


def test_missing_cache_not_zero_and_conflicting_fields_unknown():
    assert normalize_cached_input({},100) is None
    assert normalize_cached_input({'cached_tokens':0},100) == 0
    assert normalize_cached_input({'prompt_tokens_details':{'cached_tokens':70}},100) == 70
    assert normalize_cached_input({'cached_tokens':70,'prompt_tokens_details':{'cached_tokens':70}},100) == 70
    for raw in ({'cached_tokens':101},{'cached_tokens':-1},{'cached_tokens':True},
                {'cached_tokens':70,'prompt_tokens_details':{'cached_tokens':60}}):
        assert normalize_cached_input(raw,100) is None


def test_no_cache_tariff_falls_back_to_input_and_zero_is_a_valid_tariff():
    tokens = dict(input=100,output=10,cached_input=70)
    pricing = dict(input_per_million='1',output_per_million='2',currency='USD')
    assert manual_cost(tokens,pricing) == Decimal('0.00012')
    assert manual_cost(tokens,{**pricing,'cached_input_per_million':'0'}) == Decimal('0.00005')


import pytest
from types import SimpleNamespace
from unittest.mock import AsyncMock

@pytest.fixture
def anyio_backend():return "asyncio"

@pytest.mark.anyio
@pytest.mark.parametrize('raw,expected',[({'cached_tokens':70},70),({'prompt_tokens_details':{'cached_tokens':70}},70),({'cached_tokens':0},0),({},None),({'cached_tokens':101},None)])
async def test_official_transport_preserves_cache_and_safe_audit(monkeypatch,raw,expected):
    from app.services.vanna_engine import _muat_agent_vanna_sdk, _waktu_tahap_audit_aman
    module=_muat_agent_vanna_sdk()
    client=AsyncMock()
    client.__aenter__.return_value=client
    client.chat.completions.create.return_value=SimpleNamespace(choices=[],usage={'prompt_tokens':100,'completion_tokens':10,'total_tokens':110,**raw})
    monkeypatch.setattr('openai.AsyncOpenAI',lambda **kwargs:client)
    service=SimpleNamespace(_async_client_config={},_build_payload=lambda request:{})
    response=await module.panggil_llm_vanna_async_transport(service,{})
    assert response.usage.get('cached_tokens')==expected
    timing={}
    module.catat_penggunaan_token_llm(timing,response)
    assert _waktu_tahap_audit_aman({'durasi_tahap':timing})['llm_per_call_usage'][0].get('cached_tokens')==expected
