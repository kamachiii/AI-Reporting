"""Review 1.13: connection_options kosong tidak lagi berarti asyncpg 'prefer' (TLS tanpa verifikasi,
turun diam-diam ke plaintext). Mode diterapkan selalu dengan default verify."""
import ssl

import pytest

from app.services.database_source import SourceConfig
from app.services.tenant_pool import TenantPoolManager, opsi_ssl_postgres


def test_opsi_kosong_berarti_verify():
    hasil = opsi_ssl_postgres(SourceConfig(connection_options={}))
    assert isinstance(hasil, ssl.SSLContext)
    assert hasil.verify_mode == ssl.CERT_REQUIRED and hasil.check_hostname


@pytest.mark.parametrize('mode,harap', [('require', 'require'), ('disable', False)])
def test_mode_eksplisit_dihormati(mode, harap):
    assert opsi_ssl_postgres(SourceConfig(connection_options={'tls_mode': mode})) == harap


@pytest.mark.anyio
@pytest.mark.parametrize('opsi', [None, '{}', {}])
async def test_pool_postgres_selalu_mengirim_ssl(opsi, monkeypatch):
    diterima = {}

    async def connector(**kw):
        diterima.update(kw)
        return object()

    mgr = TenantPoolManager(connector=connector)
    monkeypatch.setattr(TenantPoolManager, '_dekripsi_password', staticmethod(lambda row: 'x'))
    row = {'db_host': 'db.contoh.internal', 'db_port': 5432, 'db_name': 'dms', 'db_username': 'ro',
           'db_password': 'enc', 'db_engine': 'postgresql', 'db_schemas': ['public']}
    if opsi is not None:
        row['connection_options'] = opsi
    await mgr._buat_pool(row, 1)
    assert isinstance(diterima.get('ssl'), ssl.SSLContext)
