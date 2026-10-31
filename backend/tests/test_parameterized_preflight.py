"""Preflight must plan real bound predicates, never a constant NULL predicate."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from datetime import date, datetime
from decimal import Decimal
import sqlglot
from sqlglot import exp

from app.services.database_adapters import AdapterConnection
from app.services.database_source import SourceConfig, source_scope
from app.services.query_verifier import verify_query
from app.services.sql_parameters import sqlserver_plan_sql, ExecutorError
from app.services.internal_sql import mysql_bind_sql

SCHEMA = {'tables': {'sales': {'columns': [{'name': 'n', 'type': 'int'}, {'name': 'd', 'type': 'date'}]}}}


@pytest.mark.parametrize('engine', ['postgresql', 'mysql', 'mariadb', 'sqlserver'])
def test_preflight_receives_bound_values_and_verified_cap(engine):
    async def run():
        bind = '$1' if engine == 'postgresql' else '?'
        sql = f'SELECT n FROM sales WHERE d >= {bind}'
        params = ['2024-01-01']
        if engine == 'postgresql':
            conn = SimpleNamespace(fetch=AsyncMock(return_value=[(json.dumps([{'Plan': {'Total Cost': 10, 'Plan Rows': 20}}]),)]))
        else:
            conn = AdapterConnection(SimpleNamespace(config=SourceConfig(db_engine=engine)), None)
            conn.explain_checked = AsyncMock(return_value={'total_cost': 10, 'plan_rows': 20})
        async def factory(): return conn
        with source_scope({'db_engine': engine}):
            result = await verify_query(sql, SCHEMA, factory, params=params)
        assert result['ok'], result
        called = conn.fetch.await_args if engine == 'postgresql' else conn.explain_checked.await_args
        assert 'NULL' not in called.args[0]
        assert '500' in called.args[0]
        assert '2024-01-01' not in called.args[0]
        if engine == 'postgresql':
            assert called.args[1:] == tuple(params)
        else:
            assert list(called.args[1]) == params
    asyncio.run(run())


@pytest.mark.parametrize('engine', ['postgresql', 'mysql', 'mariadb', 'sqlserver'])
def test_parameterized_plan_still_rejects_excessive_estimate(engine):
    async def run():
        bind = '$1' if engine == 'postgresql' else '?'
        if engine == 'postgresql':
            conn = SimpleNamespace(fetch=AsyncMock(return_value=[(json.dumps([{'Plan': {'Total Cost': 10, 'Plan Rows': 600000}}]),)]))
        else:
            conn = AdapterConnection(SimpleNamespace(config=SourceConfig(db_engine=engine)), None)
            conn.explain_checked = AsyncMock(return_value={'total_cost': 10, 'plan_rows': 600000})
        async def factory(): return conn
        with source_scope({'db_engine': engine}):
            result = await verify_query(f'SELECT n FROM sales WHERE d >= {bind}', SCHEMA, factory, params=['2024-01-01'])
        assert not result['ok'] and result['failure']['code'] == 'query_rows_estimate_exceeded'
    asyncio.run(run())


@pytest.mark.parametrize('engine', ['mysql', 'mariadb', 'sqlserver'])
def test_native_explain_binds_values_without_interpolation(engine):
    async def run():
        conn = AdapterConnection(SimpleNamespace(config=SourceConfig(db_engine=engine)), None)
        payload = '<ShowPlanXML><RelOp EstimateRows="10"/></ShowPlanXML>' if engine == 'sqlserver' else '{"query_block":{"table":{"rows":10}}}'
        conn.fetch = AsyncMock(return_value=[{'plan': payload}])
        conn.execute = AsyncMock()
        conn._check_schema_resolution = AsyncMock()
        result = await conn.explain_checked('SELECT n FROM sales WHERE d >= ?', ['2024-01-01'])
        assert result['plan_rows'] == 10
        if engine == 'sqlserver':
            assert conn.fetch.await_args.args[1:] == ()
            assert "N'2024-01-01'" in conn.fetch.await_args.args[0]
            assert '?' not in conn.fetch.await_args.args[0]
        else:
            assert conn.fetch.await_args.args[1:] == ('2024-01-01',)
        if engine == 'sqlserver':
            assert [x.args[0] for x in conn.execute.await_args_list] == ['SET SHOWPLAN_XML ON', 'SET SHOWPLAN_XML OFF']
    asyncio.run(run())


@pytest.mark.parametrize('value', [None, True, 27, Decimal('12.3456'), 1.5, date(2024, 2, 29), datetime(2024, 2, 29, 12, 30), b'\x00\xff', "日本'; DROP TABLE sales;--"])
def test_showplan_ast_values_never_create_sql_structure(value):
    rendered = sqlserver_plan_sql('SELECT n FROM dbo.sales WHERE d = ?', [value])
    trees = sqlglot.parse(rendered, read='tsql')
    assert len(trees) == 1 and isinstance(trees[0], exp.Select)
    assert not any(isinstance(n, (exp.Placeholder, exp.Parameter, exp.Drop, exp.Command)) for n in trees[0].walk())
    assert [n.name for n in trees[0].find_all(exp.Table)] == ['sales']
    if isinstance(value, str):
        national = trees[0].find(exp.National)
        assert national is not None
        assert national.this == value


@pytest.mark.parametrize('sql,params', [('SELECT ?', []), ('SELECT 1', [1]), ('SELECT @x', [1]), ('SELECT ?', [object()]), ('SELECT ?', [float('nan')])])
def test_showplan_binding_rejects_mismatch_or_unknown_types(sql, params):
    with pytest.raises(ExecutorError): sqlserver_plan_sql(sql, params)


def test_mysql_explain_prefix_does_not_hide_query_parameters_from_tokenizer():
    sql = "EXPLAIN FORMAT=JSON SELECT '?' AS label FROM sales WHERE d >= ? AND note LIKE '20%'"
    bound = mysql_bind_sql(sql, ['2024-01-01'])
    assert bound == "EXPLAIN FORMAT=JSON SELECT '?' AS label FROM sales WHERE d >= %s AND note LIKE '20%%'"
