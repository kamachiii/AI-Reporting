import pytest
from app.services.sql_guard import verify_sql


@pytest.mark.parametrize('engine',['mysql','mariadb'])
def test_native_having_select_alias_does_not_open_where_or_unknown_columns(engine):
    schema={'source':{'db_engine':engine,'database':'fixture','schemas':['fixture']},
        'tables':{'sales':{'columns':[{'name':'model'}]}}}
    assert verify_sql('SELECT model,COUNT(*) AS n FROM sales GROUP BY model HAVING n>0',schema)['ok']
    assert not verify_sql('SELECT model,COUNT(*) AS n FROM sales WHERE n>0 GROUP BY model',schema)['ok']
    assert not verify_sql('SELECT model,COUNT(*) AS n FROM sales GROUP BY model HAVING hidden>0',schema)['ok']
    assert not verify_sql('SELECT model,SUM(hidden) AS n FROM sales GROUP BY model HAVING n>0',schema)['ok']


@pytest.mark.parametrize('engine,schema_name',[('postgresql','public'),('sqlserver','dbo')])
def test_having_alias_is_not_enabled_for_dialects_that_do_not_support_it(engine,schema_name):
    schema={'source':{'db_engine':engine,'database':'fixture','schemas':[schema_name]},
        'tables':{'sales':{'columns':[{'name':'model'}]}}}
    assert not verify_sql('SELECT model,COUNT(*) AS n FROM sales GROUP BY model HAVING n>0',schema)['ok']
