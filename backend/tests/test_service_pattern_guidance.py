"""Regression for audit13698: regex escaping was advertised for native LIKE."""
import pytest

from app.services.database_source import source_scope
from app.services.vanna_context import runtime_kb_items, retrieve_runtime_items


@pytest.mark.parametrize('engine', ['postgresql', 'mysql', 'mariadb', 'sqlserver', 'clickhouse'])
def test_service_guidance_distinguishes_literal_like_regex_and_wo_exclusion(engine):
    schema = {'tables': {
        'srvt_wo': {'columns': [{'name': name} for name in ['nomor', 'tanggal', 'batal']]},
        'srvt_wodetail': {'columns': [{'name': name} for name in ['nomor_wo', 'nama_tasklist']]},
    }}
    with source_scope({'db_engine': engine}):
        items = runtime_kb_items(schema, {})
        item = next(i for i in items if i['id'] == 'definition:service_interval')
        text = item['isi']
        assert 'LIKE/ILIKE bukan regex' in text
        assert "LIKE '%15.000 KM%'" in text
        assert 'SQL Server' in text and 'literal [.]' in text
        assert 'hanya untuk operator regex' in text
        assert 'klasifikasi nama pekerjaan' in text
        assert 'tingkat WO' in text and 'klarifikasi' in text
        selected = retrieve_runtime_items(items, 'Jumlah kunjungan WO paket 15.000 KM tahun 2024')
        assert next(i['isi'] for i in selected if i['id'] == item['id']) == text


def test_service_guidance_does_not_appear_when_physical_detail_columns_are_unavailable():
    assert not any(i['id'] == 'definition:service_interval'
                   for i in runtime_kb_items({'tables': {'srvt_wodetail': {'columns': []}}}, {}))
