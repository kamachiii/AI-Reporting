import pytest
from app.services.vanna_request_state import RequestInterpretation,interpretation_source_error


@pytest.mark.parametrize('engine,schema_name,table_ref,column_ref',[
    ('postgresql','public','public."Sales"','public."Sales"."Value"'),
    ('mysql','fixture','fixture.`Sales`','fixture.`Sales`.`Value`'),
    ('mariadb','fixture','fixture.`Sales`','fixture.`Sales`.`Value`'),
    ('sqlserver','dbo','[fixture].[dbo].[Sales]','[fixture].[dbo].[Sales].[Value]'),
])
def test_qualified_physical_metadata_uses_same_scope_as_sql(engine,schema_name,table_ref,column_ref):
    schema={'source':{'db_engine':engine,'database':'fixture','schemas':[schema_name]},
        'tables':{'Sales':{'columns':[{'name':'Value'}]}}}
    def interpretation(table,col):return RequestInterpretation(domain_updates={'penjualan':{'fact_source':table,
        'metric_sources':{'amount':{'source':col,'aggregation':'sum'}}}})
    assert interpretation_source_error(interpretation(table_ref,column_ref),schema) is None
    assert interpretation_source_error(interpretation(table_ref,column_ref),schema,['Sales'])
    assert interpretation_source_error(interpretation(table_ref,column_ref.replace('Value','Hidden')),schema)
    assert interpretation_source_error(interpretation('outside.Sales','outside.Sales.Value'),schema)
    assert interpretation_source_error(interpretation('Sales; DELETE FROM Sales',column_ref),schema)
    assert interpretation_source_error(interpretation('"unterminated',column_ref),schema)


def test_sqlserver_qualified_columns_cannot_change_catalog_or_schema():
    from app.services.sql_guard import verify_sql
    schema={'source':{'db_engine':'sqlserver','database':'fixture','schemas':['dbo','reporting']},
        'tables':{'Sales':{'columns':[{'name':'Value'}]},'reporting.Sales':{'columns':[{'name':'Other'}]}}}
    assert verify_sql('SELECT [fixture].[dbo].[Sales].[Value] FROM [fixture].[dbo].[Sales]',schema)['ok']
    assert not verify_sql('SELECT [other].[dbo].[Sales].[Value] FROM dbo.Sales',schema)['ok']
    assert not verify_sql('SELECT reporting.Sales.Other FROM dbo.Sales',schema)['ok']
    assert not verify_sql('SELECT outside.Sales.* FROM dbo.Sales',schema)['ok']
    assert verify_sql('SELECT [Sales].[Value] FROM dbo.Sales',schema)['ok']


def test_postgres_quoted_alias_is_case_sensitive():
    from app.services.sql_guard import verify_sql
    schema={'tables':{'sales':{'columns':[{'name':'value'}]}}}
    assert verify_sql('SELECT "S".value FROM sales AS "S"',schema)['ok']
    assert not verify_sql('SELECT s.value FROM sales AS "S"',schema)['ok']
