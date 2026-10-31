import asyncio
from types import SimpleNamespace
import pytest
from app.services.database_adapters import AdapterConnection,TenantDatabaseError
from app.services.database_source import SourceConfig
from app.services.internal_sql import compile_internal_sql


def test_sqlserver_requires_schema_when_login_default_differs():
    async def run():
        conn=AdapterConnection(SimpleNamespace(config=SourceConfig(db_engine='sqlserver',db_schemas=['reporting'])),None)
        async def default(*args):return 'dbo'
        conn.fetchval=default
        with pytest.raises(TenantDatabaseError) as error:await conn._check_schema_resolution('SELECT value FROM fixture_namespace')
        assert error.value.failure_info['admin_detail']['required_qualification']=='reporting'
        await conn._check_schema_resolution('SELECT value FROM reporting.fixture_namespace')
        await conn._check_schema_resolution('WITH x AS (SELECT 1 AS n) SELECT n FROM x')
    asyncio.run(run())


def test_trusted_sqlserver_template_binds_selected_schema_without_touching_ctes():
    sql,params=compile_internal_sql('WITH x AS (SELECT n FROM sales WHERE d >= $1::date) SELECT n FROM x',
        ['2024-01-01'],SourceConfig(db_engine='sqlserver',db_schemas=['reporting']))
    assert 'FROM [reporting].sales' in sql and 'FROM x' in sql
    assert params==['2024-01-01']


def test_sqlserver_resolves_default_schema_before_showplan_is_enabled():
    async def run():
        conn=AdapterConnection(SimpleNamespace(config=SourceConfig(db_engine='sqlserver')),None)
        plan='<ShowPlanXML><StmtSimple StatementSubTreeCost="0.2"><RelOp EstimateRows="3.5"/></StmtSimple></ShowPlanXML>'
        enabled=False
        async def execute(sql):
            nonlocal enabled
            enabled=sql.endswith(' ON')
        async def scalar(sql):return plan if enabled else 'dbo'
        async def fetch(sql):
            await conn._check_schema_resolution(sql)
            return [{'plan':plan}]
        conn.execute=execute
        conn.fetchval=scalar
        conn.fetch=fetch
        await conn.explain_checked('SELECT value FROM fixture_namespace')
        assert conn._sqlserver_default_schema=='dbo'
        assert not enabled
    asyncio.run(run())
