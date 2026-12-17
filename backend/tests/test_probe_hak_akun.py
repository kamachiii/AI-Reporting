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




def test_introspeksi_tidak_menyalin_isi_data_tenant():
    """Introspeksi hanya membaca metadata: tidak ada SELECT ke tabel tenant, `sample_rows` selalu kosong."""
    import asyncio

    class SambunganPalsu:
        def __init__(self):
            self.sql = []

        async def fetch(self, sql, *args, **kwargs):
            self.sql.append(sql)
            if 'information_schema.columns' in sql:
                return [{'table_name': 'faktur', 'column_name': 'id', 'data_type': 'integer',
                         'is_nullable': 'NO', 'column_default': None}]
            return []

    conn = SambunganPalsu()
    hasil = asyncio.run(schema_introspector.introspect_schema(conn))
    assert hasil['tables']['faktur']['sample_rows'] == []
    assert not any('SELECT *' in sql.upper() for sql in conn.sql)


def test_kutip_identifier_postgres_menetralkan_kutip_ganda():
    from app.services.database_adapters import quote_identifier
    assert quote_identifier('a"; DROP TABLE x; --', 'postgresql') == '"a""; DROP TABLE x; --"'
