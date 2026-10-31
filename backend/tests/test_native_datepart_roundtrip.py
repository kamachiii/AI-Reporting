from app.services.database_source import source_scope, SourceConfig
from app.services.internal_sql import compile_internal_sql
from app.services.sql_guard import verify_sql


def test_tsql_datepart_remains_integer_datepart_after_cap():
    schema={'source':{'db_engine':'sqlserver','database':'fixture','schemas':['dbo']},
            'tables':{'sales':{'columns':[{'name':'tanggal','type':'datetime'}]}}}
    verdict=verify_sql('SELECT DATEPART(YEAR,tanggal) AS tahun,COUNT(*) AS n FROM sales GROUP BY DATEPART(YEAR,tanggal) ORDER BY tahun',schema)
    assert verdict['ok']
    assert 'DATEPART' in verdict['detail']['final_sql']
    assert 'FORMAT(' not in verdict['detail']['final_sql']


def test_trusted_null_sort_does_not_embed_aggregate_alias_in_case():
    for engine in ['sqlserver','mariadb']:
        source=SourceConfig(db_engine=engine,db_name='fixture')
        sql,_=compile_internal_sql('SELECT model,COUNT(*) AS n FROM sales GROUP BY model ORDER BY n DESC',[],source)
        assert 'WHEN n IS NULL' not in sql
        assert 'COUNT' in sql.split('ORDER BY')[1]
