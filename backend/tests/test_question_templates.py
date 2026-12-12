from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app.main import app
from app.core.security import require_user_role
from app.routers.chat_templates import render_questions, TemplateInput
from app.services.ai_usage import UsageSession, usage_context, attach_usage
from app.services.chat_pipeline import KuotaTokenHabis
from types import SimpleNamespace


def test_variables_are_text_not_sql_or_recursive_substitution():
    assert render_questions(['Penjualan {{tahun}} per {{model}}'], {'tahun':'2024','model':'HR-V {{tahun}}'}) == ['Penjualan 2024 per HR-V {{tahun}}']
    with pytest.raises(HTTPException):
        render_questions(['Data {{tahun}}'], {})
    with pytest.raises(ValueError):
        TemplateInput(name='x',questions=['data {{tahun belum lengkap'])


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def client_pool():
    pool = MagicMock()
    pool.fetch = AsyncMock(return_value=[])
    pool.fetchrow = AsyncMock(return_value=None)
    pool.fetchval = AsyncMock(return_value=50000)
    pool.execute = AsyncMock()
    app.dependency_overrides[require_user_role] = lambda: {'user_id':17,'username':'demo','role':'user','allowed_branches':['TST_01']}
    with patch('app.routers.chat_templates.get_core_pool', AsyncMock(return_value=pool)):
        yield TestClient(app), pool
    app.dependency_overrides.pop(require_user_role, None)


def test_templates_private_and_unknown_owner_returns_404(client_pool):
    client, pool = client_pool
    assert client.get('/chat/templates').status_code == 200
    assert pool.fetch.call_args.args[-1] == 17
    assert client.put('/chat/templates/9',json={'name':'x','questions':['halo']}).status_code == 404
    assert pool.fetchrow.call_args.args[1:3] == (9,17)


def test_run_history_metadata_is_private_and_partial_detection_not_based_on_text(client_pool):
    client,pool=client_pool
    pool.fetch.return_value=[{'id':7,'name':'Report','question_count':3,'completed_count':1,'partial_count':1,'failed_count':1}]
    response=client.get('/chat/template-runs?branch_code=TST_01')
    assert response.status_code==200 and response.json()[0]['partial_count']==1
    sql,*params=pool.fetch.call_args.args
    assert params==[17,'TST_01']
    assert "item->'answer'->'failure'->>'code'='partial_result'" in sql
    assert 'ARRAY_AGG(DISTINCT' in sql
    assert "WHERE r.user_id=$1 AND r.branch_code=$2" in sql
    assert 's.scope_labels' in sql


def test_saved_twenty_question_recurring_template_resolves_again_after_five_months(client_pool):
    import json
    from datetime import date
    from app.services.template_scope import resolve_items as real_resolve
    client,pool=client_pool
    saved={}
    async def row_for_query(sql,*args):
        if sql.startswith('INSERT INTO question_templates'):
            saved.update(id=77,user_id=args[0],name=args[1],questions=args[2],settings=args[3])
        return dict(saved)
    pool.fetchrow.side_effect=row_for_query
    response=client.post('/chat/templates',json={'name':'Recurring 20','questions':['Penjualan per model']*20,
        'settings':{'period':{'kind':'relative','amount':2,'unit':'month','complete':True},'grain':'month'}})
    assert response.status_code==201
    assert json.loads(saved['settings'])['period']['kind']=='relative'
    for today,expected in [(date(2024,3,15),'2024-01-01'),(date(2024,8,15),'2024-06-01')]:
        with patch('app.routers.chat_templates.resolve_items',side_effect=lambda questions,settings:real_resolve(questions,settings,today)):
            preview=client.post('/chat/templates/77/preview',json={'branch_code':'TST_01'})
        assert preview.status_code==200
        assert len(preview.json()['items'])==20
        assert all(item['template_scope']['start']==expected for item in preview.json()['items'])
    assert json.loads(saved['settings'])['period']['start'] is None


def test_run_and_usage_reject_unassigned_branch_before_db(client_pool):
    client, pool = client_pool
    assert client.post('/chat/templates/9/runs',json={'branch_code':'OTHER','variables':{}}).status_code == 403
    assert client.get('/chat/usage?branch_code=OTHER').status_code == 403
    pool.fetchrow.assert_not_awaited()


def test_run_rejects_missing_variable_and_creates_snapshot(client_pool):
    client, pool = client_pool
    pool.fetchrow.side_effect = [
        {'name':'Report','questions':['Penjualan {{tahun}}']},
        {'name':'Report','questions':['Penjualan {{tahun}}']}, {'id':42},
    ]
    assert client.post('/chat/templates/9/runs',json={'branch_code':'TST_01','variables':{}}).status_code == 422
    result = client.post('/chat/templates/9/runs',json={'branch_code':'TST_01','variables':{'tahun':'2024'}})
    assert result.status_code == 201
    item=result.json()['items'][0]
    assert item['question']=='Penjualan 2024' and item['status']=='pending'
    assert item['template_scope']['start'] is None


def test_limits_and_invalid_rates_rejected():
    from app.routers.admin.ai_configs import ManualPricing
    for rates in ({'input_per_million':'NaN','output_per_million':1,'currency':'USD'},
                  {'input_per_million':-1,'output_per_million':1,'currency':'USD'},
                  {'input_per_million':1,'output_per_million':1,'currency':'$'}):
        with pytest.raises(ValueError):
            ManualPricing(**rates)
    with pytest.raises(ValueError):
        TemplateInput(name='x', questions=['halo']*21)


async def _accept_test_reservation(_pool, call):
    call.update(reservation_tokens=None, reservation_cost=None,
                usd_quota_enforced=False, cost=None,
                estimated_tokens=call['input_estimate'])


@pytest.mark.anyio
async def test_fanout_retry_and_failed_calls_not_double_counted():
    pool = SimpleNamespace(execute=AsyncMock())
    session = UsageSession(pool, {'user_id':17}, 'TST_01')
    state = {'remaining_tokens':50000}
    config = {'provider':'fake','model':'fake','manual_pricing':{'input_per_million':'1','output_per_million':'2','currency':'USD'}}
    with patch('app.services.ai_usage.reserve_usage_call',_accept_test_reservation), \
            patch('app.services.ai_usage.daily_usage',AsyncMock(return_value=state)) as daily:
        a,b = await __import__('asyncio').gather(session.begin_call(config,{'messages':['a']}),session.begin_call(config,{'messages':['b']}))
        daily.assert_awaited_once()
        await session.complete_call(a,SimpleNamespace(usage={'prompt_tokens':10,'completion_tokens':5,'total_tokens':15},content='x'))
        await session.complete_call(b,failed=True)
    result = session.summary()
    assert result['reported_tokens']['total'] == 15
    assert result['calls'] == 2 and not result['usage_complete'] and not result['cost_complete']
    assert result['costs'] == [{'currency':'USD','estimated_cost':'0.00002'}]
    token = usage_context.set(session)
    try:
        assert attach_usage({'source':'vanna'})['usage'] == result
    finally:
        usage_context.reset(token)


@pytest.mark.anyio
async def test_usd_quota_stops_before_provider_or_insert():
    pool = SimpleNamespace(execute=AsyncMock())
    session = UsageSession(pool,{'user_id':17},'TST_01')
    state = {'remaining_tokens':None,'daily_cost_remaining_usd':'0.00000000'}
    with patch('app.services.ai_usage.daily_usage',AsyncMock(return_value=state)):
        with pytest.raises(KuotaTokenHabis, match='Anggaran USD') as caught:
            await session.begin_call({}, {})
    assert caught.value.failure_info['code']=='usd_quota_exhausted'
    pool.execute.assert_not_awaited()


@pytest.mark.anyio
async def test_exhausted_quota_stops_before_provider_or_insert():
    pool = SimpleNamespace(execute=AsyncMock())
    session = UsageSession(pool,{'user_id':17},'TST_01')
    with patch('app.services.ai_usage.daily_usage',AsyncMock(return_value={'remaining_tokens':0})):
        with pytest.raises(KuotaTokenHabis, match='bersama'):
            await session.begin_call({}, {})
    pool.execute.assert_not_awaited()


@pytest.mark.anyio
async def test_price_snapshot_survives_admin_changes():
    pool = SimpleNamespace(execute=AsyncMock())
    session = UsageSession(pool,{'user_id':17},'TST_01')
    pricing = {'input_per_million':'1','output_per_million':'2','currency':'USD'}
    with patch('app.services.ai_usage.reserve_usage_call',_accept_test_reservation), \
            patch('app.services.ai_usage.daily_usage',AsyncMock(return_value={'remaining_tokens':10})):
        call = await session.begin_call({'manual_pricing':pricing}, {})
    pricing['input_per_million'] = '100'
    await session.complete_call(call,SimpleNamespace(usage={'prompt_tokens':1000000,'completion_tokens':0},content=''))
    assert session.summary()['costs'][0]['estimated_cost'] == '1'


@pytest.mark.anyio
async def test_quota_checked_outside_sdk_before_generation(monkeypatch):
    from app.services.vanna_engine import _konfigurasi_ai_vanna_sdk
    from app.services.query_failure import public_failure
    pool = SimpleNamespace(execute=AsyncMock())
    session = UsageSession(pool,{'user_id':17},'TST_01')
    with patch('app.services.ai_usage.daily_usage',AsyncMock(return_value={'remaining_tokens':0})):
        with pytest.raises(KuotaTokenHabis) as caught:
            await session.ensure_quota()
    assert public_failure(caught.value.failure_info)['code'] == 'token_quota_exhausted'
    assert caught.value.failure_info['sql_executed'] is False
    assert _konfigurasi_ai_vanna_sdk({'manual_pricing':{'currency':'USD'}})['manual_pricing']['currency'] == 'USD'
    # The pre-Agent check must precede either single-domain or fanout execution.
    import inspect
    import app.services.vanna_engine as engine
    source = "".join(inspect.getsource(f) for f in (  # giliran dipecah per tahap (12 Des 2026)
        engine._jalankan_mode_vanna_sdk, engine._proses_giliran_vanna, engine._jalankan_fanout_vanna, engine._panggil_agent_tunggal, engine._jawab_hasil_tunggal, engine._catat_gagal_giliran_vanna))
    assert source.index('await meter.ensure_quota()') < source.index('async def jalankan_tab')


def test_preview_is_private_unpaid_and_stale_preview_cannot_create_run(client_pool):
    client,pool=client_pool
    pool.fetchrow.return_value={'name':'Test','questions':['Penjualan per model\nurut tertinggi'],'settings':{}}
    payload={'branch_code':'TST_01','variables':{},'settings':{'period':{'kind':'custom','start':'2024-02-29','end':'2024-02-29'},'grain':'day'}}
    preview=client.post('/chat/templates/9/preview',json=payload)
    assert preview.status_code==200
    assert preview.json()['items'][0]['template_scope']['end_exclusive']=='2024-03-01'
    assert pool.fetchrow.call_args.args[1:]==(9,17)
    pool.execute.assert_not_awaited()
    result=client.post('/chat/templates/9/runs',json={**payload,'preview_fingerprint':'stale'})
    assert result.status_code==409
    assert pool.fetchrow.await_count==2


def test_comparison_conflict_blocks_before_run_insert(client_pool):
    client,pool=client_pool
    pool.fetchrow.return_value={'name':'Test','questions':['Bandingkan penjualan 2024 vs 2025'],'settings':{}}
    assert client.post('/chat/templates/9/runs',json={'branch_code':'TST_01','settings':{'period':{'kind':'today'}}}).status_code==422
    assert pool.fetchrow.await_count==1


def test_duplicate_submission_rejected_atomically_without_execution(client_pool):
    client,pool=client_pool
    pool.fetchrow.side_effect=[{'name':'Test','questions':['Penjualan'],'settings':{}},None]
    response=client.post('/chat/templates/9/runs',json={'branch_code':'TST_01','submission_id':'c9733818-cbf9-43b4-87eb-f13b1f32122d'})
    assert response.status_code==409
    assert 'ON CONFLICT' in pool.fetchrow.call_args.args[0]
