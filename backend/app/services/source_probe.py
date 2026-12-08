"""Connection health is separate from permissions, schema and preflight readiness."""
import json

from app.services.database_adapters import AdapterConnection, set_query_timeout
from app.services.database_source import SourceConfig, validate_snapshot
# Cek akun baca-saja per engine ada di paket dialek (K3); nama lama diekspor ulang untuk pemanggil dan tes.
from app.services.dialek.mysql import alasan_hak_mysql  # noqa: F401
from app.services.dialek.postgres import SQL_HAK_AKUN as _SQL_HAK_AKUN_PG, alasan_hak_berlebih  # noqa: F401
from app.services.tenant_pool import get_tenant_pool_manager


async def probe_source(row,*,schema_loaded=False,manager=None):
    result={'status':'disconnected','message':'Koneksi belum berhasil','engine':row.get('db_engine','postgresql'),
        'schema_loaded':bool(schema_loaded),'permissions_ready':False,'preflight_ready':False,'vanna_ready':False}
    try:
        config=SourceConfig(**dict(row))
        pool=await (manager or get_tenant_pool_manager()).get_pool(row)
        async with pool.acquire() as conn:
            result.update(status='connected',message='Koneksi berhasil')
            await set_query_timeout(conn,5000,local=False)
            async with conn.transaction(readonly=True):
                result['permissions_ready']=True
                version=await conn.fetchval(config.profil.sql_versi)
                result['server_version']=str(version)
                alasan=await config.profil.alasan_akun(conn,config)
                if alasan:
                    result.update(permissions_ready=False,account_requirement='select_only',permission_reason=alasan)
                if isinstance(conn,AdapterConnection):await conn.explain_checked('SELECT 1 AS source_probe')
                else:await conn.fetch('EXPLAIN (FORMAT JSON) SELECT 1 AS source_probe')
                result['preflight_ready']=True
            result['vanna_ready']=bool(schema_loaded) and result['permissions_ready']
            if result.get('account_requirement')=='select_only':
                result['message']=(f'Koneksi berhasil; akun {config.profil.nama} memiliki hak berlebih ('+', '.join(result['permission_reason'])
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


# Kode alasan adapter SQL Server -> teks admin.
_ALASAN_SQLSERVER = {'elevated_role': 'peran administrator (sysadmin/db_owner/db_securityadmin)',
                     'database_write_permission': 'izin tulis database', 'schema_write_permission': 'izin tulis skema',
                     'object_write_permission': 'izin tulis objek'}


def daftar_alasan(alasan) -> list[str]:
    """permission_reason berupa daftar (PostgreSQL/MySQL) atau satu kode (SQL Server)."""
    if not alasan:
        return ['hak berlebih']
    butir = [alasan] if isinstance(alasan, str) else list(alasan)
    return [_ALASAN_SQLSERVER.get(a, a) for a in butir]


def alasan_tolak_akun(hasil: dict) -> list[str]:
    """Alasan konfigurasi baru/ubahan ditolak (Fase 2.7): akun berhak lebih, atau akun ClickHouse belum memenuhi
    kontrak baca-saja. Koneksi yang tidak tersambung tidak ditolak di sini; uji koneksi tetap melaporkannya."""
    if hasil.get('status')!='connected':
        return []
    if hasil.get('account_requirement')=='select_only':
        return daftar_alasan(hasil.get('permission_reason'))
    if hasil.get('readiness_issues'):  # hanya diisi adapter ClickHouse
        return list(hasil['readiness_issues'])
    return []


async def periksa_akun_calon(row) -> dict:
    """Probe konfigurasi yang belum disimpan dengan pool sekali pakai (tidak masuk cache pool tenant)."""
    from app.services.tenant_pool import TenantPoolManager
    manager=TenantPoolManager(max_pools=1)
    try:
        return await probe_source({**dict(row),'id':dict(row).get('id') or 'calon','is_active':True},manager=manager)
    finally:
        await manager.close_all()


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
