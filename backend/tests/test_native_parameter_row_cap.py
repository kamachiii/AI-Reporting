import pytest
from app.services.database_source import source_scope
from app.services.query_executor import _petakan_sql_eksekusi,ExecutorError


@pytest.mark.parametrize('engine,original,final',[
    ('sqlserver','SELECT n FROM dbo.sales WHERE d >= ?','SELECT TOP 500 n FROM dbo.sales WHERE d >= NULL'),
    ('mysql','SELECT n FROM sales WHERE d >= ?','SELECT n FROM sales WHERE d >= NULL LIMIT 500'),
    ('mariadb','SELECT n FROM sales WHERE d >= ?','SELECT n FROM sales WHERE d >= NULL LIMIT 500'),
    ('postgresql','SELECT n FROM sales WHERE d >= $1','SELECT n FROM sales WHERE d >= NULL LIMIT 500'),
])
def test_parameters_keep_only_verified_row_cap_change(engine,original,final):
    import sqlglot
    from sqlglot import exp
    with source_scope({'db_engine':engine}):
        result=_petakan_sql_eksekusi(original,final,['2024-01-01'])
        dialect={'sqlserver':'tsql','postgresql':'postgres'}.get(engine,'mysql')
        tree=sqlglot.parse_one(result,read=dialect)
        assert int(tree.args['limit'].expression.this)==500
        assert any(isinstance(n,(exp.Parameter,exp.Placeholder)) for n in tree.walk())


@pytest.mark.parametrize('final',[
    'SELECT TOP 500 n FROM dbo.sales WHERE d > NULL',
    'SELECT TOP 501 n FROM dbo.sales WHERE d >= NULL',
    'SELECT TOP 500 secret FROM dbo.sales WHERE d >= NULL',
])
def test_native_parameter_row_cap_never_accepts_other_changes(final):
    with source_scope({'db_engine':'sqlserver'}):
        with pytest.raises(ExecutorError):
            _petakan_sql_eksekusi('SELECT n FROM dbo.sales WHERE d >= ?',final,['2024-01-01'])


def test_existing_smaller_row_cap_cannot_be_expanded():
    with source_scope({'db_engine':'sqlserver'}):
        with pytest.raises(ExecutorError):
            _petakan_sql_eksekusi('SELECT TOP 10 n FROM dbo.sales WHERE d >= ?',
                'SELECT TOP 500 n FROM dbo.sales WHERE d >= NULL',['2024-01-01'])
