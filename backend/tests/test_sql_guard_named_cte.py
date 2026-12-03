"""Declared derived-column names do not relax physical column access."""
import pytest
import sqlglot
from app.services.sql_guard import verify_sql

SCHEMA={'tables':{'sales':{'columns':[{'name':'id'},{'name':'amount'}]},
                  'blocked':{'columns':[{'name':'secret'}]}}}


@pytest.mark.parametrize('sql',[
    'WITH c(nomor,nilai) AS (VALUES (1,10),(2,20)) SELECT nomor,nilai FROM c',
    'WITH c(x) AS (VALUES (1,2)) SELECT x,column2 FROM c',
    'WITH c AS (VALUES (1,2)) SELECT column1,column2 FROM c',
    'WITH c(x,y) AS (SELECT id,amount FROM sales) SELECT x,y FROM c',
    'WITH c(a,b) AS (SELECT id,amount FROM sales) SELECT q.z,q.b FROM c q(z)',
    'WITH c(x,y) AS (SELECT id,amount FROM sales), d AS (SELECT * FROM c) SELECT d.x,d.y FROM d',
])
def test_named_cte_and_partial_reference_aliases_are_accepted(sql):
    assert verify_sql(sql,SCHEMA)['ok'],verify_sql(sql,SCHEMA)


@pytest.mark.parametrize('sql',[
    'WITH c(x,y) AS (SELECT id,secret FROM sales) SELECT x,y FROM c',
    'WITH c(x) AS (SELECT secret FROM blocked) SELECT x FROM c',
    'WITH c(x,y) AS (VALUES(1,2)) SELECT password FROM c',
    'WITH c(x) AS (VALUES(pg_sleep(1))) SELECT x FROM c',
    'WITH c(x,y) AS (SELECT id,amount FROM sales) SELECT q.id FROM c q',
    'WITH c(x) AS (VALUES(1)), d(x) AS (VALUES(2)) SELECT x FROM c JOIN d ON c.x=d.x',
])
def test_named_outputs_retain_hidden_object_function_and_ambiguity_checks(sql):
    assert not verify_sql(sql,SCHEMA,kb_forbidden=['blocked'])['ok']


def test_named_derived_star_does_not_reintroduce_a_hidden_physical_column():
    schema={'tables':{'sales':{'columns':[{'name':'id'}]}}}
    verdict=verify_sql('WITH c(x) AS (SELECT * FROM sales) SELECT x FROM c',schema)
    assert verdict['ok']
    statement = sqlglot.parse_one(verdict['detail']['final_sql'], read='postgres')
    projected = statement.args['with_'].expressions[0].this.expressions
    assert [(column.table, column.name) for column in projected] == [('sales', 'id')]


def test_physical_column_list_cannot_map_an_allowed_name_to_a_hidden_position():
    # Actual physical order may include columns hidden by the role. Renaming
    # that order cannot be inferred from the filtered effective schema.
    schema={'tables':{'sales':{'columns':[{'name':'amount'}]}}}
    verdict=verify_sql('SELECT s.amount FROM sales s(amount,other)',schema)
    assert not verdict['ok'] and verdict['gate']=='whitelist'
    assert verify_sql('WITH safe AS(SELECT amount FROM sales) SELECT s.visible FROM safe s(visible)',schema)['ok']

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
