import asyncio
from threading import Event
from types import SimpleNamespace
from datetime import date
import pytest
import ssl
from app.services.database_adapters import parse_plan,odbc_connection_string,AdapterConnection,AdapterPool,quote_identifier
from app.services.database_source import SourceConfig
from app.services.internal_sql import compile_internal_sql,mysql_bind_sql


def test_mysql_tls_requirement_rejects_before_authentication(monkeypatch):
    from aiomysql.connection import Connection
    from app.services.database_adapters import connect_mysql
    authenticated=[]
    async def handshake(self):
        self.server_capabilities=0
        await self._request_authentication()
    async def authenticate(self):authenticated.append(True)
    monkeypatch.setattr(Connection,'_connect',handshake)
    monkeypatch.setattr(Connection,'_request_authentication',authenticate)
    async def run():
        with pytest.raises(ssl.SSLError):await connect_mysql(ssl=ssl.create_default_context())
        assert not authenticated
        connection=await connect_mysql(ssl=None)
        assert authenticated==[True]
        connection.close()
    asyncio.run(run())


def test_sqlserver_login_failure_is_not_reported_as_application_error():
    from app.services.database_adapters import TenantDatabaseError
    error=TenantDatabaseError('sqlserver',RuntimeError('28000','Login failed (18456)'),stage='connection')
    assert error.failure_info['code']=='access_denied'


def test_tls_failure_keeps_specific_identity_without_driver_message():
    from app.services.database_adapters import TenantDatabaseError
    wrapped=RuntimeError(2003,'driver connection failed')
    wrapped.__cause__=ssl.SSLError('untrusted certificate')
    error=TenantDatabaseError('mysql',wrapped,stage='connection')
    assert error.failure_info['code']=='database_tls_failed'
    assert 'untrusted certificate' not in str(error.failure_info)


def test_mysql_cancel_before_pool_initialization_fails_clearly():
    class Raw:
        def thread_id(self):return 42
    async def run():
        pool=AdapterPool({'db_engine':'mysql','db_name':'fixture'},'unused',1)
        with pytest.raises(RuntimeError,match='belum diinisialisasi'):
            await pool.cancel_query(Raw())
    asyncio.run(run())


def test_mysql_pool_replaces_dead_idle_connection_before_lease(monkeypatch):
    import app.services.database_adapters as adapters
    async def run():
        class Raw:
            closed=False
            def close(self):self.closed=True
            async def ping(self,reconnect):raise ConnectionError('idle socket closed by server')
            async def rollback(self):pass
        dead=Raw();fresh=Raw()
        async def connect(**options):return fresh
        monkeypatch.setattr(adapters,'connect_mysql',connect)
        pool=adapters.AdapterPool({'db_engine':'mysql','db_name':'fixture'},'unused',1)
        pool._mysql_connect_options={}
        pool._idle.put_nowait(dead)
        async with pool.acquire() as conn:
            assert conn.raw is fresh and dead.closed
        await pool.close()
    asyncio.run(run())


@pytest.mark.parametrize('cancel_fails',[False,True])
def test_mysql_cancel_waits_for_server_acknowledgement(cancel_fails):
    async def run():
        started=asyncio.Event();stopped=asyncio.Event();cancel_attempted=asyncio.Event()
        class Cursor:
            description=[('n',)]
            async def __aenter__(self):return self
            async def __aexit__(self,*args):stopped.set()
            async def execute(self,*args):
                started.set()
                await cancel_attempted.wait()
                await asyncio.sleep(0.02)
            async def fetchmany(self,n):return [(1,)]
        class Raw:
            closed=False
            def cursor(self,*args):return Cursor()
            def close(self):self.closed=True
            def thread_id(self):return 42
        async def cancel_query(raw):
            assert not raw.closed and not stopped.is_set()
            cancel_attempted.set()
            if cancel_fails:raise RuntimeError('control connection unavailable')
        conn=AdapterConnection(SimpleNamespace(config=SourceConfig(db_engine='mysql'),cancel_query=cancel_query),Raw())
        task=asyncio.create_task(conn.query('SELECT 1 AS n'))
        await started.wait();task.cancel()
        with pytest.raises(asyncio.CancelledError):await task
        assert cancel_attempted.is_set() and stopped.is_set() and conn.raw.closed and conn.broken
    asyncio.run(run())


def test_failed_native_cancel_still_waits_for_worker_cleanup():
    started=Event();stopped=Event()
    class Cursor:
        description=[('n',)]
        def execute(self,*args):
            started.set()
            stopped.wait(0.05)
        def fetchmany(self,n):return [(1,)]
        def cancel(self):raise RuntimeError('native cancel failed')
        def close(self):stopped.set()
    conn=AdapterConnection(SimpleNamespace(config=SourceConfig(db_engine='sqlserver')),SimpleNamespace(cursor=Cursor))
    async def run():
        task=asyncio.create_task(conn.query('SELECT 1 AS n'))
        while not started.is_set():await asyncio.sleep(0.001)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):await task
        assert stopped.is_set() and conn.broken
    asyncio.run(run())


def test_repeated_odbc_cancellation_never_releases_running_worker():
    started=Event();stopped=Event();cancel_seen=Event();release=Event()
    class Cursor:
        description=[('n',)]
        def execute(self,*args):started.set();release.wait(3)
        def fetchmany(self,n):return [(1,)]
        def cancel(self):cancel_seen.set()
        def close(self):stopped.set()
    conn=AdapterConnection(SimpleNamespace(config=SourceConfig(db_engine='sqlserver')),SimpleNamespace(cursor=Cursor))
    async def run():
        task=asyncio.create_task(conn.query('SELECT 1 AS n'))
        while not started.is_set():await asyncio.sleep(0.001)
        try:
            task.cancel()
            while not cancel_seen.is_set():await asyncio.sleep(0.001)
            await asyncio.sleep(0.01)
            task.cancel();await asyncio.sleep(0.01)
            assert not task.done(), 'A repeated cancel released a live worker'
        finally:
            release.set()
            with pytest.raises(asyncio.CancelledError):await task
        assert stopped.is_set()
    asyncio.run(run())


def test_sqlserver_trusted_boolean_predicates_are_explicit_bit_comparisons():
    sql='SELECT COUNT(*) FILTER (WHERE NOT COALESCE(batal,FALSE)) AS valid FROM sales WHERE NOT COALESCE(batal,FALSE)'
    native,_=compile_internal_sql(sql,[],SourceConfig(db_engine='sqlserver'))
    assert 'COALESCE(batal, 0) = 1' in native
    assert 'FILTER' not in native

@pytest.mark.parametrize('engine,payload,rows,cost',[
    ('mysql','{"query_block":{"cost_info":{"query_cost":"4.2"},"table":{"rows_examined_per_scan":12}}}',12,4.2),
    ('mariadb','{"query_block":{"nested_loop":[{"table":{"rows":23}}]}}',23,None),
    ('sqlserver','<ShowPlanXML><StmtSimple StatementSubTreeCost="0.2"><RelOp EstimateRows="3.5"/></StmtSimple></ShowPlanXML>',4,0.2),
    ('mysql','{"query_block":{"message":"No tables used"}}',1,None),
    ('sqlserver','<ShowPlanXML><StmtSimple StatementType="SELECT WITHOUT QUERY"/></ShowPlanXML>',1,None),
])
def test_native_plans_preserve_missing_cost(engine,payload,rows,cost):
    result=parse_plan(engine,payload)
    assert result['plan_rows']==rows and result['total_cost']==cost

@pytest.mark.parametrize('payload',['{}','{"query_block":{"table":{"rows":-1}}}','{"query_block":{"table":{"rows":"NaN"}}}'])
def test_unknown_or_invalid_estimates_never_become_zero(payload):
    with pytest.raises(ValueError):parse_plan('mysql',payload)

def test_odbc_connection_values_are_escaped_and_driver_is_fixed():
    row={'db_engine':'sqlserver','db_name':'dms','db_host':'127.0.0.1','db_username':'reader'}
    text=odbc_connection_string(row,'a};SERVER=evil;{b')
    assert 'PWD={a}};SERVER=evil;{b}' in text
    assert 'DRIVER={ODBC Driver 18 for SQL Server}' in text
    assert 'TrustServerCertificate={no}' in text

@pytest.mark.parametrize('engine,name,expected',[
    ('sqlserver','x]y','[x]]y]'),('mysql','x`y','`x``y`'),('postgresql','x"y','"x""y"')])
def test_identifiers_are_quoted_without_sql_injection(engine,name,expected):
    assert quote_identifier(name,engine)==expected

@pytest.mark.parametrize('engine',['mysql','mariadb','sqlserver'])
def test_internal_templates_keep_values_as_binds_and_expand_array_filter(engine):
    source=SourceConfig(db_engine=engine,db_name='dms')
    sql="SELECT COUNT(*) AS n FROM sales WHERE tanggal >= $1::date AND ($2::text[] IS NULL OR kode_cabang=ANY($2::text[]))"
    native,params=compile_internal_sql(sql,[date(2024,2,1),['A',"B' OR 1=1 --"]],source)
    assert 'ANY' not in native and '$' not in native
    assert "OR 1=1 --" not in native
    assert date(2024,2,1) in params and "B' OR 1=1 --" in params
    assert native.count('?')==len(params)
    native,params=compile_internal_sql(sql,[date(2024,2,1),None],source)
    assert 'ARRAY' not in native and 'ANY' not in native

def test_mysql_binds_do_not_replace_literal_question_mark_or_percent():
    assert mysql_bind_sql("SELECT '?' AS label FROM t WHERE name LIKE '20%' AND x=?",[1])=="SELECT '?' AS label FROM t WHERE name LIKE '20%%' AND x=%s"

def test_odbc_cancellation_waits_for_native_operation_to_finish():
    started=Event();stopped=Event();cancelled=Event()
    class Cursor:
        description=[('n',)]
        def execute(self,*args):started.set();cancelled.wait(3)
        def fetchmany(self,n):return [(1,)]
        def cancel(self):cancelled.set()
        def close(self):stopped.set()
    conn=AdapterConnection(SimpleNamespace(config=SourceConfig(db_engine='sqlserver')),SimpleNamespace(cursor=Cursor))
    async def run():
        task=asyncio.create_task(conn.query('SELECT 1 AS n'))
        while not started.is_set():await asyncio.sleep(0.001)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):await task
        assert stopped.is_set() and cancelled.is_set() and conn.broken
    asyncio.run(run())
