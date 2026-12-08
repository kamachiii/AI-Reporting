"""K3: profil dialek per engine. Nilai di sini menyalin perilaku cabang engine sebelum refaktor; mengubahnya berarti
mengubah perilaku verifier, adapter, atau introspeksi, jadi harus disengaja."""
import pytest

from app.services.database_adapters import TenantDatabaseError, parse_plan, quote_identifier
from app.services.database_source import ENGINES, SourceConfig, audit_source_matches, validate_connection_options
from app.services.dialek import DIALEK, dari_sqlglot, dialek, dialek_longgar
from app.services.native_sql_dialect import PlatformMariaDB, PlatformMySQL, parser_dialect

pytestmark = pytest.mark.contract


def test_profil_engine_sama_dengan_tabel_lama():
    assert ENGINES == {
        'postgresql': {'name': 'PostgreSQL', 'port': 5432, 'dialect': 'postgres', 'driver': 'asyncpg', 'schema': 'public'},
        'mysql': {'name': 'MySQL', 'port': 3306, 'dialect': 'mysql', 'driver': 'aiomysql', 'schema': None},
        'mariadb': {'name': 'MariaDB', 'port': 3306, 'dialect': 'mysql', 'driver': 'aiomysql', 'schema': None},
        'sqlserver': {'name': 'SQL Server', 'port': 1433, 'dialect': 'tsql', 'driver': 'pyodbc', 'schema': 'dbo'},
        'clickhouse': {'name': 'ClickHouse', 'port': 8443, 'dialect': 'clickhouse', 'driver': 'clickhouse_connect',
                       'schema': None},
    }


@pytest.mark.parametrize('engine,nama,harapan', [
    ('postgresql', 'a"b', '"a""b"'), ('clickhouse', 'a"b', '"a""b"'), ('mysql', 'a`b', '`a``b`'),
    ('mariadb', 'a`b', '`a``b`'), ('sqlserver', 'a]b', '[a]]b]'), ('engine_lain', 'x', '"x"'),
])
def test_kutip_identifier(engine, nama, harapan):
    assert quote_identifier(nama, engine) == harapan


@pytest.mark.parametrize('nama', ['', None, 'a\x00b'])
def test_identifier_tidak_valid_ditolak(nama):
    with pytest.raises(ValueError):
        dialek('postgresql').kutip(nama)


@pytest.mark.parametrize('engine,skema,tabel,kolom', [
    ('postgresql', ['public'], True, True), ('mysql', ['dms'], True, False), ('mariadb', ['dms'], True, False),
    ('sqlserver', ['dbo'], False, False), ('clickhouse', ['dms'], True, True),
])
def test_bawaan_cakupan_dan_huruf(engine, skema, tabel, kolom):
    c = SourceConfig(db_engine=engine, db_name='dms')
    assert (c.db_schemas, c.exact_tables, c.exact_columns) == (skema, tabel, kolom)


@pytest.mark.parametrize('engine', ['mysql', 'mariadb', 'clickhouse'])
def test_engine_satu_database_menolak_skema_lain(engine):
    with pytest.raises(ValueError):
        SourceConfig(db_engine=engine, db_name='dms', db_schemas=['lain'])


def test_port_clickhouse_tanpa_tls():
    assert SourceConfig(db_engine='clickhouse', connection_options={'tls_mode': 'disable'}).db_port == 8123
    assert SourceConfig(db_engine='mysql', connection_options={'tls_mode': 'disable'}).db_port == 3306


def test_opsi_tls_per_engine():
    from app.services.database_source import ConnectionOptions
    with pytest.raises(ValueError, match='SQL Server memakai trust store'):
        validate_connection_options('sqlserver', ConnectionOptions(ca_file='ca.pem'))
    validate_connection_options('sqlserver', ConnectionOptions(server_hostname='db.contoh'))
    for engine in ('postgresql', 'mysql', 'mariadb', 'clickhouse'):
        with pytest.raises(ValueError, match='server_hostname tidak didukung'):
            validate_connection_options(engine, ConnectionOptions(server_hostname='db.contoh'))


def test_audit_lama_hanya_postgres_revisi_satu():
    assert audit_source_matches(None, {'db_engine': 'postgresql', 'revision': 1})
    assert not audit_source_matches(None, {'db_engine': 'mysql', 'revision': 1})
    assert not audit_source_matches(None, {'db_engine': 'postgresql', 'revision': 2})


def test_batas_waktu_sesi_adapter():
    assert dialek('mysql').sql_batas_waktu(1500) == ('SET SESSION MAX_EXECUTION_TIME = %s', 1500)
    assert dialek('mariadb').sql_batas_waktu(1500) == ('SET SESSION max_statement_time = %s', 1.5)
    assert dialek('sqlserver').odbc and not dialek('mysql').odbc


def test_klasifikasi_galat_clickhouse_dan_sqlserver():
    class GalatCH(Exception):
        code = 159
    assert TenantDatabaseError('clickhouse', GalatCH()).failure_info['code'] == 'query_timeout'
    konversi = GalatCH(); konversi.code = 6
    info = TenantDatabaseError('clickhouse', konversi).failure_info
    assert info['code'] == 'sql_invalid' and info['cause'] == 'invalid_value_conversion'
    galat_ms = Exception('42S02', '[Microsoft][ODBC] Invalid object name (208)')
    assert TenantDatabaseError('sqlserver', galat_ms).failure_info['admin_detail']['native_code'] == 208
    # Engine tak dikenal tetap dibungkus seperti sebelumnya.
    assert TenantDatabaseError('lain', ValueError('x')).failure_info['code'] == 'application_failure'


def test_rencana_sqlserver_dibaca_dari_xml():
    xml = '<ShowPlanXML><Stmt StatementType="SELECT" EstimateRows="7" StatementSubTreeCost="0.5"/></ShowPlanXML>'
    assert parse_plan('sqlserver', xml)['plan_rows'] == 7
    assert parse_plan('mysql', {'query_block': {'rows': 3}})['plan_rows'] == 3


def test_varian_mariadb_dan_dialek_sqlglot():
    assert parser_dialect('mysql', engine='mariadb') is PlatformMariaDB
    assert parser_dialect('mysql', engine='mysql') is PlatformMySQL
    assert dari_sqlglot('postgres').boolean_asli and not dari_sqlglot('tsql').boolean_asli
    with pytest.raises(ValueError):
        dari_sqlglot('oracle')


def test_flag_verifier_hanya_pada_engine_asalnya():
    assert {k for k, d in DIALEK.items() if d.identifier_sqlglot} == {'postgresql'}
    assert {k for k, d in DIALEK.items() if d.alias_di_having} == {'mysql', 'mariadb', 'clickhouse'}
    assert {k for k, d in DIALEK.items() if d.kolom_ikut_snapshot} == {'sqlserver', 'clickhouse'}
    assert {k for k, d in DIALEK.items() if d.tolak_fungsi_tabel or d.tolak_settings_format or d.fungsi_native} \
        == {'clickhouse'}
    assert {k for k, d in DIALEK.items() if d.perluas_alias_order} == {'sqlserver', 'mariadb'}
    assert {k for k, d in DIALEK.items() if d.template_asli} == {'postgresql'}
    assert dialek_longgar('tidak_ada').kutip('x') == '"x"'
    with pytest.raises(ValueError):
        dialek('tidak_ada')
