"""Review 1.19: probe PostgreSQL melaporkan akun superuser/berizin tulis, dan sampel introspeksi mengutip
nama tabel dengan escape (nama tabel tenant bisa memuat tanda kutip)."""
import inspect

import pytest

from app.services import schema_introspector, source_probe
from app.services.source_probe import alasan_hak_berlebih


def _baris(**kw):
    dasar = {'rolsuper': False, 'rolcreaterole': False, 'rolcreatedb': False, 'rolbypassrls': False,
             'bisa_tulis': False}
    dasar.update(kw)
    return dasar


def test_akun_select_only_tidak_ditandai():
    assert alasan_hak_berlebih(_baris()) == []
    assert alasan_hak_berlebih(None) == []


@pytest.mark.parametrize('kolom,nama', [('rolsuper', 'superuser'), ('rolbypassrls', 'bypassrls'),
                                        ('bisa_tulis', 'izin tulis tabel')])
def test_hak_berlebih_ditandai(kolom, nama):
    assert alasan_hak_berlebih(_baris(**{kolom: True})) == [nama]


def test_kueri_hak_memakai_skema_terkonfigurasi_tanpa_interpolasi():
    sql = source_probe._SQL_HAK_AKUN_PG
    assert 'ANY($1::text[])' in sql and 'current_user' in sql
    src = inspect.getsource(source_probe.probe_source)
    assert "permissions_ready=False,account_requirement='select_only'" in src
    assert "bool(schema_loaded) and result['permissions_ready']" in src




def test_sampel_introspeksi_mengutip_nama_tabel():
    src = inspect.getsource(schema_introspector)
    assert 'SELECT * FROM "{t}"' not in src
    assert 'quote_identifier(t, "postgresql")' in src
    from app.services.database_adapters import quote_identifier
    assert quote_identifier('a"; DROP TABLE x; --', 'postgresql') == '"a""; DROP TABLE x; --"'
