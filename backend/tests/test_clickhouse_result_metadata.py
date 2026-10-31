"""The shared prepare contract must work after a native zero-row SELECT."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from app.services.clickhouse_adapter import ClickHouseConnection


class Stream:
    def __init__(self,columns,rows):self.source=SimpleNamespace(column_names=columns);self.rows=rows
    async def __aenter__(self):return self
    async def __aexit__(self,*_args):return False
    def __aiter__(self):
        async def generate():
            for row in self.rows:yield row
        return generate()


@pytest.mark.parametrize('columns,rows',[(['nomor'],[]),([],[]),(['nomor'],[['S7']])])
def test_prepare_reads_metadata_from_the_completed_select_without_reexecution(columns,rows):
    async def run():
        raw=SimpleNamespace(query_rows_stream=AsyncMock(return_value=Stream(columns,rows)),
            query=AsyncMock(return_value=SimpleNamespace(column_names=['name'],result_rows=[['nomor']])))
        conn=ClickHouseConnection(SimpleNamespace(config=SimpleNamespace(db_engine='clickhouse')),raw)
        sql='SELECT nomor FROM fixture.sales WHERE nomor=\'missing\''
        assert await conn.fetch(sql)==[{'nomor':row[0]} for row in rows]
        prepared=await conn.prepare(sql)
        assert [column.name for column in prepared.get_attributes()]==['nomor']
        assert raw.query_rows_stream.await_count==1
        assert raw.query.await_count==(0 if columns else 1)
        if not columns:assert raw.query.await_args.args[0]=='DESCRIBE TABLE ('+sql+')'
        with pytest.raises(RuntimeError):await conn.prepare('SELECT secret FROM another_source')
    asyncio.run(run())


def test_failed_query_invalidates_previous_metadata_reference():
    async def run():
        raw=SimpleNamespace(query_rows_stream=AsyncMock(side_effect=[Stream(['nomor'],[]),RuntimeError('query failed')]))
        conn=ClickHouseConnection(SimpleNamespace(config=SimpleNamespace(db_engine='clickhouse')),raw)
        await conn.fetch('SELECT nomor FROM fixture.sales')
        assert [item.name for item in (await conn.prepare('SELECT nomor FROM fixture.sales')).get_attributes()]==['nomor']
        with pytest.raises(Exception):await conn.fetch('SELECT nomor FROM fixture.unavailable')
        with pytest.raises(RuntimeError):await conn.prepare('SELECT nomor FROM fixture.sales')
    asyncio.run(run())


def test_duplicate_driver_columns_are_not_silently_collapsed_into_one_cell():
    async def run():
        raw=SimpleNamespace(query_rows_stream=AsyncMock(return_value=Stream(['nomor','nomor'],[['S7','S8']])))
        conn=ClickHouseConnection(SimpleNamespace(config=SimpleNamespace(db_engine='clickhouse')),raw)
        from app.services.database_adapters import TenantDatabaseError
        with pytest.raises(TenantDatabaseError) as caught:
            await conn.fetch('SELECT a.nomor,b.nomor FROM fixture.sales a JOIN fixture.sales b ON 1=1')
        assert isinstance(caught.value.__cause__,ValueError) and 'unik' in str(caught.value.__cause__)
    asyncio.run(run())
