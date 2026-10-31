from unittest.mock import AsyncMock,MagicMock,patch
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.security import require_admin_role

@pytest.fixture
def admin_usage():
    conn=MagicMock(fetchval=AsyncMock(return_value=1))
    conn.transaction.return_value.__aenter__=AsyncMock()
    conn.transaction.return_value.__aexit__=AsyncMock(return_value=False)
    pool=MagicMock()
    pool.acquire.return_value.__aenter__=AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__=AsyncMock(return_value=False)
    app.dependency_overrides[require_admin_role]=lambda:{'user_id':1,'role':'admin'}
    with patch('app.routers.admin.ai_metrics.get_core_pool',AsyncMock(return_value=pool)),patch('app.services.usage_reporting.usage_report',AsyncMock(return_value={'summary':{'costs':[]},'daily':[],'history':{}})) as report:
        yield TestClient(app),conn,report
    app.dependency_overrides.pop(require_admin_role,None)

def test_admin_global_and_branch_share_user_report_calculation(admin_usage):
    client,conn,report=admin_usage
    assert client.get('/admin/ai-metrics/usage?period=all').status_code==200
    assert report.call_args.args==(conn,None,None,'all',0,30)
    assert client.get('/admin/ai-metrics/usage?branch_code=TST_01&period=month&offset=30').status_code==200
    assert report.call_args.args==(conn,'TST_01',None,'month',30,30)
    conn.transaction.assert_called_with(isolation='repeatable_read',readonly=True)
    assert conn.fetchval.call_args.args[-1]=='TST_01'

def test_admin_unknown_branch_and_invalid_period_do_not_report(admin_usage):
    client,conn,report=admin_usage
    conn.fetchval.return_value=None
    assert client.get('/admin/ai-metrics/usage?branch_code=missing').status_code==404
    assert client.get('/admin/ai-metrics/usage?period=invalid').status_code==422
    assert client.get('/admin/ai-metrics/usage?limit=101').status_code==422
    assert client.get('/admin/ai-metrics/usage?offset=-1').status_code==422
    report.assert_not_awaited()

def test_admin_usage_requires_auth():
    assert TestClient(app).get('/admin/ai-metrics/usage').status_code in (401,403)
