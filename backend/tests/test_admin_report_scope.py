from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from fastapi import HTTPException
from app.services.admin_report_scope import report_bounds, resolve_branches
from app.services.admin_dashboard import chart_grain

@pytest.fixture
def anyio_backend(): return 'asyncio'

def test_custom_range_includes_leap_day_in_wib():
    start,end=report_bounds('custom',date(2024,2,28),date(2024,2,29))
    assert start.isoformat()=='2024-02-27T17:00:00+00:00'
    assert end.isoformat()=='2024-02-29T17:00:00+00:00'
    assert chart_grain('custom',start,end)==('day',1)

@pytest.mark.parametrize('period,start,end',[
    ('custom',None,None),('custom',date(2024,3,1),date(2024,2,1)),
    ('month',date(2024,1,1),date(2024,1,2)),('custom',date(9999,1,1),date(9999,12,31))])
def test_bad_ranges_are_not_silently_replaced(period,start,end):
    with pytest.raises(HTTPException): report_bounds(period,start,end)

@pytest.mark.anyio
async def test_company_and_subset_are_intersected_and_duplicates_not_counted():
    conn=SimpleNamespace(fetchval=AsyncMock(return_value=1),fetch=AsyncMock(return_value=[{'code':'A'},{'code':'B'}]))
    assert await resolve_branches(conn,'C')==['A','B']
    assert await resolve_branches(conn,'C',['B','B'])==['B']
    with pytest.raises(HTTPException): await resolve_branches(conn,'C',['OUTSIDE'])
    conn.fetch.return_value=[]
    assert await resolve_branches(conn,'C')==[]
    assert await resolve_branches(conn) is None
    conn.fetchval.return_value=None
    with pytest.raises(HTTPException): await resolve_branches(conn,'missing')

def test_custom_grain_uses_requested_range_even_when_records_are_sparse():
    start=datetime(2024,1,1,tzinfo=timezone.utc)
    assert chart_grain('custom',start,datetime(2024,12,1,tzinfo=timezone.utc))==('month',1)

@pytest.mark.anyio
async def test_usage_applies_empty_or_multiple_branches_to_every_query():
    from app.services.usage_reporting import usage_report
    for selected in ([],['A','B']):
        conn=SimpleNamespace(fetchrow=AsyncMock(return_value={'unknown_calls':0,'total_days':0}),fetch=AsyncMock(return_value=[]))
        bounds=report_bounds('custom',date(2024,1,1),date(2024,1,31))
        await usage_report(conn,None,None,'custom',bounds=bounds,branch_codes=selected)
        for call in [conn.fetchrow.call_args,*conn.fetch.call_args_list]:
            assert 'branch_code=ANY($1)' in call.args[0]
            assert call.args[1:4]==(selected,*bounds)

def test_dashboard_and_log_share_company_subset_and_invalid_range_validation():
    from unittest.mock import MagicMock,patch
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.security import require_platform_admin, require_company_admin
    conn=MagicMock(fetchval=AsyncMock(return_value=1),fetch=AsyncMock(return_value=[{'code':'A'},{'code':'B'}]))
    conn.transaction.return_value.__aenter__=AsyncMock()
    conn.transaction.return_value.__aexit__=AsyncMock(return_value=False)
    pool=MagicMock(fetchval=conn.fetchval,fetch=conn.fetch)
    pool.acquire.return_value.__aenter__=AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__=AsyncMock(return_value=False)
    identitas={'role':'admin','user_id':1,'is_platform_admin':True,'companies':[]}
    app.dependency_overrides[require_company_admin]=lambda:identitas
    app.dependency_overrides[require_platform_admin]=lambda:identitas
    try:
        with patch('app.routers.admin.ai_metrics.get_core_pool',AsyncMock(return_value=pool)),patch('app.services.admin_dashboard.dashboard_report',AsyncMock(return_value={})) as report:
            client=TestClient(app)
            query='period=custom&date_from=2024-02-01&date_to=2024-02-29&company_code=C&branch_codes=A&branch_codes=A'
            assert client.get('/admin/ai-metrics/dashboard?'+query).status_code==200
            assert report.call_args.kwargs['branch_codes']==['A']
            assert report.call_args.kwargs['company_code']=='C'
            assert client.get('/admin/ai-metrics/dashboard?period=custom').status_code==400
            assert client.get('/admin/ai-metrics/dashboard?company_code=C&branch_codes=OUTSIDE').status_code==400
        conn.fetch.side_effect=[[{'code':'A'},{'code':'B'}],[]]
        with patch('app.routers.admin.audit_logs.get_core_pool',AsyncMock(return_value=pool)):
            assert client.get('/admin/audit-logs?company_code=C&branch_codes=B').status_code==200
        sql,args=conn.fetch.call_args.args[0],conn.fetch.call_args.args[1:]
        assert 'al.branch_code = ANY($1::text[])' in sql and args[0]==['B']
    finally:
        app.dependency_overrides.pop(require_company_admin,None)
        app.dependency_overrides.pop(require_platform_admin,None)
