import asyncio
from contextlib import asynccontextmanager

import pytest

from app.services.source_timing import source_timing, source_stage, record_source_time
from app.services.source_introspection import introspect_source
from app.services.sqlserver_catalog import COLUMNS_SQL, KINDS_SQL, KEYS_SQL


def test_sqlserver_bit_does_not_gain_numeric_precision_absent_in_legacy_contract():
    import sqlglot
    from sqlglot import exp
    tree=sqlglot.parse_one(COLUMNS_SQL,read='tsql')
    for name in ('numeric_precision','numeric_scale'):
        expression=next(e for e in tree.expressions if e.alias_or_name==name)
        assert 'bit' not in {v.this for v in expression.find_all(exp.Literal)}


def test_source_timing_isolated_between_tasks_and_nested_requests():
    async def run():
        async def task(value):
            own={}
            with source_timing(own):
                record_source_time('sql_permission_ms',value)
                await asyncio.sleep(0)
                nested={}
                with source_timing(nested):record_source_time('sql_permission_ms',999)
                record_source_time('sql_permission_ms',3)
                record_source_time('secret_sql',100)
            record_source_time('sql_permission_ms',500)
            assert nested=={'sql_permission_ms':999}
            return own
        return await asyncio.gather(task(10),task(20))
    assert asyncio.run(run())==[{'sql_permission_ms':13},{'sql_permission_ms':23}]


def test_source_stage_survives_errors_and_audit_keeps_only_numeric_metrics():
    from app.services.vanna_engine import _waktu_tahap_audit_aman
    values={}
    with pytest.raises(RuntimeError),source_timing(values),source_stage('sql_data_ms'):
        raise RuntimeError('fixture')
    assert values['sql_data_ms']>=0
    output=_waktu_tahap_audit_aman({'durasi_tahap':{**values,'sql_permission_ms':25.4,'sql_worker_queue_ms':4,'secret':'no'}})
    assert output['sql_permission_ms']==25 and output['sql_worker_queue_ms']==4
    assert 'secret' not in output


def test_sqlserver_native_catalog_preserves_scope_nullability_types_and_composite_keys():
    class Connection:
        @asynccontextmanager
        async def transaction(self,readonly=True):
            assert readonly
            yield self
        async def execute(self,*args):pass
        async def fetchval(self,sql):
            return 1 if 'ComparisonStyle' in sql else 'CI_COLLATION' if 'Collation' in sql else '17.0'
        async def fetch(self,sql,*args):
            if sql==COLUMNS_SQL:
                assert args[0] in {'dbo','reporting'} and args[1]=='fixture'
                return [{'table_name':'Sales','column_name':name,'data_type':kind,'native_type':kind,
                         'is_nullable':null,'column_default':None,'ordinal_position':index,
                         'numeric_precision':38 if kind=='decimal' else None,
                         'numeric_scale':4 if kind=='decimal' else None,
                         'character_maximum_length':100 if kind=='nvarchar' else None,
                         'datetime_precision':7 if kind=='datetime2' else None}
                        for index,(name,kind,null) in enumerate([('Id','int','NO'),('Value','decimal','YES'),('Name','nvarchar','YES'),('Date','datetime2','YES')],1)]
            if sql==KINDS_SQL:return [{'table_name':'Sales','table_type':'BASE TABLE'}]
            if sql==KEYS_SQL:return [{'table_name':'Sales','constraint_name':'PK_Sales','constraint_type':'PRIMARY KEY','column_name':name,'ordinal_position':i} for i,name in enumerate(['Id','Name'],1)]
            if 'sys.indexes' in sql or 'sys.foreign_key_columns' in sql or sql.startswith('SELECT TOP 2'):return []
            raise AssertionError('Unexpected metadata query: '+sql[:100])
    class Pool:
        @asynccontextmanager
        async def acquire(self):yield Connection()
    result=asyncio.run(introspect_source(Pool(),{'db_engine':'sqlserver','db_name':'fixture','db_schemas':['dbo','reporting']}))
    assert set(result['tables'])=={'Sales','reporting.Sales'}
    for table in result['tables'].values():
        assert table['primary_key']==['Id','Name']
        assert table['unique_keys']==[['Id','Name']]
        amount=table['columns'][1]
        assert amount['name']=='Value' and amount['nullable'] and amount['precision']==38 and amount['scale']==4
        assert table['columns'][2]['max_length']==100
        assert table['columns'][3]['datetime_precision']==7
