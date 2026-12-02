"""Connection health is separate from permissions, schema and preflight readiness."""
import json

from app.services.database_adapters import AdapterConnection, set_query_timeout
from app.services.database_source import SourceConfig, validate_snapshot
from app.services.tenant_pool import get_tenant_pool_manager

# Review 1.19: verifier SQL menjaga baca-saja, tapi akun superuser atau berizin tulis tetap memperbesar dampak
# bila ada celah. Probe PostgreSQL melaporkannya seperti jalur SQL Server (akun SELECT-only disarankan).
_SQL_HAK_AKUN_PG = """
SELECT r.rolsuper, r.rolcreaterole, r.rolcreatedb, r.rolbypassrls,
       EXISTS (
         SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE c.relkind IN ('r', 'p') AND n.nspname = ANY($1::text[])
           AND (has_table_privilege(c.oid, 'INSERT') OR has_table_privilege(c.oid, 'UPDATE')
                OR has_table_privilege(c.oid, 'DELETE') OR has_table_privilege(c.oid, 'TRUNCATE'))
       ) AS bisa_tulis
FROM pg_roles r WHERE r.rolname = current_user
"""


def alasan_hak_berlebih(baris) -> list[str]:
    if not baris:
        return []
    alasan = [nama for kolom, nama in (('rolsuper', 'superuser'), ('rolcreaterole', 'createrole'),
                                       ('rolcreatedb', 'createdb'), ('rolbypassrls', 'bypassrls'))
              if baris[kolom]]
    if baris['bisa_tulis']:
        alasan.append('izin tulis tabel')
    return alasan


async def probe_source(row,*,schema_loaded=False):
    result={'status':'disconnected','message':'Koneksi belum berhasil','engine':row.get('db_engine','postgresql'),
        'schema_loaded':bool(schema_loaded),'permissions_ready':False,'preflight_ready':False,'vanna_ready':False}
    try:
        config=SourceConfig(**dict(row))
        pool=await get_tenant_pool_manager().get_pool(row)
        async with pool.acquire() as conn:
            result.update(status='connected',message='Koneksi berhasil')
            await set_query_timeout(conn,5000,local=False)
            async with conn.transaction(readonly=True):
                result['permissions_ready']=True
                version=await conn.fetchval("SELECT CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(128))" if config.db_engine=='sqlserver' else 'SELECT version()')
                result['server_version']=str(version)
                if config.db_engine=='postgresql' and not isinstance(conn,AdapterConnection):
                    alasan=alasan_hak_berlebih(await conn.fetchrow(_SQL_HAK_AKUN_PG,config.db_schemas or ['public']))
                    if alasan:
                        result.update(permissions_ready=False,account_requirement='select_only',permission_reason=alasan)
                if isinstance(conn,AdapterConnection):await conn.explain_checked('SELECT 1 AS source_probe')
                else:await conn.fetch('EXPLAIN (FORMAT JSON) SELECT 1 AS source_probe')
                result['preflight_ready']=True
            result['vanna_ready']=bool(schema_loaded) and result['permissions_ready']
            if result.get('account_requirement')=='select_only':
                result['message']=('Koneksi berhasil; akun PostgreSQL memiliki hak berlebih ('+', '.join(result['permission_reason'])
                                   +'). Gunakan akun SELECT-only untuk Vanna.')
    except Exception as error:
        # Driver bodies can contain connection strings. Return identity only.
        result['message']='Koneksi gagal' if result['status']=='disconnected' else 'Koneksi berhasil; persyaratan baca-saja/preflight belum terpenuhi'
        result['error_type']=type(error).__name__
        readiness_issues=getattr(error,'readiness_issues',None)
        if isinstance(readiness_issues,(list,tuple)) and readiness_issues:
            result['readiness_issues']=list(readiness_issues)
            result['message']='Koneksi berhasil; '+ ' '.join(readiness_issues)
        if getattr(error,'failure_info',None):result['failure_code']=error.failure_info['code']
        else:
            from app.services.database_adapters import is_tls_failure
            if is_tls_failure(error):result['failure_code']='database_tls_failed'
        if result.get('failure_code')=='database_tls_failed':
            result['message']='Koneksi gagal memenuhi TLS/verifikasi sertifikat yang dikonfigurasi'
        required=(getattr(error,'failure_info',{}).get('admin_detail') or {}).get('required_permission')
        if required=='SHOWPLAN':
            result.update(message='Koneksi berhasil; akun SQL Server belum memiliki izin SHOWPLAN untuk pemeriksaan query',required_permission='SHOWPLAN')
        account=(getattr(error,'failure_info',{}).get('admin_detail') or {}).get('account_requirement')
        if account=='select_only':
            result.update(message='Koneksi berhasil; akun SQL Server memiliki hak administrator atau izin tulis. Vanna memerlukan akun SELECT-only dengan SHOWPLAN.',
                account_requirement=account,
                permission_reason=error.failure_info['admin_detail']['permission_reason'])
    return result


def current_schema_loaded(row,snapshots):
    if isinstance(snapshots,str):
        try:snapshots=json.loads(snapshots)
        except ValueError:return False
    for schema in snapshots or []:
        if isinstance(schema,str):
            try:schema=json.loads(schema)
            except ValueError:continue
        if not isinstance(schema,dict) or not schema.get('tables'):continue
        try:validate_snapshot(row,schema)
        except ValueError:continue
        return True
    return False
