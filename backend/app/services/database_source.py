"""Tenant source configuration and request-local SQL dialect. Core stays asyncpg."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import hashlib
import importlib.util
import inspect
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ENGINES = {
    'postgresql': {'name':'PostgreSQL','port':5432,'dialect':'postgres','driver':'asyncpg','schema':'public'},
    'mysql': {'name':'MySQL','port':3306,'dialect':'mysql','driver':'aiomysql','schema':None},
    'mariadb': {'name':'MariaDB','port':3306,'dialect':'mysql','driver':'aiomysql','schema':None},
    'sqlserver': {'name':'SQL Server','port':1433,'dialect':'tsql','driver':'pyodbc','schema':'dbo'},
    'clickhouse': {'name':'ClickHouse','port':8443,'dialect':'clickhouse','driver':'clickhouse_connect','schema':None},
}

class ConnectionOptions(BaseModel):
    model_config=ConfigDict(extra='forbid')
    tls_mode: Literal['verify','require','disable']='verify'
    ca_file: str | None=None
    server_hostname: str | None=None

def validate_connection_options(db_engine,options):
    if db_engine=='sqlserver' and options.ca_file:
        raise ValueError('SQL Server memakai trust store sistem operasi; ca_file tidak didukung')
    if db_engine in {'postgresql','mysql','mariadb','clickhouse'} and options.server_hostname:
        raise ValueError(f'{ENGINES[db_engine]["name"]} memverifikasi hostname dari Host; server_hostname tidak didukung')
    if options.tls_mode!='verify' and options.ca_file:
        raise ValueError('Berkas CA hanya dapat diatur pada mode Verifikasi sertifikat')
    if options.tls_mode!='verify' and options.server_hostname:
        raise ValueError('Nama server pada sertifikat hanya dapat diatur pada mode Verifikasi sertifikat')


class SourceConfig(BaseModel):
    model_config=ConfigDict(extra='ignore')
    db_engine: Literal['postgresql','mysql','mariadb','sqlserver','clickhouse']='postgresql'
    db_name: str=''
    db_port: int | None=Field(default=None,ge=1,le=65535)
    db_schemas: list[str] | None=None
    connection_options: ConnectionOptions=Field(default_factory=ConnectionOptions)
    source_revision: int=Field(default=1,ge=1)
    server_version: str | None=None
    table_case_sensitive: bool | None=None
    column_case_sensitive: bool | None=None

    @model_validator(mode='before')
    @classmethod
    def decode_json(cls,data):
        data=dict(data)
        for key in ('db_schemas','connection_options'):
            if isinstance(data.get(key),str):data[key]=json.loads(data[key])
        if 'connection_options' in data and data['connection_options'] is None:data['connection_options']={}
        return data

    @model_validator(mode='after')
    def defaults(self):
        profile=ENGINES[self.db_engine]
        port = 8123 if self.db_engine == 'clickhouse' and self.connection_options.tls_mode == 'disable' else profile['port']
        object.__setattr__(self,'db_port',self.db_port or port)
        if self.db_schemas is None:object.__setattr__(self,'db_schemas',[profile['schema'] or self.db_name])
        if not self.db_schemas or any(not s or '\x00' in s or len(s)>128 for s in self.db_schemas):
            # A name is optional only before the admin has selected a database.
            if not (self.db_schemas==[''] and not self.db_name):raise ValueError('Cakupan skema tidak valid')
        if self.db_engine in {'mysql','mariadb','clickhouse'} and self.db_schemas != [self.db_name]:
            raise ValueError('Engine ini dibatasi ke database yang dipilih')
        return self

    @property
    def dialect(self):return ENGINES[self.db_engine]['dialect']

    @property
    def exact_tables(self):
        return self.table_case_sensitive if self.table_case_sensitive is not None else self.db_engine!='sqlserver'

    @property
    def exact_columns(self):
        return self.column_case_sensitive if self.column_case_sensitive is not None else self.db_engine in {'postgresql','clickhouse'}

_source=ContextVar('tenant_database_source',default=None)
_tenant=ContextVar('tenant_database_row',default=None)

def current_source():return _source.get() or SourceConfig()
def current_dialect():return current_source().dialect
def current_tenant_row():return _tenant.get()


def source_from_tenant(tenant):
    config=SourceConfig(**dict(tenant))
    snapshot=tenant.get('schema_config_json') or {}
    # Review 3.4: snapshot rusak dilaporkan sebagai kegagalan teknis yang jelas, bukan galat mentah.
    try:
        if isinstance(snapshot,str):snapshot=json.loads(snapshot)
    except ValueError as error:
        from app.services.sql_guard import SqlGuardError
        raise SqlGuardError('Snapshot skema sumber rusak; refresh skema diperlukan.') from error
    if not isinstance(snapshot,dict):
        from app.services.sql_guard import SqlGuardError
        raise SqlGuardError('Snapshot skema sumber rusak; refresh skema diperlukan.')
    metadata=snapshot.get('source') or {}
    return config.model_copy(update={k:metadata[k] for k in ('server_version','table_case_sensitive','column_case_sensitive') if k in metadata})


def tenant_dialect(fn):
    signature=inspect.signature(fn)
    @wraps(fn)
    async def wrapper(*args,**kwargs):
        tenant=signature.bind(*args,**kwargs).arguments['tenant']
        with source_scope(source_from_tenant(tenant)):
            return await fn(*args,**kwargs)
    return wrapper

def source_for_chat(fn):
    signature=inspect.signature(fn)
    @wraps(fn)
    async def wrapper(*args,**kwargs):
        if current_tenant_row() is not None:return await fn(*args,**kwargs)
        values=signature.bind(*args,**kwargs).arguments
        if fn.__globals__['pure_social_kind'](values['question']):return await fn(*args,**kwargs)
        tenant=await fn.__globals__['resolve_tenant'](values['core_pool'],values['branch_code'])
        token=_tenant.set(tenant)
        try:
            config=source_from_tenant(tenant)
            with source_scope(config):
                result=await fn(*args,**kwargs)
                if isinstance(result,dict):result.setdefault('database_source',source_metadata(tenant))
                return result
        finally:_tenant.reset(token)
    return wrapper

def validate_snapshot(row,schema):
    source=(schema or {}).get('source') or {}
    config=SourceConfig(**dict(row))
    if source.get('fingerprint'):
        if source['fingerprint']!=source_fingerprint(row):raise ValueError('Sumber berubah; refresh skema diperlukan')
    elif config.db_engine!='postgresql' or config.source_revision!=1 or config.db_schemas!=['public']:
        raise ValueError('Skema engine ini belum diverifikasi; refresh skema diperlukan')
    return source

@contextmanager
def source_scope(value):
    config=value if isinstance(value,SourceConfig) else SourceConfig(**value)
    token=_source.set(config)
    try:yield config
    finally:_source.reset(token)

def source_from_schema(schema):
    metadata=schema.get('source') or {}
    return SourceConfig(db_engine=metadata.get('db_engine',schema.get('db_engine','postgresql')),
        db_name=metadata.get('database',schema.get('database','')),
        db_schemas=metadata.get('schemas',schema.get('schemas')),
        server_version=metadata.get('server_version'),
        table_case_sensitive=metadata.get('table_case_sensitive'),
        column_case_sensitive=metadata.get('column_case_sensitive'))

def schema_dialect(fn):
    signature=inspect.signature(fn)
    if inspect.iscoroutinefunction(fn):
        @wraps(fn)
        async def asynchronous(*args,**kwargs):
            bound=signature.bind(*args,**kwargs)
            schema=bound.arguments.get('schema_config') or {}
            with source_scope(source_from_schema(schema)):return await fn(*args,**kwargs)
        return asynchronous
    @wraps(fn)
    def wrapper(*args,**kwargs):
        bound=signature.bind(*args,**kwargs)
        schema=bound.arguments.get('schema_config') or {}
        with source_scope(source_from_schema(schema)):return fn(*args,**kwargs)
    return wrapper

def result_dialect(fn):
    @wraps(fn)
    def wrapper(value,*args,**kwargs):
        metadata=value.get('database_source') if isinstance(value,dict) else None
        if not metadata:return fn(value,*args,**kwargs)
        with source_scope(source_from_schema({'source':metadata})):return fn(value,*args,**kwargs)
    return wrapper

def source_fingerprint(row):
    row=dict(row)
    config=SourceConfig(**row)
    row.update({k:v for k,v in config.model_dump().items() if k in {'db_engine','db_port','db_schemas','connection_options','source_revision'}})
    values={key:row.get(key) for key in ('db_engine','db_host','db_port','db_name',
        'db_username','db_password','db_schemas','connection_options','source_revision')}
    values['id']=row.get('db_connection_id',row.get('id'))
    return hashlib.sha256(json.dumps(values,sort_keys=True,default=str).encode()).hexdigest()

def source_metadata(row=None):
    from app.services.sql_guard import PROFILE_VERSION
    row=row or current_tenant_row()
    if not row:
        config=current_source()
        return {'db_engine':config.db_engine,'dialect':config.dialect,'database':config.db_name,
            'schemas':config.db_schemas,'server_version':config.server_version,
            'dialect_profile_version':1,'sql_security_profile_version':PROFILE_VERSION,
            'table_case_sensitive':config.exact_tables,'column_case_sensitive':config.exact_columns}
    config=SourceConfig(**dict(row))
    return {'db_engine':config.db_engine,'dialect':config.dialect,'database':config.db_name,
        'server_version':current_source().server_version,
        'dialect_profile_version':1,'sql_security_profile_version':PROFILE_VERSION,
        'schemas':config.db_schemas,'revision':config.source_revision,'fingerprint':source_fingerprint(row)}


def audit_source_matches(stored,active):
    if stored and stored.get('fingerprint'):
        return stored['fingerprint']==(active or {}).get('fingerprint')
    # Old audits predate source identity. Only the original PostgreSQL source
    # revision is eligible for rerun; switching to another engine is not.
    return not active or active.get('db_engine','postgresql')=='postgresql' and active.get('revision',1)==1

def dialect_instruction():
    source=current_source();profile=ENGINES[source.db_engine]
    syntax={'postgresql':'LIMIT, EXTRACT, ILIKE, TRUE/FALSE',
        'mysql':'LIMIT, YEAR/MONTH/DATE, backtick identifiers; use LOWER(column) LIKE LOWER(pattern) when case-insensitive matching is required',
        'mariadb':'LIMIT, YEAR/MONTH/DATE, backtick identifiers; use LOWER(column) LIKE LOWER(pattern) when case-insensitive matching is required',
        'sqlserver':'TOP or OFFSET/FETCH, YEAR/MONTH/CAST AS date, square-bracket identifiers, bit=0/1; no ILIKE, LIMIT, :: casts, DATE_TRUNC, EXTRACT or GENERATE_SERIES',
        'clickhouse':'LIMIT, toYear/toMonth/toDate/toStartOfMonth/formatDateTime, backtick identifiers; use count/sum/CASE or supported native aggregates. '
            "Date bounds are plain literals ('2023-01-01') or toDate('2023-01-01'); toDateTime, toDateTime64, toStartOfYear, toString, now() and today() are outside the verifier profile and get rejected. "
            'Preserve NULLs and fact grain. No SETTINGS, FORMAT, external/table functions, system catalog queries or cross-database access'}[source.db_engine]
    return ('\nDATABASE SOURCE (authoritative): '+profile['name']+'; version='+str(source.server_version or 'not recorded')+'; database='+source.db_name+
        '; schemas='+json.dumps(source.db_schemas)+'; dialect='+source.dialect+'.\n'
        'Generate native read-only SQL for this source: '+syntax+'. '
        'Do not use syntax from other database examples. Keep metrics, physical sources, periods, filters, ranking and dimensions unchanged. '
        'Use the effective tenant schema/KB. No stored procedures, external sources or cross-database access.\n')

def engine_catalog():
    result=[]
    for engine,profile in ENGINES.items():
        available=importlib.util.find_spec(profile['driver']) is not None
        odbc=None
        if engine=='sqlserver' and available:
            import pyodbc
            odbc='ODBC Driver 18 for SQL Server' in pyodbc.drivers()
            available=available and odbc
        result.append({'id':engine,**profile,'available':available,'odbc_driver_available':odbc})
    return result
