import asyncio
import pytest
from app.services.database_source import SourceConfig, source_scope, current_dialect, source_fingerprint


@pytest.mark.parametrize('engine,port,dialect,schemas',[
    ('postgresql',5432,'postgres',['public']),('mysql',3306,'mysql',['dealer']),
    ('mariadb',3306,'mysql',['dealer']),('sqlserver',1433,'tsql',['dbo'])])
def test_source_defaults(engine,port,dialect,schemas):
    source=SourceConfig(db_engine=engine,db_name='dealer')
    assert source.db_port==port and source.db_schemas==schemas
    with source_scope(source): assert current_dialect()==dialect
    assert current_dialect()=='postgres'

def test_unknown_engine_and_arbitrary_connection_options_rejected():
    for data in [{'db_engine':'oracle'},{'db_engine':'sqlserver','connection_options':{'odbc_connect':'injected'}}]:
        with pytest.raises(ValueError):SourceConfig(**data)

def test_admin_connection_options_reject_ca_and_hostname_outside_verify_mode():
    from app.services.database_source import ConnectionOptions,validate_connection_options
    with pytest.raises(ValueError,match='mode Verifikasi'):
        validate_connection_options('postgresql',ConnectionOptions(tls_mode='require',ca_file='/srv/ca.pem'))
    with pytest.raises(ValueError,match='SQL Server'):
        validate_connection_options('sqlserver',ConnectionOptions(ca_file='/srv/ca.pem'))
    with pytest.raises(ValueError,match='hostname'):
        validate_connection_options('postgresql',ConnectionOptions(server_hostname='db.internal'))
    validate_connection_options('postgresql',ConnectionOptions())
    validate_connection_options('sqlserver',ConnectionOptions(server_hostname='db.internal'))

def test_fingerprint_changes_with_credentials_and_source_without_exposing_secrets():
    row={'id':1,'db_name':'dealer','db_password':'encrypted-secret','source_revision':1}
    first=source_fingerprint(row)
    assert 'secret' not in first
    for key,value in [('db_password','new-secret'),('source_revision',2),('db_engine','mysql'),('db_schemas',['other'])]:
        assert source_fingerprint({**row,key:value})!=first

def test_dialect_context_is_task_local():
    async def run(engine):
        with source_scope(SourceConfig(db_engine=engine)):
            await asyncio.sleep(0)
            return current_dialect()
    async def pair():return await asyncio.gather(run('mysql'),run('sqlserver'))
    assert asyncio.run(pair())==['mysql','tsql']

@pytest.mark.parametrize('engine,sql,token',[
    ('mysql','SELECT `nomor` FROM `dealer`.`sales`','LIMIT 500'),
    ('mariadb','SELECT nomor FROM dealer.sales','LIMIT 500'),
    ('sqlserver','SELECT [nomor] FROM [dbo].[sales]','TOP 500')])
def test_native_sql_is_verified_with_native_row_cap(engine,sql,token):
    from app.services.sql_guard import verify_sql
    schema={'db_engine':engine,'database':'dealer','schemas':['dealer'] if engine!='sqlserver' else ['dbo'],
        'tables':{'sales':{'columns':[{'name':'nomor','type':'integer'}]}}}
    result=verify_sql(sql,schema)
    assert result['ok'],result
    assert token in result['detail']['final_sql']
    for bad in ['DELETE FROM sales','SELECT * FROM other.sales','SELECT nomor INTO stolen FROM sales','SELECT nomor FROM sales; DELETE FROM sales']:
        assert not verify_sql(bad,schema)['ok']


@pytest.mark.parametrize('engine',['mysql','mariadb','sqlserver'])
def test_native_date_parts_are_safe_but_side_effect_functions_are_rejected(engine):
    from app.services.sql_guard import verify_sql
    schema={'db_engine':engine,'database':'dealer','tables':{'sales':{'columns':[{'name':'tanggal','type':'date'}]}}}
    for part in ('YEAR','MONTH','DAY'):
        result=verify_sql(f'SELECT {part}(tanggal) AS periode, COUNT(*) AS n FROM sales GROUP BY {part}(tanggal)',schema)
        assert result['ok'],result
    for sql in ["SELECT SLEEP(5) FROM sales", "SELECT LOAD_FILE('/etc/passwd') FROM sales", "SELECT * FROM OPENROWSET('x','y','z')"]:
        assert not verify_sql(sql,schema)['ok']
