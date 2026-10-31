"""Connection health is separate from permissions, schema and preflight readiness."""
import json

from app.services.database_adapters import AdapterConnection, set_query_timeout
from app.services.database_source import SourceConfig, validate_snapshot
from app.services.tenant_pool import get_tenant_pool_manager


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
                if isinstance(conn,AdapterConnection):await conn.explain_checked('SELECT 1 AS source_probe')
                else:await conn.fetch('EXPLAIN (FORMAT JSON) SELECT 1 AS source_probe')
                result['preflight_ready']=True
            result['vanna_ready']=bool(schema_loaded)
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
