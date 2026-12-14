from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock,MagicMock,patch
from fastapi.testclient import TestClient
import pytest
from app.main import app
from app.core.security import require_platform_admin, require_company_admin
from app.services.admin_dashboard import dashboard_report,chart_grain,bucket_expression

@pytest.fixture
def anyio_backend(): return 'asyncio'

def test_dashboard_grains_cover_scope_without_truncating_first_thirty_days():
    end=datetime(2026,10,15,tzinfo=timezone.utc)
    assert chart_grain('today',None,end)==('hour',1)
    assert chart_grain('month',None,end)==('day',1)
    assert chart_grain('year',None,end)==('month',1)
    assert chart_grain('all',datetime(2026,1,1,tzinfo=timezone.utc),end)==('month',1)
    grain,stride=chart_grain('all',datetime(1900,1,1,tzinfo=timezone.utc),end)
    assert grain=='year' and stride>=4
    sql,value=bucket_expression(grain,stride)
    assert 'make_date' in sql and value==stride

@pytest.mark.anyio
async def test_dashboard_missing_ledger_is_unknown_not_zero_and_quota_always_today():
    day1,day2=datetime(2026,10,12),datetime(2026,10,13)
    conn=SimpleNamespace(fetchrow=AsyncMock(return_value={'total':3,'success':2,'partial':1,'error':0,'rejected':0,'other':0,'avg_latency_ms':1000,'chat_p95_latency_ms':4200}),
                        fetchval=AsyncMock(return_value=day1.replace(tzinfo=timezone.utc)),fetch=AsyncMock(side_effect=[
        [{'bucket':day1,'total':3,'success':2,'partial':1,'error':0,'rejected':0,'other':0}],
        [{'bucket':day2,'reported_tokens':100,'estimated_tokens':12,'cached_input_tokens':40,'calls':2}],
        [{'bucket':day2,'currency':'USD','estimated_cost':'0.01','unpriced_calls':0}],
        [{'code':'unrecognized secret-like error','count':1}],
        [{'branch_code':'TST_01','branch_name':'Test','is_active':True,'quota':100,'usd_quota':'1.00','reported_tokens':80,'estimated_tokens':30,'unknown_calls':1,'usd_cost':'1.25','usd_unknown_calls':2}],
        [{'branch_code':'TST_01','branch_name':'Test','is_active':True},{'branch_code':'OTHER','branch_name':'Other','is_active':True}],
        [{'code':'C','name':'Company','is_active':True}],
        [{'branch_code':'TST_01','branch_name':'Test','company_name':'Company','total':3,'success':2,'failed':1,
          'chat_avg_latency_ms':1500,'reported_tokens':100,'usd_cost':'0.01','usd_unknown_calls':0}],
    ]))
    now=datetime(2026,10,14,8,tzinfo=timezone.utc)
    with patch('app.services.admin_dashboard.usage_report',AsyncMock(return_value={'summary':{},'daily':[],'history':{}})) as report:
        data=await dashboard_report(conn,'all','TST_01',now,offset=30)
    assert data['activity']['success_rate']==66.7 and data['activity']['partial']==1
    assert data['timeline'][0]['reported_tokens'] is None
    assert data['timeline'][1]['reported_tokens']==100 and data['timeline'][1]['total']==0
    assert data['quotas'][0]['remaining']==0 and data['quotas'][0]['used']==110
    assert data['quotas'][0]['usd_remaining']=='0' and data['quotas'][0]['percentage']==125.0
    assert data['quotas'][0]['usd_cost_complete'] is False
    assert data['reasons']==[{'code':'unknown','count':1}]
    assert len(data['branch_options'])==2
    assert data['scope']['start'] is None and data['quota_scope']['start'].date().day==13
    report.assert_awaited_once_with(conn,'TST_01',None,'all',offset=30,limit=30,now=now)
    assert all(call.args[1]=='TST_01' for call in conn.fetch.call_args_list[:-3])
    # 'Semua' tidak punya periode pembanding; rincian per cabang memakai cakupan yang sama.
    assert data['comparison'] is None
    assert data['activity']['chat_p95_latency_ms']==4200.0
    assert data['branch_breakdown'][0]['success_rate']==66.7 and data['branch_breakdown'][0]['chat_avg_latency_ms']==1500.0
    assert conn.fetch.call_args_list[-1].args[1:]==('TST_01',None,datetime(2026,10,14,17,tzinfo=timezone.utc))

def test_dashboard_validation_and_readonly():
    conn=MagicMock(fetchval=AsyncMock(return_value=1))
    conn.transaction.return_value.__aenter__=AsyncMock()
    conn.transaction.return_value.__aexit__=AsyncMock(return_value=False)
    pool=MagicMock()
    pool.acquire.return_value.__aenter__=AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__=AsyncMock(return_value=False)
    # Admin sistem: perusahaan bebas dipilih, termasuk tidak memilih sama sekali.
    app.dependency_overrides[require_company_admin]=lambda:{
        'role':'admin','user_id':1,'is_platform_admin':True,'companies':[]}
    try:
        with patch('app.routers.admin.ai_metrics.get_core_pool',AsyncMock(return_value=pool)),patch('app.services.admin_dashboard.dashboard_report',AsyncMock(return_value={'scope':{}})) as report:
            client=TestClient(app)
            assert client.get('/admin/ai-metrics/dashboard?period=all&branch_code=TST_01&offset=30').status_code==200
            # Admin sistem tanpa perusahaan: cakupannya seluruh cabang, jadi
            # `branch_codes=None` tetap dikirim eksplisit.
            report.assert_awaited_once_with(conn,'all','TST_01',offset=30,branch_codes=None)
            conn.transaction.assert_called_once_with(isolation='repeatable_read',readonly=True)
            for query in ('period=other','offset=-1'):
                assert client.get('/admin/ai-metrics/dashboard?'+query).status_code==422
            conn.fetchval.return_value=None
            assert client.get('/admin/ai-metrics/dashboard?branch_code=missing').status_code==404
    finally: app.dependency_overrides.pop(require_company_admin,None)
    assert TestClient(app).get('/admin/ai-metrics/dashboard').status_code in (401,403)


def test_periode_pembanding_memakai_bagian_periode_yang_sudah_berjalan():
    from app.services.dashboard_banding import periode_pembanding
    from app.services.usage_reporting import usage_period_bounds
    now=datetime(2026,12,12,9,22,tzinfo=timezone.utc)  # 12 Des 16.22 WIB
    start,end=usage_period_bounds('month',now)
    awal,akhir=periode_pembanding('month',start,end,now)
    assert awal==datetime(2026,10,31,17,tzinfo=timezone.utc)  # 1 Nov 00.00 WIB
    assert akhir==datetime(2026,11,12,9,22,tzinfo=timezone.utc)  # 12 Nov 16.22 WIB
    start,end=usage_period_bounds('today',now)
    assert periode_pembanding('today',start,end,now)==(start-timedelta(days=1),now-timedelta(days=1))
    start,end=usage_period_bounds('year',datetime(2026,1,5,tzinfo=timezone.utc))
    awal,_=periode_pembanding('year',start,end,datetime(2026,1,5,tzinfo=timezone.utc))
    assert awal==datetime(2024,12,31,17,tzinfo=timezone.utc)
    assert periode_pembanding('all',None,end,now) is None
    # Rentang sendiri dibanding rentang sepanjang itu tepat sebelumnya.
    a,b=datetime(2026,12,1,tzinfo=timezone.utc),datetime(2026,12,8,tzinfo=timezone.utc)
    assert periode_pembanding('custom',a,b,now)==(datetime(2026,11,24,tzinfo=timezone.utc),a)
