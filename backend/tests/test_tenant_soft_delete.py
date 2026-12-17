"""Review 1.5: memutus cabang tidak lagi menghapus baris tenants (KB, kuota, langganan).

Dulu DELETE FROM tenants membuang knowledge_base cabang tanpa jalan kembali. Kini putus = tandai
diputus_pada, sambung ulang memulihkan baris lama, dan hapus permanen khusus admin root setelah putus.
"""
import inspect
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.galat_domain import GalatDomain
from fastapi import HTTPException

from app.routers.admin import db_connections, tenants
from app.services import chat_pipeline


def _pool(**kw):
    pool = MagicMock()
    pool.execute = AsyncMock(return_value=kw.get('execute', 'UPDATE 1'))
    pool.fetchrow = AsyncMock(side_effect=kw.get('fetchrow'))
    pool.fetchval = AsyncMock(return_value=kw.get('fetchval'))
    return pool


async def _panggil(fungsi, *args, **kwargs):
    return await inspect.unwrap(fungsi)(*args, **kwargs)


@pytest.mark.anyio
async def test_putus_menandai_bukan_menghapus():
    pool = _pool()
    with patch.object(tenants, 'get_core_pool', AsyncMock(return_value=pool)):
        hasil = await _panggil(tenants.delete_tenant, 'TST_01', user={'user_id': 9})
    sql, *args = pool.execute.await_args.args
    assert sql.startswith('UPDATE tenants') and 'DELETE' not in sql
    assert 'diputus_pada = CURRENT_TIMESTAMP' in sql and 'is_active = FALSE' in sql
    assert args == ['TST_01', 9]
    assert 'KB dan kuota' in hasil['message']


@pytest.mark.anyio
async def test_putus_dua_kali_404():
    pool = _pool(execute='UPDATE 0')
    with patch.object(tenants, 'get_core_pool', AsyncMock(return_value=pool)), \
            pytest.raises(HTTPException) as e:
        await _panggil(tenants.delete_tenant, 'TST_01', user={'user_id': 9})
    assert e.value.status_code == 404


@pytest.mark.anyio
async def test_sambung_ulang_memulihkan_baris_lama():
    pool = _pool()
    pool.fetchrow = AsyncMock(side_effect=[{'id': 2, 'is_active': True}, {'diputus_pada': '2026-12-01'}])
    with patch.object(tenants, 'get_core_pool', AsyncMock(return_value=pool)), \
            patch.object(tenants, '_validate_active_branch', AsyncMock()), \
            patch.object(tenants, '_introspect_dan_simpan', AsyncMock(return_value=3)):
        await _panggil(tenants.create_tenant, tenants.TenantCreate(branch_code='TST_01', db_connection_id=2),
                       user={'user_id': 1})
    sqls = [c.args[0] for c in pool.execute.await_args_list]
    assert tenants._SQL_SAMBUNG_ULANG in sqls
    assert not any(s.strip().startswith('INSERT') for s in sqls)
    assert 'knowledge_base' not in tenants._SQL_SAMBUNG_ULANG  # KB tidak disentuh
    assert 'diputus_pada = NULL' in tenants._SQL_SAMBUNG_ULANG


@pytest.mark.anyio
async def test_cabang_aktif_tetap_ditolak_disambung_dua_kali():
    pool = _pool()
    pool.fetchrow = AsyncMock(side_effect=[{'id': 2, 'is_active': True}, {'diputus_pada': None}])
    with patch.object(tenants, 'get_core_pool', AsyncMock(return_value=pool)), \
            patch.object(tenants, '_validate_active_branch', AsyncMock()), \
            pytest.raises(HTTPException) as e:
        await _panggil(tenants.create_tenant, tenants.TenantCreate(branch_code='TST_01', db_connection_id=2),
                       user={'user_id': 1})
    assert e.value.status_code == 400


@pytest.mark.anyio
async def test_hapus_permanen_khusus_admin_root():
    with pytest.raises(HTTPException) as e:
        await _panggil(tenants.delete_tenant_permanen, 'TST_01', user={'is_root_admin': False})
    assert e.value.status_code == 403


class _Conn:
    def __init__(self, row, audit_gagal=False):
        self.row, self.dieksekusi, self.audit, self.audit_gagal = row, [], [], audit_gagal

    async def fetchrow(self, *a):
        return self.row

    async def fetchval(self, sql, *a):
        # Audit wajib (review 2.5) menulis lewat koneksi yang sama dengan penghapusan.
        if 'INSERT INTO audit_logs' in sql:
            if self.audit_gagal:
                raise RuntimeError('audit_logs tidak bisa ditulis')
            self.audit.append(a)
            return 1
        return None

    async def execute(self, sql, *a):
        self.dieksekusi.append(sql)

    def transaction(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def _pool_conn(conn):
    pool = MagicMock()
    pool.acquire = MagicMock(return_value=conn)
    return pool


@pytest.mark.anyio
async def test_hapus_permanen_menolak_tenant_yang_belum_diputus():
    conn = _Conn({'branch_code': 'TST_01', 'diputus_pada': None})
    with patch.object(tenants, 'get_core_pool', AsyncMock(return_value=_pool_conn(conn))), \
            pytest.raises(GalatDomain) as e:
        await _panggil(tenants.delete_tenant_permanen, 'TST_01', user={'is_root_admin': True})
    assert e.value.status_code == 400 and conn.dieksekusi == []


@pytest.mark.anyio
async def test_hapus_permanen_mengembalikan_ekspor():
    conn = _Conn({'branch_code': 'TST_01', 'diputus_pada': '2026-12-01', 'knowledge_base': {'glosarium': []},
                  'schema_config_json': {'tables': {}}})
    with patch.object(tenants, 'get_core_pool', AsyncMock(return_value=_pool_conn(conn))):
        hasil = await _panggil(tenants.delete_tenant_permanen, 'TST_01', user={'is_root_admin': True})
    # Log admin ditulis dalam transaksi yang sama; detail tindakannya ikut (savepoint di koneksi ini).
    assert conn.dieksekusi[0] == 'DELETE FROM tenants WHERE branch_code = $1'
    assert len(conn.dieksekusi) == 2 and conn.dieksekusi[1].startswith('INSERT INTO audit_tindakan_admin')
    assert conn.audit and '[tenant-delete-permanent-commit] TST_01' in conn.audit[0]
    assert hasil['ekspor']['knowledge_base'] == {'glosarium': []}
    assert 'schema_config_json' not in hasil['ekspor']


def test_tenant_diputus_tidak_dihitung_sebagai_pemakai_bersama():
    # Tanpa ini, cabang yang sudah diputus membuat cabang lain di DB yang sama ditolak chat
    # (shared_connection_without_verified_row_scope).
    assert 'shared.diputus_pada IS NULL' in chat_pipeline._SQL_TENANT


def test_daftar_kuota_status_dan_registry_mengabaikan_tenant_diputus():
    # Review 4.3: SQL tenant dan registry dipindah ke service.
    from app.services import registry_database_data, tenant_admin_data
    assert 'WHERE t.diputus_pada IS NULL' in inspect.getsource(tenant_admin_data.daftar_tenant)
    assert 't.diputus_pada IS NULL' in inspect.getsource(tenant_admin_data.lapisan_akses)
    assert 'diputus_pada IS NULL' in inspect.getsource(registry_database_data.daftar_koneksi)


@pytest.mark.anyio
async def test_registry_tidak_bisa_dihapus_selama_ada_tenant_diputus():
    pool = _pool(fetchrow=[{'aktif': 0, 'diputus': 1}])
    with patch.object(db_connections, 'get_core_pool', AsyncMock(return_value=pool)), \
            pytest.raises(GalatDomain) as e:
        await _panggil(db_connections.delete_db_connection, 5, user={'user_id': 1})
    assert e.value.status_code == 400 and 'hapus permanen' in e.value.detail.lower()
    pool.execute.assert_not_awaited()


@pytest.mark.anyio
async def test_fk_registry_saat_balapan_jadi_400_bukan_500():
    import asyncpg
    pool = _pool(fetchrow=[{'aktif': 0, 'diputus': 0}])
    pool.execute = AsyncMock(side_effect=asyncpg.exceptions.ForeignKeyViolationError('fk'))
    with patch.object(db_connections, 'get_core_pool', AsyncMock(return_value=pool)), \
            pytest.raises(GalatDomain) as e:
        await _panggil(db_connections.delete_db_connection, 5, user={'user_id': 1})
    assert e.value.status_code == 400


def test_migrasi_fk_registry_idempotent_dan_restrict():
    from pathlib import Path
    sql = (Path(__file__).resolve().parents[1] / 'sql/migrations/046_fk_tenant_db_connection.sql').read_text(
        encoding='utf-8')
    badan = '\n'.join(b for b in sql.splitlines() if not b.lstrip().startswith('--'))
    assert 'DROP CONSTRAINT IF EXISTS fk_tenants_db_connection' in badan
    assert 'ON DELETE RESTRICT' in badan
    assert ';' not in '\n'.join(b for b in sql.splitlines() if b.lstrip().startswith('--'))



@pytest.mark.anyio
async def test_hapus_permanen_dibatalkan_bila_audit_gagal():
    conn = _Conn({'branch_code': 'TST_01', 'diputus_pada': '2026-12-01'}, audit_gagal=True)
    with patch.object(tenants, 'get_core_pool', AsyncMock(return_value=_pool_conn(conn))),             pytest.raises(RuntimeError, match='audit_logs'):
        await _panggil(tenants.delete_tenant_permanen, 'TST_01', user={'is_root_admin': True})
    # Galat audit menggagalkan transaksi, bukan diam-diam sukses tanpa jejak. Sejak review 3.15 galatnya
    # diteruskan ke middleware galat terpusat yang menjawab 500 seragam (test_galat_terpusat).
