"""Schema snapshots preserve source identity and ordered physical relationships."""
from datetime import datetime, timezone
from collections import defaultdict
from app.services.database_source import SourceConfig, source_fingerprint
from app.services.database_adapters import set_query_timeout
from app.services.schema_introspector import _json_safe


async def introspect_source(pool,row):
    config=SourceConfig(**dict(row));engine=config.db_engine;profil=config.profil
    if profil.introspeksi_sendiri:
        from app.services.clickhouse_adapter import introspect_clickhouse
        return await introspect_clickhouse(pool, row)
    tables={};uniques=defaultdict(list)
    async with pool.acquire() as conn:
        await set_query_timeout(conn,10000,local=False)
        async with conn.transaction(readonly=True):
            version=await conn.fetchval(profil.sql_versi)
            table_case_sensitive,column_case_sensitive,collation=await profil.info_huruf(conn)
            for schema in config.db_schemas:
                async def metadata(sql,*params):
                    # MySQL 8 returns INFORMATION_SCHEMA headings in uppercase.
                    # Normalize this internal metadata only, never user results.
                    rows=await conn.fetch(sql,*params)
                    if len(rows)>=100001:raise ValueError('Metadata skema terpotong; snapshot lama dipertahankan')
                    return [{k.lower():v for k,v in dict(r).items()} for r in rows]
                sql_kolom,sql_jenis,args=profil.sql_kolom_jenis(schema,config.db_name)
                columns=await metadata(sql_kolom,*args)
                kinds=await metadata(sql_jenis,*args)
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
                constraints=await metadata(profil.sql_kunci,schema)
                for r in constraints:
                    if key(r['table_name']) not in tables:continue
                    if r['constraint_type']=='PRIMARY KEY':tables[key(r['table_name'])]['primary_key'].append(r['column_name'])
                    uniques[(key(r['table_name']),r['constraint_name'])].append(r['column_name'])
                # Standalone unique indexes need not appear as UNIQUE constraints.
                # Partial/expression/disabled indexes are not global row keys.
                indexes=defaultdict(list)
                for r in await metadata(profil.sql_indeks,schema):
                    if key(r['table_name']) in tables:
                        indexes[(key(r['table_name']),r['index_name'])].append(r['column_name'])
                for identity,index_columns in indexes.items():
                    if all(index_columns):uniques[(identity[0],'index:'+identity[1])]=index_columns
                for r in await metadata(profil.sql_fk,schema):
                    if key(r['table_name']) not in tables:continue
                    ref=r['ref_table'] if r['ref_schema']==config.db_schemas[0] else r['ref_schema']+'.'+r['ref_table']
                    tables[key(r['table_name'])]['foreign_keys'].append({'column':r['column_name'],
                        'references_table':ref,'references_column':r['ref_column'],'references_schema':r['ref_schema'],
                        'constraint':r['constraint_name'],'ordinal':r['ordinal_position']})
            for (name,_),columns in uniques.items():
                if columns not in tables[name]['unique_keys']:tables[name]['unique_keys'].append(columns)
            if len(tables)<=50:
                for info in tables.values():
                    sql=profil.contoh_baris(profil.kutip(info['schema'])+'.'+profil.kutip(info['name']),2)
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
