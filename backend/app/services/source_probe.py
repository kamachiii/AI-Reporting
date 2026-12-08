"""Connection health is separate from permissions, schema and preflight readiness."""
import json
import re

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
                OR has_table_privilege(c.oid, 'DELETE') OR has_table_privilege(c.oid, 'TRUNCATE')
                OR has_table_privilege(c.oid, 'TRIGGER'))
       ) AS bisa_tulis,
       EXISTS (
         SELECT 1 FROM pg_namespace n WHERE n.nspname = ANY($1::text[]) AND has_schema_privilege(n.oid, 'CREATE')
       ) AS bisa_buat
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
    if baris.get('bisa_buat'):
        alasan.append('izin CREATE skema')
    return alasan


# Fase 2.7: MySQL/MariaDB. Hak dibaca dari SHOW GRANTS akun saat ini; hanya hak baca yang diterima.
_HAK_BACA_MYSQL = frozenset({'SELECT', 'SHOW VIEW', 'USAGE', 'SHOW DATABASES'})
_HAK_TULIS_MYSQL = frozenset({
    'INSERT', 'UPDATE', 'DELETE', 'CREATE', 'DROP', 'ALTER', 'INDEX', 'CREATE VIEW', 'CREATE TEMPORARY TABLES',
    'TRIGGER', 'EVENT', 'CREATE ROUTINE', 'ALTER ROUTINE', 'EXECUTE', 'REFERENCES', 'LOCK TABLES',
    'DELETE HISTORY', 'FILE'})
_POLA_GRANT_MYSQL = re.compile(r'^GRANT\s+(?P<hak>.+?)\s+ON\s+(?P<objek>.+?)\s+TO\s+', re.I | re.S)


def alasan_hak_mysql(grants, peran_aktif=None) -> list[str]:
    """Alasan akun MySQL/MariaDB bukan SELECT-only, dari baris SHOW GRANTS dan CURRENT_ROLE()."""
    alasan = []

    def tambah(nama):
        if nama not in alasan:
            alasan.append(nama)

    for baris in grants:
        teks = ' '.join(str(baris).split())
        if re.search(r'\bWITH\s+GRANT\s+OPTION\b', teks, re.I):
            tambah('grant option')
        cocok = _POLA_GRANT_MYSQL.match(teks)
        if not cocok:
            continue  # GRANT `peran` TO akun: hak peran hanya berlaku bila aktif (diperiksa lewat CURRENT_ROLE).
        hak = re.sub(r'\([^)]*\)', '', cocok['hak'])
        global_ = cocok['objek'].replace('`', '').strip() == '*.*'
        for h in (x.strip().upper() for x in hak.split(',') if x.strip()):
            if h in _HAK_BACA_MYSQL:
                continue
            if h in {'ALL', 'ALL PRIVILEGES', 'SUPER'}:
                tambah('superuser' if global_ or h == 'SUPER' else 'izin tulis')
            elif h in _HAK_TULIS_MYSQL:
                tambah('izin tulis')
            else:
                tambah('hak administrasi')
    if peran_aktif and str(peran_aktif).strip().upper() not in {'NONE', ''}:
        tambah('peran aktif')
    return alasan


async def _alasan_akun_pg(conn, config) -> list[str]:
    if isinstance(conn, AdapterConnection):
        return []
    return alasan_hak_berlebih(await conn.fetchrow(_SQL_HAK_AKUN_PG, config.db_schemas or ['public']))


async def _alasan_akun_mysql(conn, config) -> list[str]:
    grants = [next(iter(r.values())) for r in await conn.fetch('SHOW GRANTS') if r]
    peran = await conn.fetchval('SELECT CURRENT_ROLE()')
    return alasan_hak_mysql(grants, peran)


# SQL Server dan ClickHouse memeriksa akunnya sendiri di adapter (setiap transaksi baca).
_PEMERIKSA_AKUN = {'postgresql': _alasan_akun_pg, 'mysql': _alasan_akun_mysql, 'mariadb': _alasan_akun_mysql}
_NAMA_ENGINE = {'postgresql': 'PostgreSQL', 'mysql': 'MySQL', 'mariadb': 'MariaDB'}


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
                version=await conn.fetchval("SELECT CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(128))" if config.db_engine=='sqlserver' else 'SELECT version()')
                result['server_version']=str(version)
                pemeriksa=_PEMERIKSA_AKUN.get(config.db_engine)
                alasan=await pemeriksa(conn,config) if pemeriksa else []
                if alasan:
                    result.update(permissions_ready=False,account_requirement='select_only',permission_reason=alasan)
                if isinstance(conn,AdapterConnection):await conn.explain_checked('SELECT 1 AS source_probe')
                else:await conn.fetch('EXPLAIN (FORMAT JSON) SELECT 1 AS source_probe')
                result['preflight_ready']=True
            result['vanna_ready']=bool(schema_loaded) and result['permissions_ready']
            if result.get('account_requirement')=='select_only':
                nama=_NAMA_ENGINE.get(config.db_engine,config.db_engine)
                result['message']=(f'Koneksi berhasil; akun {nama} memiliki hak berlebih ('+', '.join(result['permission_reason'])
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
