from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.security import require_user_role
from app.services.usage_reporting import usage_period_bounds, usage_report


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.mark.parametrize('period,expected',[
    ('today','2026-10-12T17:00:00+00:00'),
    ('month','2026-09-30T17:00:00+00:00'),
    ('year','2025-12-31T17:00:00+00:00'),
    ('7_days','2026-10-06T17:00:00+00:00'),
    ('all',None),
])
def test_calendar_ranges_use_wib_and_inclusive_today(period,expected):
    start,end=usage_period_bounds(period,datetime(2026,10,13,8,tzinfo=timezone.utc))
    assert (start.isoformat() if start else None)==expected
    assert end.isoformat()=='2026-10-13T17:00:00+00:00'


def test_calendar_boundaries_leap_year_and_local_year_rollover():
    start,end=usage_period_bounds('month',datetime(2024,2,29,8,tzinfo=timezone.utc))
    assert start.isoformat()=='2024-01-31T17:00:00+00:00'
    assert end.isoformat()=='2024-02-29T17:00:00+00:00'
    start,_=usage_period_bounds('year',datetime(2025,12,31,17,tzinfo=timezone.utc))
    assert start.isoformat()=='2025-12-31T17:00:00+00:00'
    with pytest.raises(ValueError):
        usage_period_bounds('unknown')


def fake_connection(total_days=120):
    conn=SimpleNamespace(fetchrow=AsyncMock(return_value={
        'total_days':total_days,'unknown_calls':1,'reported_tokens':48642,
        'estimated_tokens':500,'cached_input_tokens':21504}),fetch=AsyncMock())
    conn.fetch.side_effect=[
        [{'currency':'USD','estimated_cost':'0.005550054','saved_cost':'0.003795456',
          'extra_cache_cost':'0','cache_priced_calls':2}],
        [{'date':date(2026,10,13),'reported_tokens':48642,'estimated_tokens':0,'unknown_calls':0}],
        [{'date':date(2026,10,13),'currency':'USD','estimated_cost':'0.005550054'}],
    ]
    return conn


@pytest.mark.anyio
async def test_all_history_paginates_rows_but_summary_keeps_whole_scope():
    conn=fake_connection()
    report=await usage_report(conn,'TST_01',17,'all',offset=50,limit=50)
    assert report['history']['total_days']==120 and report['history']['has_more']
    assert report['summary']['reported_tokens']==48642
    assert not report['summary']['usage_complete']
    assert report['summary']['costs'][0]['saved_cost']=='0.003795456'
    assert conn.fetchrow.call_args.args[1:3]==('TST_01',None)
    assert conn.fetchrow.call_args.args[-1]==17
    assert conn.fetch.call_args_list[1].args[-2:]==(50,50)
    assert conn.fetch.call_args_list[2].args[-1]==[date(2026,10,13)]
    saving_sql=conn.fetch.call_args_list[0].args[0]
    assert 'pricing_snapshot' in saving_sql and 'ai_configs' not in saving_sql
    assert "cache_pricing_mode='discount'" in saving_sql
    assert 'extra_cache_cost' in saving_sql


@pytest.mark.anyio
async def test_empty_history_does_not_request_costs_for_unknown_dates():
    conn=SimpleNamespace(fetchrow=AsyncMock(return_value={'total_days':0,'unknown_calls':0}),
                         fetch=AsyncMock(side_effect=[[],[]]))
    report=await usage_report(conn,'TST_01',17,'month')
    assert report['daily']==[] and report['daily_costs']==[]
    assert not report['history']['has_more']
    assert conn.fetch.await_count==2


@pytest.fixture
def usage_client():
    pool=MagicMock()
    conn=MagicMock()
    pool.acquire.return_value.__aenter__=AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__=AsyncMock()
    conn.transaction.return_value.__aenter__=AsyncMock()
    conn.transaction.return_value.__aexit__=AsyncMock()
    app.dependency_overrides[require_user_role]=lambda: {
        'user_id':17,'role':'user','username':'test','allowed_branches':['TST_01']}
    with patch('app.routers.chat_templates.get_core_pool',AsyncMock(return_value=pool)), \
         patch('app.services.ai_usage.daily_usage',AsyncMock(return_value={'remaining_tokens':0})), \
         patch('app.services.usage_reporting.usage_report',AsyncMock(return_value={'daily':[],'daily_costs':[]})) as report:
        yield TestClient(app),conn,report
    app.dependency_overrides.pop(require_user_role,None)


def test_usage_endpoint_uses_readonly_consistent_snapshot_and_default_compatible(usage_client):
    client,conn,report=usage_client
    response=client.get('/chat/usage?branch_code=TST_01')
    assert response.status_code==200
    assert response.json()['today']['remaining_tokens']==0
    conn.transaction.assert_called_once_with(readonly=True,isolation='repeatable_read')
    assert report.call_args.args==(conn,'TST_01',17,'7_days',0,50)


def test_usage_endpoint_keeps_branch_authorization_with_new_periods(usage_client):
    client,conn,report=usage_client
    assert client.get('/chat/usage?branch_code=OTHER&period=all').status_code==403
    conn.transaction.assert_not_called()
    report.assert_not_awaited()


@pytest.mark.parametrize('params',['period=invalid','offset=-1','limit=0','limit=101'])
def test_invalid_history_parameters_rejected_before_queries(usage_client,params):
    client,conn,report=usage_client
    assert client.get(f'/chat/usage?branch_code=TST_01&{params}').status_code==422
    report.assert_not_awaited()
