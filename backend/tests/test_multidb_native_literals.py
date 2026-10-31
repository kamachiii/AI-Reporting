"""Native string/binary constants remain data; their contents cannot become SQL."""
import pytest
from app.services.sql_guard import verify_sql

SCHEMA={'source':{'db_engine':'sqlserver','database':'fixture','schemas':['dbo']},
    'tables':{'items':{'columns':[{'name':'label'}]}}}


@pytest.mark.parametrize('literal',["N'A 日本 – é'", "N'x''; DELETE FROM items;--'", '0xff00'])
def test_sqlserver_native_literal_is_accepted_in_a_readonly_predicate(literal):
    result=verify_sql('SELECT label FROM dbo.items WHERE label='+literal,SCHEMA)
    assert result['ok'],result


@pytest.mark.parametrize('sql',[
    "SELECT label FROM dbo.items WHERE label=N'x'; DELETE FROM dbo.items",
    "SELECT label INTO dbo.stolen FROM dbo.items WHERE label=N'日本'",
    "SELECT label FROM outside.items WHERE label=N'日本'",
    "EXEC(N'DELETE FROM dbo.items')",
    "SELECT OPENROWSET('SQLNCLI',N'outside',N'SELECT secret FROM t')",
])
def test_native_literal_does_not_open_mutation_or_external_access(sql):
    assert not verify_sql(sql,SCHEMA)['ok']
