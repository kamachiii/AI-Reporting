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
    from app.services.vanna_engine import _muat_agent_vanna_sdk
    from app.services.vanna_audit import _waktu_tahap_audit_aman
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


# --- Kebijakan retry provider: paling banyak sekali, dan tidak tanpa batas waktu ---
# Retry diulang untuk kegagalan sesaat, tetapi tidak boleh memperbanyak putaran
# pada penolakan yang pasti dan tidak boleh menghilangkan batas waktu: tanpa
# batas, satu koneksi lambat menggantungkan seluruh jawaban.

@pytest.mark.anyio
@pytest.mark.parametrize("env,harapan_batas,harapan_ulang", [
    ({}, 90.0, 1),
    ({"LLM_CALL_TIMEOUT_SECONDS": "45"}, 45.0, 1),
    ({"LLM_CALL_MAX_RETRIES": "0"}, 90.0, 0),
])
async def test_transport_membatasi_waktu_dan_jumlah_retry(monkeypatch, env, harapan_batas, harapan_ulang):
    from app.services.vanna_engine import _muat_agent_vanna_sdk
    module = _muat_agent_vanna_sdk()
    tercatat = {}

    def klien(**kwargs):
        tercatat.update(kwargs)
        tiruan = AsyncMock()
        tiruan.__aenter__.return_value = tiruan
        tiruan.chat.completions.create.return_value = SimpleNamespace(choices=[], usage=None)
        return tiruan

    for kunci, nilai in env.items():
        monkeypatch.setenv(kunci, nilai)
    monkeypatch.setattr("openai.AsyncOpenAI", klien)
    service = SimpleNamespace(_async_client_config={}, _build_payload=lambda request: {})
    await module.panggil_llm_vanna_async_transport(service, {})
    assert tercatat["timeout"] == harapan_batas
    assert tercatat["max_retries"] == harapan_ulang


@pytest.mark.anyio
async def test_transport_tidak_pernah_tanpa_batas_waktu(monkeypatch):
    """Nilai batas yang tidak masuk akal tidak boleh mematikan batas waktu."""
    from app.services.vanna_engine import _muat_agent_vanna_sdk
    module = _muat_agent_vanna_sdk()
    tercatat = {}

    def klien(**kwargs):
        tercatat.update(kwargs)
        tiruan = AsyncMock()
        tiruan.__aenter__.return_value = tiruan
        tiruan.chat.completions.create.return_value = SimpleNamespace(choices=[], usage=None)
        return tiruan

    for nilai in ("0", "-5", "bukan angka"):
        monkeypatch.setenv("LLM_CALL_TIMEOUT_SECONDS", nilai)
        monkeypatch.setattr("openai.AsyncOpenAI", klien)
        service = SimpleNamespace(_async_client_config={}, _build_payload=lambda request: {})
        await module.panggil_llm_vanna_async_transport(service, {})
        assert isinstance(tercatat["timeout"], float) and tercatat["timeout"] > 0


def test_tulis_cache_anthropic_ditagih_125_persen_input():
    from decimal import Decimal
    from app.services.ai_usage import manual_cost
    pricing = {'input_per_million': '5', 'output_per_million': '25',
               'cached_input_per_million': '0.5', 'currency': 'USD'}
    # 30.000 tulis cache, 2.000 input biasa, 100 output.
    tokens = {'input': 32000, 'output': 100, 'cached_input': 0, 'cache_write_input': 30000}
    assert manual_cost(tokens, pricing) == (Decimal(2000)*5 + Decimal(30000)*Decimal('6.25') + 100*25) / Decimal(1000000)
    # Baca cache: 30.000 x 0,5.
    baca = {'input': 32000, 'output': 100, 'cached_input': 30000, 'cache_write_input': 0}
    assert manual_cost(baca, pricing) == (Decimal(2000)*5 + Decimal(30000)*Decimal('0.5') + 100*25) / Decimal(1000000)
    # Tarif tulis eksplisit menang atas pengali bawaan.
    assert manual_cost(tokens, {**pricing, 'cache_write_input_per_million': '10'}) == (
        Decimal(2000)*5 + Decimal(30000)*10 + 100*25) / Decimal(1000000)
    # Tanpa tulis cache (provider OpenAI-compatible): perhitungan lama tidak berubah.
    lama = {'input': 32000, 'output': 100, 'cached_input': 0}
    assert manual_cost(lama, pricing) == (Decimal(32000)*5 + 100*25) / Decimal(1000000)


def test_laporan_tulis_cache_dibaca_dan_divalidasi():
    from app.services.ai_usage import normalize_cache_write
    assert normalize_cache_write({'cache_creation_tokens': 300}, 1000, 200) == 300
    assert normalize_cache_write({'prompt_tokens': 10}, 1000, 0) == 0
    assert normalize_cache_write({'cache_creation_tokens': 900}, 1000, 200) is None
    assert normalize_cache_write(None, 1000, 0) == 0
