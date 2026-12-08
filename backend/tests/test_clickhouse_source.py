import pytest
from pydantic import ValidationError

from app.services.clickhouse_adapter import clickhouse_readiness_issues
from app.services.database_source import SourceConfig, dialect_instruction, source_scope
from app.services.sql_guard import verify_sql


def schema():
    return {'source': {'db_engine': 'clickhouse', 'database': 'fixture', 'schemas': ['fixture']},
            'tables': {'sales': {'name': 'sales', 'schema': 'fixture', 'columns': [
                {'name': 'tanggal', 'type': 'Date'}, {'name': 'nominal', 'type': 'Nullable(Decimal(20, 4))'}]}}}


def test_clickhouse_native_source_and_database_scope():
    source = SourceConfig(db_engine='clickhouse', db_name='fixture', connection_options={'tls_mode': 'disable'})
    assert source.dialect == 'clickhouse' and source.db_port == 8123 and source.db_schemas == ['fixture']
    with source_scope(source):
        assert 'ClickHouse' in dialect_instruction()
    assert SourceConfig(db_engine='clickhouse', db_name='fixture').db_port == 8443
    with pytest.raises(ValidationError):
        SourceConfig(db_engine='clickhouse', db_name='fixture', db_schemas=['other'])


@pytest.mark.parametrize('sql', [
    'SELECT toYear(tanggal) AS tahun, SUM(nominal) AS nilai FROM fixture.sales GROUP BY tahun',
    "SELECT formatDateTime(tanggal, '%Y-%m') AS bulan, COUNT(*) AS n FROM sales GROUP BY bulan",
    "SELECT COUNT(*) AS n FROM sales WHERE tanggal >= toDate('2024-01-01')",
    'SELECT toYear(tanggal) AS tahun, COUNT(*) AS n FROM sales GROUP BY tahun HAVING n>1',
])
def test_native_readonly_clickhouse_reporting_is_accepted(sql):
    assert verify_sql(sql, schema())['ok']


@pytest.mark.parametrize('sql', [
    "SELECT * FROM url('https://example.com/data', 'CSV')",
    "SELECT * FROM file('/etc/passwd', 'CSV')",
    'SELECT * FROM other.sales',
    'SELECT * FROM sales SETTINGS readonly=0',
    'SELECT * FROM sales FORMAT CSV',
    'SELECT sleep(30) FROM sales',
    'DROP TABLE sales',
])
def test_clickhouse_unsafe_constructs_remain_denied(sql):
    assert not verify_sql(sql, schema())['ok']


def test_clickhouse_column_case_is_exact_even_without_quotes():
    source = schema()
    source['tables']['sales']['columns'] = [{'name': 'Amount', 'type': 'Int64'}]
    assert verify_sql('SELECT Amount FROM sales', source)['ok']
    assert not verify_sql('SELECT amount FROM sales', source)['ok']


def test_clickhouse_unverified_view_does_not_become_readable():
    source = schema()
    source['tables']['sales']['access_ready'] = False
    assert not verify_sql('SELECT nominal FROM sales', source)['ok']


def test_clickhouse_readiness_accepts_bounded_database_scoped_reader():
    values = {
        'readonly': 1,
        'join_use_nulls': 1,
        'max_execution_time': 30,
        'max_rows_to_read': 2_000_000,
        'max_result_rows': 100_001,
        'max_memory_usage': 536_870_912,
    }
    grants = [
        {'GRANT': 'GRANT SELECT ON fixture.* TO reader'},
        {'GRANT': 'GRANT SELECT ON system.processes TO reader'},
    ]
    assert clickhouse_readiness_issues(values, grants, 'fixture') == []


def test_clickhouse_readiness_reports_each_failed_setting_and_broad_grant():
    values = {
        'readonly': 1,
        'join_use_nulls': 0,
        'max_execution_time': 0,
        'max_rows_to_read': 2_000_001,
        'max_result_rows': 100_001,
        'max_memory_usage': 0,
    }
    grants = [
        {'GRANT': 'GRANT SELECT ON target.* TO reader'},
        {'GRANT': 'GRANT SELECT ON other.* TO reader'},
    ]
    issues = clickhouse_readiness_issues(values, grants, 'target')
    assert any('join_use_nulls' in issue for issue in issues)
    assert any('max_execution_time' in issue for issue in issues)
    assert any('max_rows_to_read' in issue for issue in issues)
    assert any('max_memory_usage' in issue for issue in issues)
    assert any('Grant harus SELECT langsung' in issue for issue in issues)


_FUNGSI_PROMPT_BOLEH = {
    'toYear': "SELECT toYear(tanggal) AS t, COUNT(*) AS n FROM sales GROUP BY t",
    'toMonth': "SELECT toMonth(tanggal) AS b, COUNT(*) AS n FROM sales GROUP BY b",
    'toDate': "SELECT COUNT(*) AS n FROM sales WHERE tanggal >= toDate('2024-01-01')",
    'toStartOfMonth': "SELECT toStartOfMonth(tanggal) AS b, COUNT(*) AS n FROM sales GROUP BY b",
    'formatDateTime': "SELECT formatDateTime(tanggal, '%Y-%m') AS b, COUNT(*) AS n FROM sales GROUP BY b",
}
_FUNGSI_PROMPT_DITOLAK = {
    'toDateTime': "SELECT COUNT(*) AS n FROM sales WHERE tanggal >= toDateTime('2024-01-01 00:00:00')",
    'toDateTime64': "SELECT COUNT(*) AS n FROM sales WHERE tanggal >= toDateTime64('2024-01-01 00:00:00', 3)",
    'toStartOfYear': "SELECT COUNT(*) AS n FROM sales WHERE tanggal >= toStartOfYear(toDate('2024-03-01'))",
    'toString': "SELECT toString(tanggal) AS s FROM sales",
    'now()': "SELECT COUNT(*) AS n FROM sales WHERE tanggal >= now()",
    'today()': "SELECT COUNT(*) AS n FROM sales WHERE tanggal >= today()",
}


def test_petunjuk_tanggal_clickhouse_di_prompt_sesuai_profil_verifier():
    """Prompt tidak boleh menyarankan fungsi yang ditolak verifier, dan larangannya harus nyata ditolak."""
    with source_scope(SourceConfig(db_engine='clickhouse', db_name='fixture')):
        teks = dialect_instruction()
        for nama, sql in _FUNGSI_PROMPT_BOLEH.items():
            assert nama in teks and verify_sql(sql, schema())['ok'], nama
        for nama, sql in _FUNGSI_PROMPT_DITOLAK.items():
            assert nama in teks and not verify_sql(sql, schema())['ok'], nama
