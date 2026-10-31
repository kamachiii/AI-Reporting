"""Bind detection must inspect native SQL, not punctuation inside values."""
from unittest.mock import AsyncMock
import pytest
from app.services.database_source import source_scope
from app.services.query_executor import execute_tenant_query,ExecutorError


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.mark.anyio
@pytest.mark.parametrize('engine,sql', [
    ('postgresql',"SELECT '$1 ? @x' AS label"),
    ('postgresql',"SELECT $$literal $1 ?$$ AS label"),
    ('mysql',"SELECT '(^|[^0-9])20[.,]?000([^0-9]|$)' AS pattern"),
    ('mariadb',"SELECT '(^|[^0-9])20[.,]?000([^0-9]|$)' AS pattern"),
    ('sqlserver',"SELECT N'$1 ? @x' AS label"),
    ('clickhouse',"SELECT '$1 ? @x' AS label"),
    ('postgresql','SELECT 1 AS n -- $1 ? @x'),
])
async def test_literal_or_comment_markers_do_not_trigger_missing_bind_guard(engine,sql):
    # Reaching acquire proves the bind invariant accepts the SQL; this test
    # intentionally stops there and never supplies a fake database result.
    marker=RuntimeError('reached approved connection boundary')
    pool=type('Pool',(),{'acquire':AsyncMock(side_effect=marker)})()
    with source_scope({'db_engine':engine}):
        with pytest.raises(Exception) as caught:
            await execute_tenant_query(pool,sql)
    pool.acquire.assert_awaited_once()
    assert caught.value is marker or caught.value.__cause__ is marker


@pytest.mark.anyio
@pytest.mark.parametrize('engine,sql', [
    ('postgresql','SELECT $1 AS n'),('mysql','SELECT ? AS n'),
    ('mariadb','SELECT ? AS n'),('sqlserver','SELECT ? AS n'),
    ('sqlserver','SELECT @missing AS n'),('clickhouse','SELECT ? AS n'),
])
async def test_actual_unbound_parameters_fail_before_connection_acquisition(engine,sql):
    pool=type('Pool',(),{'acquire':AsyncMock()})()
    with source_scope({'db_engine':engine}):
        with pytest.raises(ExecutorError):await execute_tenant_query(pool,sql)
    pool.acquire.assert_not_awaited()
