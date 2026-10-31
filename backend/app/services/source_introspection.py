"""Schema snapshots preserve source identity and ordered physical relationships."""
from datetime import datetime, timezone
from collections import defaultdict
from app.services.database_source import SourceConfig, source_fingerprint
from app.services.database_adapters import quote_identifier, set_query_timeout
from app.services.schema_introspector import _json_safe


async def introspect_source(pool,row):
    config=SourceConfig(**dict(row));engine=config.db_engine
    if engine == 'clickhouse':
        from app.services.clickhouse_adapter import introspect_clickhouse
        return await introspect_clickhouse(pool, row)
    tables={};uniques=defaultdict(list)
    async with pool.acquire() as conn:
        await set_query_timeout(conn,10000,local=False)
        async with conn.transaction(readonly=True):
            version=await conn.fetchval('SELECT version()' if engine!='sqlserver' else "SELECT CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(128))")
            table_case_sensitive=engine=='postgresql'
            column_case_sensitive=engine=='postgresql'
            collation=None
            if engine in {'mysql','mariadb'}:
                table_case_sensitive=int(await conn.fetchval('SELECT @@lower_case_table_names'))==0
            elif engine=='sqlserver':
                collation=await conn.fetchval("SELECT CAST(DATABASEPROPERTYEX(DB_NAME(),'Collation') AS nvarchar(128))")
                # SQL Server's comparison-style bit 1 denotes IgnoreCase.
                style=await conn.fetchval("SELECT CAST(COLLATIONPROPERTY(CAST(DATABASEPROPERTYEX(DB_NAME(),'Collation') AS nvarchar(128)),'ComparisonStyle') AS int)")
                table_case_sensitive=column_case_sensitive=not bool(int(style or 0)&1)
            for schema in config.db_schemas:
                bind=lambda n:('$'+str(n)) if engine=='postgresql' else '?' if engine=='sqlserver' else '%s'
                suffix=' WHERE table_schema = '+bind(1)+' AND table_catalog = '+bind(2)
                if engine in {'mysql','mariadb'}:
                    suffix=' WHERE table_schema = '+bind(1)
                    args=(schema,)
                else:args=(schema,config.db_name)
                async def metadata(sql,*params):
                    # MySQL 8 returns INFORMATION_SCHEMA headings in uppercase.
                    # Normalize this internal metadata only, never user results.
                    rows=await conn.fetch(sql,*params)
                    if len(rows)>=100001:raise ValueError('Metadata skema terpotong; snapshot lama dipertahankan')
                    return [{k.lower():v for k,v in dict(r).items()} for r in rows]
                extra=',column_type AS native_type' if engine in {'mysql','mariadb'} else ''
                if engine=='sqlserver':
                    from app.services.sqlserver_catalog import COLUMNS_SQL,KINDS_SQL
                    columns=await metadata(COLUMNS_SQL,*args)
                    kinds=await metadata(KINDS_SQL,*args)
                else:
                    columns=await metadata('SELECT table_name,column_name,data_type,is_nullable,column_default,ordinal_position,numeric_precision,numeric_scale,character_maximum_length,datetime_precision'+extra+' FROM information_schema.columns'+suffix+' ORDER BY table_name,ordinal_position',*args)
                    kinds=await metadata('SELECT table_name,table_type FROM information_schema.tables'+suffix,*args)
                kind_map={r['table_name']:r['table_type'] for r in kinds}
                key=lambda name:name if schema==config.db_schemas[0] else schema+'.'+name
                for r in columns:
                    item=tables.setdefault(key(r['table_name']),{'name':r['table_name'],'schema':schema,'catalog':config.db_name,
                        'object_type':kind_map.get(r['table_name'],'TABLE'),'columns':[],
                        'primary_key':[],'unique_keys':[],'foreign_keys':[],'sample_rows':[]})
                    item['columns'].append({'name':r['column_name'],'type':r['data_type'],
                        'native_type':r.get('native_type',r['data_type']),
                        'nullable':r['is_nullable']=='YES','default':r['column_default'],
                        'precision':r['numeric_precision'],'scale':r['numeric_scale'],
                        'max_length':r['character_maximum_length'],'datetime_precision':r['datetime_precision']})
                constraints_sql='''SELECT tc.table_name,tc.constraint_name,tc.constraint_type,kcu.column_name,kcu.ordinal_position
                    FROM information_schema.table_constraints tc JOIN information_schema.key_column_usage kcu
                    ON tc.constraint_catalog=kcu.constraint_catalog AND tc.constraint_schema=kcu.constraint_schema
                    AND tc.constraint_name=kcu.constraint_name AND tc.table_name=kcu.table_name
                    WHERE tc.table_schema='''+bind(1)+''' AND tc.constraint_type IN ('PRIMARY KEY','UNIQUE')
                    ORDER BY tc.table_name,tc.constraint_name,kcu.ordinal_position'''
                if engine=='postgresql':
                    constraints_sql='''SELECT t.relname AS table_name,c.conname AS constraint_name,
                        CASE c.contype WHEN 'p' THEN 'PRIMARY KEY' ELSE 'UNIQUE' END AS constraint_type,
                        a.attname AS column_name,k.ordinality AS ordinal_position
                        FROM pg_catalog.pg_constraint c JOIN pg_catalog.pg_class t ON t.oid=c.conrelid
                        JOIN pg_catalog.pg_namespace s ON s.oid=t.relnamespace
                        CROSS JOIN LATERAL unnest(c.conkey) WITH ORDINALITY k(attnum,ordinality)
                        JOIN pg_catalog.pg_attribute a ON a.attrelid=t.oid AND a.attnum=k.attnum
                        WHERE s.nspname=$1 AND c.contype IN ('p','u') AND has_table_privilege(t.oid,'SELECT')
                        ORDER BY t.relname,c.conname,k.ordinality'''
                if engine=='sqlserver':
                    from app.services.sqlserver_catalog import KEYS_SQL
                    constraints_sql=KEYS_SQL
                constraints=await metadata(constraints_sql,schema)
                for r in constraints:
                    if key(r['table_name']) not in tables:continue
                    if r['constraint_type']=='PRIMARY KEY':tables[key(r['table_name'])]['primary_key'].append(r['column_name'])
                    uniques[(key(r['table_name']),r['constraint_name'])].append(r['column_name'])
                # Standalone unique indexes need not appear as UNIQUE constraints.
                # Partial/expression/disabled indexes are not global row keys.
                if engine=='postgresql':
                    index_sql='''SELECT t.relname AS table_name,i.relname AS index_name,a.attname AS column_name,k.ordinality AS ordinal_position
                        FROM pg_catalog.pg_index x JOIN pg_catalog.pg_class t ON t.oid=x.indrelid
                        JOIN pg_catalog.pg_class i ON i.oid=x.indexrelid JOIN pg_catalog.pg_namespace s ON s.oid=t.relnamespace
                        CROSS JOIN LATERAL unnest(x.indkey) WITH ORDINALITY k(attnum,ordinality)
                        JOIN pg_catalog.pg_attribute a ON a.attrelid=t.oid AND a.attnum=k.attnum
                        WHERE s.nspname=$1 AND x.indisunique AND x.indisvalid AND x.indisready
                        AND x.indpred IS NULL AND x.indexprs IS NULL AND k.ordinality<=x.indnkeyatts
                        AND has_table_privilege(t.oid,'SELECT') ORDER BY t.relname,i.relname,k.ordinality'''
                elif engine=='sqlserver':
                    index_sql='''SELECT t.name AS table_name,i.name AS index_name,c.name AS column_name,ic.key_ordinal AS ordinal_position
                        FROM sys.indexes i JOIN sys.tables t ON t.object_id=i.object_id
                        JOIN sys.schemas s ON s.schema_id=t.schema_id
                        JOIN sys.index_columns ic ON ic.object_id=i.object_id AND ic.index_id=i.index_id
                        JOIN sys.columns c ON c.object_id=ic.object_id AND c.column_id=ic.column_id
                        WHERE s.name=? AND i.is_unique=1 AND i.is_disabled=0 AND i.is_hypothetical=0
                        AND i.has_filter=0 AND ic.key_ordinal>0 ORDER BY t.name,i.name,ic.key_ordinal'''
                else:
                    index_sql='''SELECT table_name,index_name,column_name,seq_in_index AS ordinal_position
                        FROM information_schema.statistics WHERE table_schema=%s AND non_unique=0
                        ORDER BY table_name,index_name,seq_in_index'''
                indexes=defaultdict(list)
                for r in await metadata(index_sql,schema):
                    if key(r['table_name']) in tables:
                        indexes[(key(r['table_name']),r['index_name'])].append(r['column_name'])
                for identity,index_columns in indexes.items():
                    if all(index_columns):uniques[(identity[0],'index:'+identity[1])]=index_columns
                if engine in {'mysql','mariadb'}:
                    fk_sql='''SELECT table_name,column_name,referenced_table_schema AS ref_schema,referenced_table_name AS ref_table,
                        referenced_column_name AS ref_column,constraint_name,ordinal_position FROM information_schema.key_column_usage
                        WHERE table_schema=%s AND referenced_table_name IS NOT NULL ORDER BY constraint_name,ordinal_position'''
                elif engine=='sqlserver':
                    fk_sql='''SELECT pt.name AS table_name,pc.name AS column_name,rs.name AS ref_schema,rt.name AS ref_table,
                        rc.name AS ref_column,fk.name AS constraint_name,fkc.constraint_column_id AS ordinal_position
                        FROM sys.foreign_key_columns fkc JOIN sys.foreign_keys fk ON fk.object_id=fkc.constraint_object_id
                        JOIN sys.tables pt ON pt.object_id=fkc.parent_object_id JOIN sys.schemas ps ON ps.schema_id=pt.schema_id
                        JOIN sys.columns pc ON pc.object_id=pt.object_id AND pc.column_id=fkc.parent_column_id
                        JOIN sys.tables rt ON rt.object_id=fkc.referenced_object_id JOIN sys.schemas rs ON rs.schema_id=rt.schema_id
                        JOIN sys.columns rc ON rc.object_id=rt.object_id AND rc.column_id=fkc.referenced_column_id
                        WHERE ps.name=? ORDER BY fk.name,fkc.constraint_column_id'''
                else:
                    # information_schema.referential_constraints hides FKs from
                    # SELECT-only roles. pg_catalog exposes the same physical
                    # pairs without granting write/REFERENCES privileges.
                    fk_sql='''SELECT t.relname AS table_name,a.attname AS column_name,rs.nspname AS ref_schema,
                        rt.relname AS ref_table,ra.attname AS ref_column,c.conname AS constraint_name,
                        pair.ordinality AS ordinal_position FROM pg_catalog.pg_constraint c
                        JOIN pg_catalog.pg_class t ON t.oid=c.conrelid
                        JOIN pg_catalog.pg_namespace s ON s.oid=t.relnamespace
                        JOIN pg_catalog.pg_class rt ON rt.oid=c.confrelid
                        JOIN pg_catalog.pg_namespace rs ON rs.oid=rt.relnamespace
                        CROSS JOIN LATERAL unnest(c.conkey,c.confkey) WITH ORDINALITY pair(attnum,refattnum,ordinality)
                        JOIN pg_catalog.pg_attribute a ON a.attrelid=t.oid AND a.attnum=pair.attnum
                        JOIN pg_catalog.pg_attribute ra ON ra.attrelid=rt.oid AND ra.attnum=pair.refattnum
                        WHERE c.contype='f' AND s.nspname=$1 AND has_table_privilege(t.oid,'SELECT')
                        ORDER BY c.conname,pair.ordinality'''
                for r in await metadata(fk_sql,schema):
                    if key(r['table_name']) not in tables:continue
                    ref=r['ref_table'] if r['ref_schema']==config.db_schemas[0] else r['ref_schema']+'.'+r['ref_table']
                    tables[key(r['table_name'])]['foreign_keys'].append({'column':r['column_name'],
                        'references_table':ref,'references_column':r['ref_column'],'references_schema':r['ref_schema'],
                        'constraint':r['constraint_name'],'ordinal':r['ordinal_position']})
            for (name,_),columns in uniques.items():
                if columns not in tables[name]['unique_keys']:tables[name]['unique_keys'].append(columns)
            if len(tables)<=50:
                for info in tables.values():
                    name=quote_identifier(info['schema'],engine)+'.'+quote_identifier(info['name'],engine)
                    sql='SELECT TOP 2 * FROM '+name if engine=='sqlserver' else 'SELECT * FROM '+name+' LIMIT 2'
                    # A failed sample must not abort a PostgreSQL read transaction.
                    # Sampling is optional and deferred when its source is a view.
                    if info['object_type']=='VIEW':continue
                    rows=await conn.fetch(sql)
                    info['sample_rows']=[{k:_json_safe(v) for k,v in dict(r).items()} for r in rows]
    if not tables:raise ValueError('Tidak ada objek yang terlihat dalam cakupan skema; snapshot lama dipertahankan')
    return {'version':2,'introspected_at':datetime.now(timezone.utc).isoformat(),
        'source':{'db_engine':engine,'database':config.db_name,'schemas':config.db_schemas,
            'server_version':str(version),'fingerprint':source_fingerprint(row),'revision':config.source_revision,
            'table_case_sensitive':table_case_sensitive,'column_case_sensitive':column_case_sensitive,'collation':collation},
        'tables':tables}
