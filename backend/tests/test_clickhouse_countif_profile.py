"""Audit13736: a native conditional count must retain access and numeric kinds."""
import pytest

from app.services.database_source import source_scope
from app.services.sql_guard import verify_sql
from app.services.result_semantics import result_column_metadata
from app.services.summary_evidence import build_summary_evidence


def schema(engine='clickhouse'):
    return {'source':{'db_engine':engine,'database':'fixture','schemas':['fixture']},
            'tables':{'purchases':{'columns':[{'name':'hpunit','type':'Nullable(Decimal(20,4))'},
                                             {'name':'branch','type':'String'}]}}}


def test_conditional_count_extension_is_engine_specific_and_keeps_profile18_frozen():
    from app.services import sql_guard
    assert sql_guard.SQL_FEATURE_PROFILE_V18['version'] == 18
    assert 'CountIf' not in sql_guard.SQL_FEATURE_PROFILE_V18['functions']
    assert sql_guard.PROFILE_VERSION == 19


@pytest.mark.parametrize('query', [
    'SELECT countIf(hpunit=0) AS n FROM purchases',
    'SELECT branch,countIf(hpunit IS NULL) AS n FROM purchases GROUP BY branch',
    'WITH p AS(SELECT hpunit FROM purchases) SELECT countIf(hpunit>0) AS n FROM p',
    'SELECT countIf(1=1) AS n FROM purchases',
])
def test_native_conditional_count_is_accepted_without_rewriting_its_predicate(query):
    verdict = verify_sql(query, schema())
    assert verdict['ok'], verdict
    assert 'countIf(' in verdict['detail']['final_sql']
    assert 'LIMIT 500' in verdict['detail']['final_sql']


@pytest.mark.parametrize('engine', ['postgresql','mysql','mariadb','sqlserver'])
def test_clickhouse_countif_is_not_advertised_for_other_engines(engine):
    assert not verify_sql('SELECT countIf(hpunit=0) AS n FROM purchases', schema(engine))['ok']


@pytest.mark.parametrize('query', [
    'SELECT countIf(secret=0) FROM purchases',
    'SELECT countIf((SELECT hpunit FROM private.purchases)=0) FROM purchases',
    'SELECT countIf(sleep(1)=0) FROM purchases',
    "SELECT countIf(readFile('/etc/passwd')='x') FROM purchases",
    "SELECT countIf(hpunit=0) FROM url('https://example.com/data','CSV')",
    'SELECT countIf(hpunit=0) FROM purchases SETTINGS readonly=0',
    "SELECT countIf(hpunit=0) FROM purchases INTO OUTFILE '/tmp/result.csv'",
    'SELECT countIf(hpunit=0) FROM purchases; DELETE FROM purchases',
])
def test_conditional_count_does_not_hide_arguments_sources_or_writes(query):
    assert not verify_sql(query, schema())['ok']


def test_counting_a_money_predicate_is_a_quantity_not_a_money_measure():
    sql='SELECT branch,countIf(hpunit=0) AS zeros,countIf(hpunit IS NULL) AS missing FROM purchases GROUP BY branch'
    with source_scope({'db_engine':'clickhouse'}):
        metadata=result_column_metadata(sql,['branch','zeros','missing'])
        evidence=build_summary_evidence(sql,['branch','zeros','missing'],[['A',1,2]],1)
    for name in ['zeros','missing']:
        assert metadata[name]['kind']=='quantity'
        assert metadata[name]['aggregation']=='count' and metadata[name]['additive']
    assert not evidence['metric_values']['money']
    assert set(evidence['metric_values']['quantity'])=={1,2}


def test_conditional_count_ratio_is_not_additive():
    sql='SELECT countIf(hpunit=0)/count(*) AS share FROM purchases'
    with source_scope({'db_engine':'clickhouse'}):
        metadata=result_column_metadata(sql,['share'])
    assert metadata['share']['aggregation']=='ratio' and not metadata['share']['additive']
