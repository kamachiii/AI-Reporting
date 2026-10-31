"""Native daily date expressions remain read-only and source-scoped."""
import pytest

from app.services.sql_guard import verify_sql


def test_date_profile_extension_preserves_previous_profile():
    from app.services.sql_guard import SQL_FEATURE_PROFILE_V16, SQL_FEATURE_PROFILE_V17, PROFILE_VERSION
    assert SQL_FEATURE_PROFILE_V16['version']==16 and 'Date' not in SQL_FEATURE_PROFILE_V16['functions']
    assert SQL_FEATURE_PROFILE_V17['functions']==SQL_FEATURE_PROFILE_V16['functions']+['Date']
    assert SQL_FEATURE_PROFILE_V17['version']==17 and PROFILE_VERSION==19


def schema(engine):
    return {'source': {'db_engine': engine, 'database': 'fixture',
                       'schemas': ['public' if engine=='postgresql' else 'dbo' if engine=='sqlserver' else 'fixture']},
            'tables': {'sales': {'columns': [{'name':'tanggal','type':'datetime'}, {'name':'nominal','type':'decimal'}]}}}


@pytest.mark.parametrize('engine,expression', [
    ('postgresql','DATE(tanggal)'),('mysql','DATE(tanggal)'),('mariadb','DATE(tanggal)'),
    ('sqlserver','CAST(tanggal AS date)'),('clickhouse','DATE(tanggal)'),('clickhouse','toDate(tanggal)'),
])
def test_native_daily_date_grouping_is_accepted(engine,expression):
    sql=f'SELECT {expression} AS hari,COUNT(*) AS n FROM sales GROUP BY {expression} ORDER BY hari'
    verdict=verify_sql(sql,schema(engine))
    assert verdict['ok'],verdict


@pytest.mark.parametrize('sql', [
    'SELECT DATE(unknown_column) FROM sales',
    'SELECT DATE((SELECT tanggal FROM other.sales)) FROM sales',
    "SELECT DATE(readFile('/etc/passwd')) FROM sales",
    "SELECT DATE(tanggal) FROM url('https://example.com/data','CSV')",
    'SELECT DATE(tanggal) FROM sales; DELETE FROM sales',
    'SELECT DATE(tanggal) FROM sales SETTINGS readonly=0',
    'SELECT DATE(tanggal) INTO OUTFILE \'/tmp/out.csv\' FROM sales',
])
def test_native_date_does_not_open_columns_sources_or_writes(sql):
    assert not verify_sql(sql,schema('clickhouse'))['ok']
