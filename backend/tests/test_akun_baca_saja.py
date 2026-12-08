"""Fase 2.7: akun PostgreSQL/MySQL/MariaDB berhak lebih ditandai saat diuji dan ditolak saat disimpan."""
import asyncio
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.routers.admin import db_connections
from app.services import source_probe
from app.services.source_probe import alasan_hak_berlebih, alasan_hak_mysql, alasan_tolak_akun

AKUN = '`u`@`%`'


def test_mysql_select_only_diterima():
    assert alasan_hak_mysql([f'GRANT USAGE ON *.* TO {AKUN}', f'GRANT SELECT, SHOW VIEW ON `dms`.* TO {AKUN}'],
                            'NONE') == []
    assert alasan_hak_mysql([f'GRANT SELECT ON `dms`.`untt_penjualan` TO {AKUN}'], None) == []


@pytest.mark.parametrize('grant,harapan', [
    (f'GRANT ALL PRIVILEGES ON *.* TO {AKUN} WITH GRANT OPTION', ['grant option', 'superuser']),
    (f'GRANT SUPER ON *.* TO {AKUN}', ['superuser']),
    (f'GRANT ALL PRIVILEGES ON `dms`.* TO {AKUN}', ['izin tulis']),
    (f'GRANT SELECT, INSERT, UPDATE ON `dms`.* TO {AKUN}', ['izin tulis']),
    (f'GRANT SELECT (`a`, `b`), UPDATE (`a`) ON `dms`.`t` TO {AKUN}', ['izin tulis']),
    (f'GRANT CREATE TEMPORARY TABLES ON `dms`.* TO {AKUN}', ['izin tulis']),
    (f'GRANT RELOAD, BACKUP_ADMIN ON *.* TO {AKUN}', ['hak administrasi']),
    (f'GRANT PROXY ON ``@`` TO {AKUN} WITH GRANT OPTION', ['grant option', 'hak administrasi']),
])
def test_mysql_hak_berlebih_ditandai(grant, harapan):
    assert alasan_hak_mysql([grant], 'NONE') == harapan


def test_mysql_peran_hanya_ditandai_bila_aktif():
    grants = [f'GRANT USAGE ON *.* TO {AKUN}', f'GRANT `penulis`@`%` TO {AKUN}']
    assert alasan_hak_mysql(grants, 'NONE') == []
    assert alasan_hak_mysql(grants, None) == []  # MariaDB: NULL tanpa peran aktif
    assert alasan_hak_mysql(grants, '`penulis`@`%`') == ['peran aktif']


def test_mariadb_baris_grant_dengan_hash_password_tetap_terbaca():
    grant = f"GRANT ALL PRIVILEGES ON *.* TO {AKUN} IDENTIFIED BY PASSWORD '*ABC' WITH GRANT OPTION"
    assert alasan_hak_mysql([grant], None) == ['grant option', 'superuser']


def test_postgres_izin_create_skema_ditandai():
    baris = {'rolsuper': False, 'rolcreaterole': False, 'rolcreatedb': False, 'rolbypassrls': False,
             'bisa_tulis': False, 'bisa_buat': True}
    assert alasan_hak_berlebih(baris) == ['izin CREATE skema']
    assert "has_schema_privilege(n.oid, 'CREATE')" in source_probe._SQL_HAK_AKUN_PG
    assert "has_table_privilege(c.oid, 'TRIGGER')" in source_probe._SQL_HAK_AKUN_PG


@pytest.mark.parametrize('hasil,harapan', [
    ({'status': 'disconnected'}, []),
    ({'status': 'connected', 'engine': 'postgresql'}, []),
    ({'status': 'connected', 'engine': 'mysql', 'account_requirement': 'select_only',
      'permission_reason': ['izin tulis']}, ['izin tulis']),
    ({'status': 'connected', 'engine': 'clickhouse', 'readiness_issues': ['readonly harus 1; saat ini 0.']},
     ['readonly harus 1; saat ini 0.']),
    ({'status': 'connected', 'engine': 'sqlserver', 'required_permission': 'SHOWPLAN'}, []),
])
def test_alasan_tolak_akun(hasil, harapan):
    assert alasan_tolak_akun(hasil) == harapan


class _Pool:
    def __init__(self, lama=None):
        self.lama, self.dibuat = lama, None

    async def fetchrow(self, sql, *args):
        return self.lama

    async def fetchval(self, sql, *args):
        if 'INSERT' in sql:
            self.dibuat = args
            return 9
        return None


DATA = {'name': 'Baru', 'db_host': '10.1.1.1', 'db_port': 3306, 'db_name': 'dms', 'db_username': 'root',
        'db_password': 'rahasia', 'db_engine': 'mysql'}


def _patch(monkeypatch, pool, hasil):
    monkeypatch.setattr(db_connections, 'get_core_pool', AsyncMock(return_value=pool))
    probe = AsyncMock(return_value=hasil)
    monkeypatch.setattr(source_probe, 'periksa_akun_calon', probe)
    return probe


def test_daftar_koneksi_berhak_lebih_ditolak_sebelum_disimpan(monkeypatch, mock_admin_audit_pool):
    pool = _Pool()
    buat = AsyncMock(return_value=9)
    monkeypatch.setattr(db_connections.svc, 'buat_koneksi', buat)
    probe = _patch(monkeypatch, pool, {'status': 'connected', 'engine': 'mysql',
                                      'account_requirement': 'select_only', 'permission_reason': ['superuser']})
    with pytest.raises(HTTPException) as galat:
        asyncio.run(db_connections.create_db_connection(db_connections.DbConnectionCreate(**DATA),
                                                        user={'user_id': 1, 'role': 'admin'}))
    assert galat.value.status_code == 422 and 'superuser' in galat.value.detail
    buat.assert_not_awaited()
    row = probe.await_args.args[0]
    assert row['db_password'] != 'rahasia'  # probe menerima password terenkripsi, seperti baris registry


def test_daftar_koneksi_tak_tersambung_tetap_disimpan(monkeypatch, mock_admin_audit_pool):
    buat = AsyncMock(return_value=9)
    monkeypatch.setattr(db_connections.svc, 'buat_koneksi', buat)
    _patch(monkeypatch, _Pool(), {'status': 'disconnected'})
    hasil = asyncio.run(db_connections.create_db_connection(db_connections.DbConnectionCreate(**DATA),
                                                            user={'user_id': 1, 'role': 'admin'}))
    assert hasil['id'] == 9


LAMA = {'id': 3, 'name': 'TST', 'db_host': '10.1.1.1', 'db_port': 5432, 'db_name': 'dms', 'db_username': 'postgres',
        'db_password': 'enkripsi-lama', 'db_engine': 'postgresql', 'db_schemas': ['public'], 'connection_options': {}}


def test_ganti_nama_koneksi_lama_tidak_diperiksa_ulang():
    payload = db_connections.DbConnectionCreate(name='TST baru', db_host='10.1.1.1', db_port=5432, db_name='dms',
                                                db_username='postgres', db_password='')
    assert db_connections._calon_ubahan(dict(LAMA), payload, None) is None


def test_ganti_akun_diperiksa_dengan_password_lama():
    payload = db_connections.DbConnectionCreate(name='TST', db_host='10.1.1.1', db_port=5432, db_name='dms',
                                                db_username='pembaca', db_password='')
    calon = db_connections._calon_ubahan(dict(LAMA), payload, None)
    assert calon['db_username'] == 'pembaca' and calon['db_password'] == 'enkripsi-lama'
    assert calon['db_schemas'] == ['public']


def test_ubah_akun_berhak_lebih_ditolak(monkeypatch, mock_admin_audit_pool):
    ubah = AsyncMock()
    monkeypatch.setattr(db_connections.svc, 'ubah_koneksi', ubah)
    _patch(monkeypatch, _Pool(dict(LAMA)), {'status': 'connected', 'engine': 'postgresql',
                                           'account_requirement': 'select_only', 'permission_reason': ['superuser']})
    payload = db_connections.DbConnectionCreate(name='TST', db_host='10.1.1.1', db_port=5432, db_name='dms',
                                                db_username='admin', db_password='baru')
    with pytest.raises(HTTPException) as galat:
        asyncio.run(db_connections.update_db_connection(3, payload, user={'user_id': 1, 'role': 'admin'}))
    assert galat.value.status_code == 422
    ubah.assert_not_awaited()


def test_alasan_sqlserver_satu_kode_tidak_dipecah():
    hasil = {'status': 'connected', 'engine': 'sqlserver', 'account_requirement': 'select_only',
             'permission_reason': 'elevated_role'}
    assert alasan_tolak_akun(hasil) == ['peran administrator (sysadmin/db_owner/db_securityadmin)']
