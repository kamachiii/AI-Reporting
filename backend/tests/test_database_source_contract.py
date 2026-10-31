import asyncio
import json
from unittest.mock import AsyncMock
import pytest
from app.services.database_source import source_fingerprint,source_scope,current_source,tenant_dialect,validate_snapshot
from app.services.source_probe import current_schema_loaded,probe_source
from app.services.sql_guard import verify_sql
from app.routers.admin.db_connections import DbConnectionCreate,merge_connection_source
from app.services.kb_scope import example_engine_applies


def test_source_audit_records_profile_versions():
    from app.services.database_source import source_metadata
    with source_scope({'db_engine':'sqlserver'}):
        meta=source_metadata()
        assert meta['db_engine']=='sqlserver' and meta['dialect_profile_version']==1
        from app.services.sql_guard import PROFILE_VERSION
        assert meta['sql_security_profile_version']==PROFILE_VERSION


def test_admin_audit_keeps_original_and_final_sql_separately():
    from app.services.vanna_engine import _percobaan_sql_untuk_audit
    result=_percobaan_sql_untuk_audit({'verdict_per_sql':[{'sql':'SELECT n FROM t','sql_final_verifier':'SELECT TOP 500 n FROM t','ok':True}]})
    assert result[0]['sql']=='SELECT n FROM t' and result[0]['final_sql']=='SELECT TOP 500 n FROM t'


def test_refresh_snapshot_must_match_revision_and_connection():
    row={'id':10,'db_engine':'sqlserver','db_name':'dms'}
    schema={'tables':{'sales':{}},'source':{'fingerprint':source_fingerprint(row)}}
    assert current_schema_loaded(row,json.dumps([schema]))
    for patch in [{'id':11},{'source_revision':2},{'db_name':'other'}]:
        assert not current_schema_loaded({**row,**patch},[schema])
        with pytest.raises(ValueError):validate_snapshot({**row,**patch},schema)
    assert not current_schema_loaded(row,[{}])


def test_legacy_postgres_snapshot_remains_valid_only_for_original_scope():
    assert current_schema_loaded({'db_name':'dms'},[{'tables':{'sales':{}}}])
    for patch in [{'db_engine':'mysql'},{'source_revision':2},{'db_schemas':['other']}]:
        assert not current_schema_loaded({'db_name':'dms',**patch},[{'tables':{'sales':{}}}])


def test_historical_sql_cannot_be_replayed_by_export_after_source_change():
    from app.services.database_source import audit_source_matches
    assert audit_source_matches({'fingerprint':'same'},{'fingerprint':'same'})
    assert not audit_source_matches({'fingerprint':'old'},{'fingerprint':'new'})
    assert not audit_source_matches(None,{'db_engine':'mysql','revision':1})
    assert not audit_source_matches(None,{'db_engine':'postgresql','revision':2})
    assert audit_source_matches(None,{'db_engine':'postgresql','revision':1})


def test_invalid_probe_is_a_specific_failure_not_batch_loss():
    result=asyncio.run(probe_source({'db_engine':'oracle'}))
    assert result['status']=='disconnected' and result['error_type']=='ValidationError'
    assert not result['vanna_ready']


def test_legacy_update_preserves_native_engine_and_tls_without_changing_password():
    old={'db_engine':'mysql','db_name':'old','db_port':3307,'db_schemas':['old'],'connection_options':{'tls_mode':'require'},'source_revision':8}
    payload=DbConnectionCreate(name='Renamed',db_host='localhost',db_port=3307,db_name='new',db_username='reader',db_password='')
    source=merge_connection_source(payload,old)
    assert source.db_engine=='mysql' and source.db_schemas==['new']
    assert source.connection_options.tls_mode=='require' and source.db_port==3307


@pytest.mark.parametrize('engine',['mysql','mariadb','sqlserver'])
def test_postgres_examples_never_become_native_examples(engine):
    with source_scope({'db_engine':engine}):
        assert not example_engine_applies({'sql_example':'SELECT 1'})
        assert example_engine_applies({'metadata':{'db_engine':engine},'sql_example':'SELECT 1'})
        assert not example_engine_applies({'metadata':{'db_engine':'postgresql'},'sql_example':'SELECT 1'})


def test_tenant_helpers_set_source_and_reset_it_after_failure():
    @tenant_dialect
    async def read(tenant):
        assert current_source().db_engine=='sqlserver'
        assert current_source().server_version=='17.0'
        raise RuntimeError('test failure')
    with pytest.raises(RuntimeError):asyncio.run(read({'db_engine':'sqlserver','schema_config_json':json.dumps({'source':{'server_version':'17.0'}})}))
    assert current_source().db_engine=='postgresql'


@pytest.mark.parametrize('engine,schema_name,quote',[
    ('postgresql','public','"'),('sqlserver','dbo','"')])
def test_physical_case_and_qualified_ctes_do_not_merge_tables(engine,schema_name,quote):
    schema={'source':{'db_engine':engine,'database':'dealer','schemas':[schema_name,'reporting'],
        'table_case_sensitive':True,'column_case_sensitive':engine=='postgresql'},
        'tables':{'Sales':{'columns':[{'name':'PublicValue'}]},
                  'reporting.Sales':{'columns':[{'name':'OtherValue'}]}}}
    name=f'{quote}Sales{quote}'
    good=f'SELECT {quote}PublicValue{quote} FROM {name}'
    assert verify_sql(good,schema)['ok']
    assert not verify_sql(f'SELECT {quote}OtherValue{quote} FROM {name}',schema)['ok']
    cte=f'WITH x AS (SELECT * FROM reporting.{name}) SELECT {quote}OtherValue{quote} FROM x'
    assert verify_sql(cte,schema)['ok']
    assert not verify_sql(cte.replace('OtherValue','PublicValue'),schema)['ok']
    assert not verify_sql(f'SELECT * FROM secret.{name}',schema)['ok']
    assert not verify_sql(f'SELECT * FROM {name}',schema,kb_forbidden=['Sales'])['ok']


def test_postgres_quoted_column_never_reads_case_variant_outside_allowlist():
    schema={'tables':{'sales':{'columns':[{'name':'Visible'}]}}}
    assert verify_sql('SELECT "Visible" FROM sales',schema)['ok']
    assert not verify_sql('SELECT "visible" FROM sales',schema)['ok']
    assert not verify_sql('SELECT visible FROM sales',schema)['ok']


@pytest.mark.parametrize('engine',['mysql','mariadb'])
def test_mysql_exact_table_identity_and_case_insensitive_columns(engine):
    schema={'source':{'db_engine':engine,'database':'dealer','schemas':['dealer'],'table_case_sensitive':True},
        'tables':{'Sales':{'columns':[{'name':'Visible'}]}}}
    assert verify_sql('SELECT visible FROM dealer.`Sales`',schema)['ok']
    assert not verify_sql('SELECT visible FROM dealer.sales',schema)['ok']
    assert not verify_sql('SELECT visible FROM secret.`Sales`',schema)['ok']
    assert not verify_sql('SELECT visible FROM dealer.`Sales`',schema,kb_forbidden=['Sales'])['ok']


@pytest.mark.parametrize('engine',['mysql','mariadb','sqlserver'])
def test_native_calendar_metadata_and_context_preserve_month_and_year(engine):
    from app.services.result_semantics import result_column_metadata
    from app.services.previous_result_context import previous_result_context
    sql="SELECT YEAR(tanggal) AS yr,MONTH(tanggal) AS mo,COUNT(*) AS n FROM untt_penjualan WHERE tanggal >= '2024-01-01' AND tanggal < '2025-01-01' GROUP BY YEAR(tanggal),MONTH(tanggal)"
    with source_scope({'db_engine':engine,'db_name':'dealer'}):
        meta=result_column_metadata(sql,['yr','mo','n'])
        assert meta['yr']['period_unit']=='year'
        assert meta['mo']['period_unit']=='month'
        assert meta['n']['aggregation']=='count'
        context=previous_result_context({'sql':sql,'columns':['yr','mo','n'],'rows':[[2024,2,4]],'row_count':1})
        assert context['database_source']['db_engine']==engine
        assert context['tabs'][0]['rows']==[[2024,2,4]]
