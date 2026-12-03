"""Review 1.15: token lama mati saat password diganti atau akun dinonaktifkan (users.token_version, klaim tv)."""
import inspect
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.core import security
from app.core.security import _tolak_versi_token_basi
from app.routers import auth
from app.services import pengguna_admin


def test_versi_sama_lolos_dan_token_lama_tanpa_tv_dianggap_nol():
    _tolak_versi_token_basi({'tv': 3}, {'token_version': 3})
    _tolak_versi_token_basi({}, {'token_version': 0})
    _tolak_versi_token_basi({}, {})  # baris tiruan tanpa kolom
    _tolak_versi_token_basi({'tv': 1}, None)  # akun hilang ditangani pemeriksaan is_active


@pytest.mark.parametrize('payload,versi', [({}, 1), ({'tv': 1}, 2), ({'tv': 2}, 1)])
def test_versi_beda_ditolak_401(payload, versi):
    with pytest.raises(HTTPException) as e:
        _tolak_versi_token_basi(payload, {'token_version': versi})
    assert e.value.status_code == 401


def test_semua_penjaga_dan_auth_me_memeriksa_versi():
    src = inspect.getsource(security)
    assert src.count('_tolak_versi_token_basi(payload, row)') == 4
    assert src.count('token_version FROM users WHERE id = $1') == 4
    me = inspect.getsource(auth)
    assert '"tv": int(user.get("token_version") or 0)' in me
    # Review 4.3: SQL akun login dan /me pindah ke service akun_login_data.
    from app.services import akun_login_data
    sql_akun = inspect.getsource(akun_login_data)
    assert 'is_active, token_version FROM users WHERE username = $1' in sql_akun
    assert 'is_active, token_version FROM users WHERE id = $1' in sql_akun
    assert 'akun_login_data.ambil_akun_login(' in me and 'akun_login_data.ambil_akun_sesi(' in me


@pytest.mark.anyio
async def test_ganti_password_menaikkan_versi():
    conn = AsyncMock()
    await pengguna_admin.perbarui_pengguna(conn, 5, password='Rahasia-baru-123')
    sql = conn.execute.await_args.args[0]
    assert 'token_version = token_version + 1' in sql


@pytest.mark.anyio
async def test_ubah_email_saja_tidak_mematikan_sesi():
    conn = AsyncMock()
    await pengguna_admin.perbarui_pengguna(conn, 5, email='a@contoh.id')
    assert 'token_version' not in conn.execute.await_args.args[0]


@pytest.mark.anyio
async def test_nonaktifkan_menaikkan_versi_aktifkan_tidak():
    pool = AsyncMock()
    await pengguna_admin.set_status_pengguna(pool, 5, False)
    sql, aktif, uid = pool.execute.await_args.args
    assert 'token_version = token_version + CASE WHEN $1 THEN 0 ELSE 1 END' in sql
    assert (aktif, uid) == (False, 5)


class _ConnAdmin:
    def __init__(self, ids):
        self.ids, self.sql = ids, []

    async def fetch(self, sql, *a):
        self.sql.append(sql)
        return [{'id': i} for i in self.ids]


@pytest.mark.anyio
async def test_admin_terakhir_dikunci_dan_ditolak():
    # Review 1.16: hitung admin aktif sambil mengunci barisnya di transaksi yang sama dengan perubahan.
    conn = _ConnAdmin([7])
    with pytest.raises(HTTPException) as e:
        await pengguna_admin.pastikan_bukan_admin_terakhir(conn, 7, 'menghapus')
    assert e.value.status_code == 400 and 'FOR UPDATE' in conn.sql[0]


@pytest.mark.anyio
async def test_admin_lain_masih_ada_atau_target_bukan_admin_lolos():
    await pengguna_admin.pastikan_bukan_admin_terakhir(_ConnAdmin([7, 8]), 7, 'menghapus')
    await pengguna_admin.pastikan_bukan_admin_terakhir(_ConnAdmin([8]), 7, 'menghapus')


def test_router_user_memeriksa_admin_terakhir_di_dalam_transaksi():
    # Review 4.3: transaksi pintu admin sistem dipindah dari router ke service pengguna_admin.
    from app.services import pengguna_admin as users
    for fungsi in (users.ubah_status_akun, users.hapus_akun, users.ubah_pengguna):
        src = inspect.getsource(inspect.unwrap(fungsi))
        assert 'pastikan_bukan_admin_terakhir(conn,' in src and 'pastikan_bukan_admin_terakhir(pool,' not in src
