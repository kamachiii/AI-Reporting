import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.clickhouse_adapter import ClickHouseConnection
from app.services.database_adapters import (
    AdapterConnection,
    ReadOnlyAccountRequired,
    TenantDatabaseError,
)
from app.services.database_source import SourceConfig
from app.services.source_probe import probe_source


def test_sqlserver_elevated_account_has_specific_diagnostic():
    async def run():
        conn = AdapterConnection(SimpleNamespace(config=SourceConfig(db_engine='sqlserver')), None)
        conn.fetchval = AsyncMock(return_value=1)
        conn.fetch = AsyncMock()
        with pytest.raises(TenantDatabaseError) as caught:
            async with conn.transaction(readonly=True):
                pytest.fail('An administrator must not enter the runtime transaction')
        detail = caught.value.failure_info['admin_detail']
        assert detail['account_requirement'] == 'select_only'
        assert detail['permission_reason'] == 'elevated_role'
        conn.fetch.assert_not_awaited()
    asyncio.run(run())


def test_probe_explains_admin_account_without_claiming_readiness(monkeypatch):
    async def run():
        conn = AdapterConnection(SimpleNamespace(config=SourceConfig(db_engine='sqlserver')), None)
        conn.fetchval = AsyncMock(return_value=1)
        class Lease:
            async def __aenter__(self): return conn
            async def __aexit__(self, *args): pass
        manager = SimpleNamespace(get_pool=AsyncMock(return_value=SimpleNamespace(acquire=Lease)))
        monkeypatch.setattr('app.services.source_probe.get_tenant_pool_manager', lambda: manager)
        monkeypatch.setattr('app.services.source_probe.set_query_timeout', AsyncMock())
        result = await probe_source({'db_engine': 'sqlserver'}, schema_loaded=True)
        assert result['status'] == 'connected'
        assert result['failure_code'] == 'access_denied'
        assert result['account_requirement'] == 'select_only'
        assert 'administrator' in result['message']
        assert not result['permissions_ready'] and not result['vanna_ready']
    asyncio.run(run())


def test_clickhouse_probe_reports_each_failed_readiness_requirement(monkeypatch):
    async def run():
        config = SourceConfig(db_engine='clickhouse', db_name='target',
                              connection_options={'tls_mode': 'disable'})
        conn = ClickHouseConnection(SimpleNamespace(config=config), None)
        conn.fetch = AsyncMock(side_effect=[
            [{'name': 'readonly', 'value': '1'},
             {'name': 'join_use_nulls', 'value': '0'},
             {'name': 'max_execution_time', 'value': '0'},
             {'name': 'max_rows_to_read', 'value': '0'},
             {'name': 'max_result_rows', 'value': '100001'},
             {'name': 'max_memory_usage', 'value': '0'}],
            [{'GRANT': 'GRANT SELECT ON other.* TO demo'}],
        ])

        class Lease:
            async def __aenter__(self): return conn
            async def __aexit__(self, *args): pass

        manager = SimpleNamespace(
            get_pool=AsyncMock(return_value=SimpleNamespace(acquire=Lease)))
        monkeypatch.setattr('app.services.source_probe.get_tenant_pool_manager', lambda: manager)
        monkeypatch.setattr('app.services.source_probe.set_query_timeout', AsyncMock())
        result = await probe_source(
            {'db_engine': 'clickhouse', 'db_name': 'target'}, schema_loaded=False)

        assert result['status'] == 'connected'
        assert result['permissions_ready'] is False
        assert result['readiness_issues'] == [
            'join_use_nulls harus 1; saat ini 0.',
            'max_execution_time tidak dibatasi; perlu nilai positif maksimal 30.',
            'max_rows_to_read tidak dibatasi; perlu nilai positif maksimal 2000000.',
            'max_memory_usage tidak dibatasi; perlu nilai positif maksimal 536870912.',
            'Grant harus SELECT langsung hanya ke database sumber dan system.processes.',
        ]
        assert 'max_execution_time' in result['message']
    asyncio.run(run())


def test_object_execute_on_procedure_does_not_pass_select_only_readiness():
    async def run():
        conn=AdapterConnection(SimpleNamespace(config=SourceConfig(db_engine='sqlserver')),None)
        conn.fetchval=AsyncMock(return_value=0)
        async def permissions(sql,*args):
            if "'DATABASE'" in sql:return [{'permission_name':'SHOWPLAN'},{'permission_name':'CONNECT'}]
            if 'sys.objects' in sql:
                assert "'P'" in sql and "'FN'" in sql and "'IF'" in sql and "'TF'" in sql
                assert 'TOP 1' in sql and 'p.permission_name IN (' in sql
                assert sql.count('?') == len(args) and 'EXECUTE' in args
                return [{'object_id':1,'permission_name':'EXECUTE'}]
            return [{'permission_name':'SELECT'}]
        conn.fetch=permissions
        with pytest.raises(ReadOnlyAccountRequired) as caught:
            await conn.check_read_permissions()
        assert caught.value.permission_reason=='object_write_permission'
    asyncio.run(run())


@pytest.mark.parametrize('late_violation',[False,True])
def test_permissions_scan_all_keyset_pages_without_reusing_prior_success(late_violation):
    async def run():
        conn=AdapterConnection(SimpleNamespace(config=SourceConfig(db_engine='sqlserver')),None)
        conn.fetchval=AsyncMock(return_value=0)
        pages=[]
        async def permissions(sql,*args):
            if "'DATABASE'" in sql:return [{'permission_name':'SHOWPLAN'}]
            if 'sys.objects' not in sql:return []
            assert 'TOP 128' in sql and 'o.object_id>?' in sql and 'OUTER APPLY' in sql
            assert sql.count('?')==len(args)
            after=args[1];pages.append(after)
            if after>=257:return []
            if after>=256:return [{'object_id':257,'permission_name':'EXECUTE' if late_violation else None}]
            return [{'object_id':i,'permission_name':None} for i in range(after+1,after+129)]
        conn.fetch=permissions
        if late_violation:
            with pytest.raises(ReadOnlyAccountRequired):await conn.check_read_permissions()
            assert pages==[0,128,256]
        else:
            await conn.check_read_permissions()
            assert pages==[0,128,256,257]
            pages.clear()
            await conn.check_read_permissions()
            assert pages==[0,128,256,257]
    asyncio.run(run())
