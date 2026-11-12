"""Reporting grammar additions retain object access and execution limits."""
import pytest

from app.services.sql_guard import verify_sql

SCHEMA={'tables':{'sales':{'columns':[{'name':name} for name in ('year','model','unit')]}}}


@pytest.mark.parametrize('function',['RANK','DENSE_RANK'])
def test_window_ranking_function_is_allowed_in_direct_and_cte_reporting(function):
    direct=f'SELECT year,model,unit,{function}() OVER (PARTITION BY year ORDER BY unit DESC) AS position FROM sales'
    assert verify_sql(direct,SCHEMA)['ok']
    cte=f'WITH ranked AS ({direct}) SELECT year,model,unit,position FROM ranked WHERE position<=2'
    assert verify_sql(cte,SCHEMA)['ok']
    assert verify_sql(f'SELECT {function}() OVER () AS peer_rank FROM sales',SCHEMA)['ok']


@pytest.mark.parametrize('predicate',['IS DISTINCT FROM','IS NOT DISTINCT FROM'])
@pytest.mark.parametrize('value',['NULL',"'A'",'model'])
def test_null_safe_comparison_is_allowed_without_rewriting_its_null_meaning(predicate,value):
    sql=f'SELECT model FROM sales WHERE model {predicate} {value}'
    verdict=verify_sql(sql,SCHEMA)
    assert verdict['ok'] and predicate in verdict['detail']['final_sql']


@pytest.mark.parametrize('sql',[
    'SELECT model,RANK() OVER (ORDER BY password) FROM sales',
    'SELECT model,DENSE_RANK() OVER (PARTITION BY password ORDER BY unit) FROM sales',
    'SELECT model FROM sales WHERE password IS DISTINCT FROM NULL',
    'SELECT model FROM secrets WHERE model IS NOT DISTINCT FROM NULL',
    'SELECT RANK(pg_sleep(1)) OVER (ORDER BY unit) FROM sales',
    'SELECT RANK(unit) OVER (ORDER BY unit) FROM sales',
    'SELECT DENSE_RANK(unit) OVER (ORDER BY unit) FROM sales',
    'SELECT RANK() FROM sales',
    'SELECT DENSE_RANK() FROM sales',
    'SELECT model FROM sales WHERE unit IS DISTINCT FROM pg_sleep(1)',
    'SELECT model,RANK() OVER (ORDER BY unit) FROM sales; DELETE FROM sales',
    'WITH changed AS (DELETE FROM sales RETURNING unit) SELECT RANK() OVER (ORDER BY unit) FROM changed',
    'SELECT model,RANK() OVER (ORDER BY unit) INTO new_table FROM sales',
    'SELECT model,RANK() OVER (ORDER BY unit) FROM sales FOR UPDATE',
    'SELECT model,RANK() OVER (ORDER BY unit) FROM sales LIMIT 501',
])
def test_new_reporting_grammar_does_not_accept_hidden_objects_side_effects_or_overloads(sql):
    assert not verify_sql(sql,SCHEMA)['ok'],sql


def test_null_safe_and_window_reporting_still_obeys_kb_denylist_and_custom_budget():
    sql='SELECT model,RANK() OVER (ORDER BY unit) FROM sales WHERE model IS DISTINCT FROM NULL'
    assert not verify_sql(sql,SCHEMA,kb_forbidden=['sales'])['ok']
    assert not verify_sql(sql,SCHEMA,budget={'kedalaman_ast':2})['ok']


def test_profile_v10_is_versioned_without_retroactively_expanding_v9():
    from app.services.sql_guard import PROFILE_VERSION,SQL_FEATURE_PROFILE_V9,SQL_FEATURE_PROFILE_V10
    assert SQL_FEATURE_PROFILE_V9['version']==9
    assert SQL_FEATURE_PROFILE_V10['version']==10
    assert PROFILE_VERSION>=10
    assert 'NullSafeNEQ' not in SQL_FEATURE_PROFILE_V9['node_types']
    assert 'rank' not in SQL_FEATURE_PROFILE_V9['anonymous_functions']

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
