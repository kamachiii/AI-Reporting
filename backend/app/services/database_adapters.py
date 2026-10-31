"""Bounded tenant adapters. No core DB, credentials or unverified SQL replay."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from decimal import Decimal
import json
import math
import re
import ssl
import time
from types import SimpleNamespace
from threading import Event
from typing import Any
import xml.etree.ElementTree as ET

from app.services.database_source import SourceConfig
from app.services.query_failure import failure
from app.services.source_timing import source_stage, record_source_time

_odbc_workers=ThreadPoolExecutor(max_workers=8,thread_name_prefix='tenant-odbc')
_cancel_workers=ThreadPoolExecutor(max_workers=2,thread_name_prefix='tenant-cancel')


async def _await_cleanup(task):
    # A second disconnect/timeout must not cancel resource cleanup itself.
    while not task.done():
        try:await asyncio.shield(task)
        except asyncio.CancelledError:continue
    return task.result()


async def connect_mysql(**options):
    """Pinned aiomysql handshake hook: reject TLS downgrade before credentials.

    aiomysql 0.3.2 otherwise skips TLS when CLIENT.SSL is absent. Keep this
    connection-local (no global driver patch); real TLS tests cover the hook.
    """
    from aiomysql.connection import Connection
    from pymysql.constants import CLIENT
    class StrictTLSConnection(Connection):
        async def _request_authentication(self):
            if self._ssl_context and not self.server_capabilities & CLIENT.SSL:
                raise ssl.SSLError('Server sumber tidak menyediakan TLS yang diwajibkan')
            return await super()._request_authentication()
    connection=StrictTLSConnection(**options)
    try:
        await connection._connect()
        return connection
    except BaseException:
        connection.close()
        raise


def is_tls_failure(error):
    seen=set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        if isinstance(error,ssl.SSLError):return True
        # Native driver diagnostics are inspected locally, never returned raw.
        diagnostic=str(error).lower()
        if any(text in diagnostic for text in ('ssl provider','certificate verify failed','rejected ssl upgrade')):return True
        error=error.__cause__ or error.__context__
    return False


class ReadOnlyAccountRequired(PermissionError):
    account_requirement = 'select_only'

    def __init__(self, reason):
        self.permission_reason = reason
        super().__init__('SQL Server memerlukan akun SELECT-only tanpa izin tulis atau administrasi')


class TenantDatabaseError(RuntimeError):
    def __init__(self,engine,error,*,stage='execution',executed=False):
        args=getattr(error,'args',())
        native=args[0] if args and isinstance(args[0],(int,str)) else None
        state=native if isinstance(native,str) and len(native)==5 else None
        errno=native if type(native) is int else None
        if engine == 'clickhouse' and type(getattr(error, 'code', None)) is int:
            errno = error.code
        if engine=='sqlserver' and len(args)>1:
            codes=re.findall(r'\((\d+)\)',str(args[1]))
            errno=int(codes[-1]) if codes else None
        code=('database_tls_failed' if is_tls_failure(error) else
              'query_timeout' if state in {'HYT00','HYT01'} or errno in {3024,1969} else
              'access_denied' if isinstance(error,PermissionError) or state=='28000' or errno in {229,230,262,297,916,1044,1045,1142,1143,18456,18452,4060} else
              'sql_invalid' if state in {'42S02','42S22','22018'} or errno in {102,207,208,1054,1064,1146} else
              'preflight_unavailable' if stage=='preflight' else 'application_failure')
        if engine == 'clickhouse':
            if errno in {159, 160}:
                code = 'query_timeout'
            elif isinstance(error, PermissionError) or errno in {192, 193, 194, 195, 196, 197, 198, 497, 516}:
                code = 'access_denied'
            elif errno in {6, 47, 60, 62, 81, 184, 215}:
                code = 'sql_invalid'
            elif errno == 394:
                code = 'query_cancelled'
        super().__init__(f'{engine}: {code}')
        self.failure_info=failure(code,stage,engine,sql_executed=executed,
            **({'cause':'invalid_value_conversion'} if state=='22018' or engine=='clickhouse' and errno==6 else {}),
            admin_detail={'exception_type':type(error).__name__,'sqlstate':state,'native_code':errno,
                **({'required_permission':error.required_permission} if getattr(error,'required_permission',None) else {}),
                **({'account_requirement':error.account_requirement,'permission_reason':error.permission_reason}
                   if isinstance(error,ReadOnlyAccountRequired) else {})})


def quote_identifier(name,engine):
    if not isinstance(name,str) or not name or '\x00' in name:raise ValueError('Identifier tidak valid')
    if engine=='sqlserver':return '['+name.replace(']',']]')+']'
    if engine in {'mysql','mariadb'}:return '`'+name.replace('`','``')+'`'
    return '"'+name.replace('"','""')+'"'


def _odbc_value(value):
    return '{'+str(value).replace('}','}}')+'}'


def odbc_connection_string(row,password):
    config=SourceConfig(**row); options=config.connection_options
    if options.ca_file:raise ValueError('SQL Server memakai trust store OS, bukan ca_file MySQL/PostgreSQL')
    values={'DRIVER':'ODBC Driver 18 for SQL Server',
        'SERVER':f"{row['db_host']},{config.db_port}",'DATABASE':config.db_name,
        'UID':row['db_username'],'PWD':password,
        'Encrypt':'no' if options.tls_mode=='disable' else 'yes',
        'TrustServerCertificate':'no' if options.tls_mode=='verify' else 'yes',
        'APP':'DMS AI Platform','MARS_Connection':'no'}
    if options.server_hostname:values['HostNameInCertificate']=options.server_hostname
    return ';'.join(key+'='+_odbc_value(value) for key,value in values.items())


def parse_plan(engine,payload):
    """Native cost is optional; never manufacture zero for unavailable estimates."""
    if engine=='sqlserver':
        if '<!DOCTYPE' in payload.upper():raise ValueError('SHOWPLAN DTD tidak diizinkan')
        root=ET.fromstring(payload)
        estimates=[float(n.attrib['EstimateRows']) for n in root.iter() if 'EstimateRows' in n.attrib]
        costs=[float(n.attrib['StatementSubTreeCost']) for n in root.iter() if 'StatementSubTreeCost' in n.attrib]
        if not estimates:
            statements=[n for n in root.iter() if 'StatementType' in n.attrib]
            if statements and all(n.attrib['StatementType']=='SELECT WITHOUT QUERY' for n in statements):
                estimates=[1]
            else:raise ValueError('SHOWPLAN tidak memuat estimasi baris')
        rows=max(estimates);cost=max(costs) if costs else None
    else:
        plan=json.loads(payload) if isinstance(payload,(str,bytes)) else payload
        estimates=[];costs=[]
        def visit(node):
            if isinstance(node,dict):
                for key,value in node.items():
                    if key in {'rows','rows_examined_per_scan','rows_produced_per_join'} and isinstance(value,(int,float,str)):
                        estimates.append(float(value))
                    if key=='query_cost':costs.append(float(value))
                    visit(value)
            elif isinstance(node,list):
                for value in node:visit(value)
        visit(plan)
        # A constant SELECT has no table operators; its explicit message is evidence.
        if not estimates:
            text=json.dumps(plan).lower()
            if 'no tables used' in text:estimates=[1]
            elif any(message in text for message in ('impossible where','no matching const row')):estimates=[0]
            elif 'select tables optimized away' in text:estimates=[1]
            else:raise ValueError('EXPLAIN tidak memuat estimasi baris')
        rows=max(estimates);cost=max(costs) if costs else None
    if not math.isfinite(rows) or rows<0 or cost is not None and (not math.isfinite(cost) or cost<0):
        raise ValueError('Estimasi rencana tidak valid')
    return {'plan_rows':math.ceil(rows),'total_cost':cost,'engine':engine,'cost_unit':'native_optimizer'}


class AdapterConnection:
    def __init__(self,pool,raw):
        self.pool,self.raw=pool,raw
        self.engine=pool.config.db_engine
        self.broken=False
        self._cursor=None
        self._last_sql=None
        self._columns=[]
        self.timeout_ms=10000
        self._sqlserver_default_schema=None

    async def _check_schema_resolution(self,sql):
        if not re.search(r'\b(?:FROM|JOIN)\b',sql,re.I):return
        import sqlglot
        from sqlglot import exp
        from sqlglot.optimizer.scope import build_scope,Scope
        tree=sqlglot.parse_one(sql,read='tsql')
        root=build_scope(tree)
        if root is None:return
        unqualified=any(isinstance(node,exp.Table) and isinstance(node.this,exp.Identifier)
            and not node.db and not node.catalog and not isinstance(source,Scope)
            for scope in root.traverse() for node,source in scope.selected_sources.values())
        if not unqualified:return
        if self._sqlserver_default_schema is None:
            self._sqlserver_default_schema=await self.fetchval('SELECT SCHEMA_NAME() AS default_schema')
        configured=self.pool.config.db_schemas[0]
        actual=self._sqlserver_default_schema
        same=(actual==configured if self.pool.config.exact_tables else str(actual).casefold()==configured.casefold())
        if not same:
            error=TenantDatabaseError('sqlserver',ValueError('Physical schema qualification required'),stage='preflight')
            error.failure_info=failure('schema_reference_unresolved','preflight','sqlserver',sql_executed=False,
                admin_detail={'required_qualification':configured,'login_default_schema':actual,
                    'reason':'Nama tabel harus menyertakan skema pilihan admin karena skema bawaan akun berbeda'})
            raise error

    async def _odbc(self,fn):
        loop=asyncio.get_running_loop()
        cancelled=Event()
        submitted=time.perf_counter()
        worker_times={}
        def run():
            worker_times['start']=time.perf_counter()
            try:return None if cancelled.is_set() else fn()
            finally:worker_times['end']=time.perf_counter()
        future=loop.run_in_executor(_odbc_workers,run)
        try:return await asyncio.shield(future)
        except asyncio.CancelledError:
            self.broken=True
            cancelled.set()
            async def stop_and_drain():
                try:
                    if self._cursor is not None:
                        await loop.run_in_executor(_cancel_workers,self._cursor.cancel)
                except Exception:pass
                finally:
                    try:await asyncio.shield(future)
                    except Exception:pass
            await _await_cleanup(asyncio.create_task(stop_and_drain()))
            raise
        finally:
            if 'start' in worker_times:
                record_source_time('sql_worker_queue_ms',(worker_times['start']-submitted)*1000)
            if 'end' in worker_times:
                record_source_time('sql_worker_ms',(worker_times['end']-worker_times['start'])*1000)

    async def query(self,sql,params=(),*,max_rows=100001):
        try:
            if self.engine=='sqlserver':
                await self._check_schema_resolution(sql)
                def run():
                    cursor=self.raw.cursor();self._cursor=cursor
                    try:
                        cursor.execute(sql,*params)
                        self._columns=[d[0] for d in cursor.description or []]
                        return cursor.fetchmany(max_rows) if cursor.description else []
                    finally:
                        cursor.close();self._cursor=None
                rows=await self._odbc(run)
            else:
                async def run_mysql():
                    import aiomysql
                    async with self.raw.cursor(aiomysql.SSCursor) as cursor:
                        from app.services.internal_sql import mysql_bind_sql
                        native=mysql_bind_sql(sql,params) if '?' in sql and params else sql
                        await cursor.execute(native,params if params else None)
                        self._columns=[d[0] for d in cursor.description or []]
                        return await cursor.fetchmany(max_rows) if cursor.description else []
                pending=asyncio.create_task(run_mysql())
                try:rows=await asyncio.shield(pending)
                except asyncio.CancelledError:
                    self.broken=True
                    async def stop_and_drain():
                        try:
                            if not pending.done():await self.pool.cancel_query(self.raw)
                        except Exception:
                            # Native timeout remains the fallback; do not release a live query.
                            pass
                        finally:
                            try:await pending
                            except Exception:pass
                    cleanup=asyncio.create_task(stop_and_drain())
                    await _await_cleanup(cleanup)
                    raise
            self._last_sql=sql
            if len(set(self._columns))!=len(self._columns):raise ValueError('Nama kolom hasil harus unik')
            return [dict(zip(self._columns,row)) for row in rows]
        except asyncio.CancelledError:
            self.broken=True
            if self.engine!='sqlserver':self.raw.close()
            raise
        except TenantDatabaseError:raise
        except Exception as error:
            self.broken=True
            raise TenantDatabaseError(self.engine,error,executed=True) from error

    async def fetch(self,sql,*params,timeout=None):
        if timeout is not None:
            async with asyncio.timeout(timeout):return await self.query(sql,params)
        return await self.query(sql,params)

    async def fetchval(self,sql,*params):
        rows=await self.fetch(sql,*params)
        return next(iter(rows[0].values())) if rows else None

    async def execute(self,sql,*params):return await self.query(sql,params,max_rows=0)

    async def prepare(self,sql):
        if self._last_sql!=sql:raise RuntimeError('Metadata hanya tersedia setelah eksekusi terverifikasi')
        return SimpleNamespace(get_attributes=lambda:[SimpleNamespace(name=c) for c in self._columns])

    async def set_statement_timeout(self,milliseconds):
        self.timeout_ms=int(milliseconds)
        if self.engine=='sqlserver':
            await self._odbc(lambda:setattr(self.raw,'timeout',max(1,math.ceil(milliseconds/1000))))
        elif self.engine=='mysql':
            await self.execute('SET SESSION MAX_EXECUTION_TIME = %s',int(milliseconds))
        else:
            await self.execute('SET SESSION max_statement_time = %s',milliseconds/1000)

    @asynccontextmanager
    async def transaction(self,readonly=True):
        if not readonly:raise ValueError('Adapter tenant hanya mengizinkan sesi baca-saja')
        if self.engine=='sqlserver':
            try:
                with source_stage('sql_permission_ms'):
                    await self.check_read_permissions()
            except PermissionError as error:raise TenantDatabaseError(self.engine,error,stage='connection') from error
        else:await self.execute('START TRANSACTION READ ONLY')
        try:yield self
        finally:
            if not self.broken:
                if self.engine=='sqlserver':
                    with source_stage('sql_cleanup_ms'):
                        await self._odbc(self.raw.rollback)
                else:await self.raw.rollback()

    async def check_read_permissions(self):
        elevated=await self.fetchval("SELECT CASE WHEN IS_SRVROLEMEMBER('sysadmin')=0 AND IS_MEMBER('db_owner')=0 AND IS_MEMBER('db_securityadmin')=0 THEN 0 ELSE 1 END AS elevated")
        if elevated != 0:raise ReadOnlyAccountRequired('elevated_role')
        permissions=await self.fetch("SELECT permission_name FROM fn_my_permissions(NULL, 'DATABASE')")
        if 'SHOWPLAN' not in {r['permission_name'].upper() for r in permissions}:
            error=PermissionError('Akun SQL Server belum memiliki izin SHOWPLAN pada database sumber')
            error.required_permission='SHOWPLAN'
            raise error
        forbidden={'INSERT','UPDATE','DELETE','EXECUTE','ALTER','CONTROL','TAKE OWNERSHIP','IMPERSONATE','CREATE TABLE','CREATE VIEW','CREATE PROCEDURE','CREATE FUNCTION','ALTER ANY USER','ALTER ANY ROLE'}
        if any(r['permission_name'].upper() in forbidden for r in permissions):raise ReadOnlyAccountRequired('database_write_permission')
        for schema in self.pool.config.db_schemas:
            rows=await self.fetch("SELECT permission_name FROM fn_my_permissions(?, 'SCHEMA')",schema)
            if any(r['permission_name'].upper() in forbidden for r in rows):raise ReadOnlyAccountRequired('schema_write_permission')
            # Object-level EXECUTE does not appear at database/schema scope.
            # Include procedures/functions and other securable source objects,
            # not just tables/views, when proving a SELECT-only principal.
            # Inspect every object in bounded keyset pages. Returning all column
            # permissions can exceed the adapter cap, while one aggregated scan
            # can exceed a statement timeout on large DMS catalogs. Each page
            # retains one result per object, including objects with no violation.
            permission_slots=','.join('?' for _ in forbidden)
            after_id=0
            while True:
                rows=await self.fetch("WITH scope_objects AS (SELECT TOP 128 o.object_id,o.name,s.name AS schema_name FROM sys.objects o JOIN sys.schemas s ON s.schema_id=o.schema_id WHERE s.name=? AND o.object_id>? AND o.type IN ('U','V','P','PC','FN','IF','TF','FS','FT','AF','SN','SO','SQ') ORDER BY o.object_id) SELECT o.object_id,permission_check.permission_name FROM scope_objects o OUTER APPLY (SELECT TOP 1 p.permission_name FROM fn_my_permissions(QUOTENAME(o.schema_name)+'.'+QUOTENAME(o.name),'OBJECT') p WHERE p.permission_name IN ("+permission_slots+")) permission_check ORDER BY o.object_id",schema,after_id,*sorted(forbidden))
                if not rows:break
                if any(r['permission_name'] is not None and r['permission_name'].upper() in forbidden for r in rows):
                    raise ReadOnlyAccountRequired('object_write_permission')
                ids=[r['object_id'] for r in rows]
                if len(ids)>128 or any(type(value) is not int or value<=after_id for value in ids) or ids!=sorted(set(ids)):
                    raise ValueError('Metadata halaman izin SQL Server tidak konsisten')
                after_id=ids[-1]

    async def explain_checked(self,sql,params=()):
        try:
            if self.engine=='sqlserver':
                # SCHEMA_NAME() must execute before SHOWPLAN changes SELECT into XML.
                await self._check_schema_resolution(sql)
                from app.services.sql_parameters import sqlserver_plan_sql
                plan_sql = sqlserver_plan_sql(sql, params) if params else sql
                try:
                    await self.execute('SET SHOWPLAN_XML ON')
                    rows=await self.fetch(plan_sql)
                    if not rows: raise ValueError('SHOWPLAN tidak mengembalikan rencana')
                    payload=next(iter(rows[0].values()))
                finally:
                    try:await self.execute('SET SHOWPLAN_XML OFF')
                    except BaseException:self.broken=True;raise
            else:
                rows=await self.fetch('EXPLAIN FORMAT=JSON '+sql,*(params or []))
                payload=next(iter(rows[0].values()))
            return parse_plan(self.engine,payload)
        except Exception as error:
            if isinstance(error,TenantDatabaseError):
                error.failure_info.update(stage='preflight',sql_executed=False)
                raise
            raise TenantDatabaseError(self.engine,error,stage='preflight') from error


class _Lease:
    def __init__(self,pool):self.pool=pool;self.conn=None
    def __await__(self):return self.pool._acquire().__await__()
    async def __aenter__(self):
        self.conn=await self.pool._acquire();return self.conn
    async def __aexit__(self,*exc):await self.pool.release(self.conn)


class AdapterPool:
    def __init__(self,row,password,max_size):
        self.row,self.password,self.max_size=row,password,max_size
        self.config=SourceConfig(**row)
        self._mysql_connect_options: dict[str, Any] | None = None
        self._cancel_slots=asyncio.Semaphore(1)
        self._idle=asyncio.Queue()
        self._slots=asyncio.Semaphore(max_size)
        self._active=0
        self._drained=asyncio.Event();self._drained.set()
        self._closing=False
        self.server_version=None

    async def initialize(self):
        if self.config.db_engine!='sqlserver':
            opts=self.config.connection_options
            if opts.server_hostname:
                raise ValueError('MySQL/MariaDB memverifikasi hostname db_host; server_hostname tidak didukung')
            ssl_context=None
            if opts.tls_mode!='disable':
                ssl_context=ssl.create_default_context(cafile=opts.ca_file)
                if opts.tls_mode=='require':ssl_context.check_hostname=False;ssl_context.verify_mode=ssl.CERT_NONE
            self._mysql_connect_options=dict(host=self.row['db_host'],port=self.config.db_port,
                user=self.row['db_username'],password=self.password,db=self.config.db_name,
                connect_timeout=5,autocommit=False,
                charset='utf8mb4',ssl=ssl_context,local_infile=False)
        return self

    async def cancel_query(self,raw):
        """Cancel only this leased session, using the same principal and TLS policy.

        The control connection is independent of occupied pool slots. The caller
        retains the original connection until its server response has drained.
        """
        if self._mysql_connect_options is None:
            raise RuntimeError('Pool MySQL belum diinisialisasi untuk pembatalan query')
        query_id=raw.thread_id()
        if type(query_id) is not int or query_id<=0:raise ValueError('ID sesi driver tidak valid')
        async with self._cancel_slots:
            control=None
            try:
                async with asyncio.timeout(6):
                    control=await connect_mysql(**self._mysql_connect_options)
                    async with control.cursor() as cursor:
                        await cursor.execute(f'KILL QUERY {query_id}')
            finally:
                if control is not None:control.close()

    def acquire(self):return _Lease(self)

    async def _acquire(self):
        if self._closing:raise RuntimeError('Pool sumber sedang ditutup')
        await self._slots.acquire()
        if self._closing:
            self._slots.release()
            raise RuntimeError('Pool sumber sedang ditutup')
        self._active+=1;self._drained.clear()
        try:
            if self._mysql_connect_options is not None:
                raw=None
                while not self._idle.empty():
                    candidate=self._idle.get_nowait()
                    try:await candidate.ping(reconnect=False)
                    except asyncio.CancelledError:
                        candidate.close()
                        raise
                    except Exception:candidate.close()
                    else:
                        raw=candidate
                        break
                if raw is None:raw=await connect_mysql(**self._mysql_connect_options)
            elif not self._idle.empty():raw=self._idle.get_nowait()
            else:
                import pyodbc
                # Disable the driver's second pool; lifecycle belongs to this manager.
                pyodbc.pooling=False
                loop=asyncio.get_running_loop()
                def connect():
                    connection=pyodbc.connect(odbc_connection_string(self.row,self.password),timeout=5,autocommit=False)
                    connection.timeout=10
                    return connection
                future=loop.run_in_executor(_odbc_workers,connect)
                try:raw=await asyncio.shield(future)
                except asyncio.CancelledError:
                    async def close_after_connect():
                        raw=await asyncio.shield(future)
                        await loop.run_in_executor(_odbc_workers,raw.close)
                    await _await_cleanup(asyncio.create_task(close_after_connect()))
                    raise
            return AdapterConnection(self,raw)
        except BaseException as error:
            self._active-=1;self._slots.release()
            if not self._active:self._drained.set()
            if isinstance(error,Exception) and not isinstance(error,TenantDatabaseError):
                raise TenantDatabaseError(self.config.db_engine,error,stage='connection') from error
            raise

    async def release(self,conn):
        try:
            if self._mysql_connect_options is not None:
                try:
                    if conn.broken:conn.raw.close()
                    else:await conn.raw.rollback()
                except BaseException:
                    conn.broken=True;conn.raw.close()
                    raise
                if not conn.broken and not self._closing:self._idle.put_nowait(conn.raw)
                else:conn.raw.close()
            elif conn.broken or self._closing:await conn._odbc(conn.raw.close)
            else:
                try:await conn._odbc(conn.raw.rollback)
                except BaseException:
                    conn.broken=True
                    await conn._odbc(conn.raw.close)
                    raise
                self._idle.put_nowait(conn.raw)
        finally:
            self._active-=1;self._slots.release()
            if not self._active:self._drained.set()

    async def close(self):
        self._closing=True
        await self._drained.wait()
        if self._mysql_connect_options is not None:
            while not self._idle.empty():self._idle.get_nowait().close()
        else:
            loop=asyncio.get_running_loop()
            while not self._idle.empty():await loop.run_in_executor(_odbc_workers,self._idle.get_nowait().close)


async def set_query_timeout(conn,milliseconds,*,local=True):
    if isinstance(conn,AdapterConnection):await conn.set_statement_timeout(timeout_ms(milliseconds))
    else:
        value=milliseconds if isinstance(milliseconds,str) else f'{int(milliseconds)}ms'
        timeout_ms(value)  # validate before trusted SET statement
        await conn.execute(f"SET {'LOCAL ' if local else ''}statement_timeout = '{value}'")


def timeout_ms(value):
    import re
    if isinstance(value,(int,float)):return int(value)
    match=re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*(ms|s|min)?\s*',str(value))
    if not match:raise ValueError('Format timeout tidak valid')
    return int(float(match[1])*{'ms':1,'s':1000,'min':60000,None:1}[match[2]])
