import pytest
from app.services.database_source import source_scope
from app.services.vanna_fanout_domain import _fanout_multi_domain_vanna
from app.services.result_shape_guard import _requested_service_intervals

QUESTION=('Tampilkan dua laporan bulanan tahun 2024: penjualan valid dan kunjungan servis '
          'paket 15.000 KM dan 20.000 KM. Jangan hitung paket 120.000 atau 220.000 KM sebagai 20.000 KM.')


@pytest.mark.parametrize('engine',['postgresql','mysql','mariadb','sqlserver'])
def test_monthly_multi_package_fanout_keeps_grain_and_negative_packages(engine):
    with source_scope({'db_engine':engine}):
        domains=_fanout_multi_domain_vanna(QUESTION)
    service=next(d for d in domains if d['id']=='sub_servis')
    assert service['_expected_columns']==['bulan','kunjungan_15k','kunjungan_20k']
    assert 'satu baris' not in service['hint'].lower()
    assert 'per bulan' in service['hint'].lower()
    assert 'kunjungan_120k' not in service['hint'] and 'kunjungan_220k' not in service['hint']
    assert QUESTION in service['prompt']
    assert 'PostgreSQL' not in service['prompt'] if engine!='postgresql' else True


@pytest.mark.parametrize('text,expected',[
    ('servis 15K dan 20K. Jangan hitung 120.000 atau 220.000 KM sebagai 20K',({15000,20000},{120000,220000})),
    ('servis 20K dan 120K',({20000,120000},set())),
    ('bukan 20K tapi 15K',({15000},{20000})),
    ('servis selain 15K, 20K', (set(),{15000,20000})),
    ('servis 20K tahun 2024, kecuali 120K dan 220K',({20000},{120000,220000})),
    ('penjualan tahun 2000 dan servis 20K',({20000},set())),
    ('omzet Rp1.000.000 dan servis 20K',({20000},set())),
])
def test_interval_scope_distinguishes_requested_excluded_and_reference(text,expected):
    assert _requested_service_intervals(text)==expected
