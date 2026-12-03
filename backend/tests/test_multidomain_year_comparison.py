"""Regressions for local01 audits13222/13223: scope and evidence stay per year."""
import pytest

from app.services.request_semantics import domain_specs
from app.services.vanna_fanout_domain import _fanout_multi_domain_vanna
from app.services.fanout_engine import susun_ringkasan_eksekutif_multi


@pytest.mark.parametrize('question', [
    'bandingkan data penjualan dan pembelian di tahun 2025 dan 2026',
    'data penjualan berbanding pembelian 2025 2026',
    'penjualan 2025 vs penjualan 2026 vs pembelian 2025 vs pembelian 2026',
    'bandingkan penjualan 2025 dan 2026 dengan pembelian',
])
def test_shared_comparison_keeps_both_years_for_each_domain(question):
    specs=domain_specs(question)
    assert specs['penjualan']['periods']==['2025','2026']
    assert specs['pembelian']['periods']==['2025','2026']
    for tab in _fanout_multi_domain_vanna(question):
        assert '2025' in tab['title'] and '2026' in tab['title']
        assert '2025' in tab['_shape_question'] and '2026' in tab['_shape_question']
        assert 'seluruh periode' not in tab['_shape_question']
        assert 'satu baris agregat penjualan tahun 2025' not in tab['hint']
        assert 'per tahun' in tab['prompt'].lower()
        if tab['id']=='sub_pembelian':
            assert 'retur' in tab['hint'].lower()


@pytest.mark.parametrize('question,sales,purchases,all_purchase', [
    ('penjualan 2024 dibanding pembelian 2025 dan 2026',['2024'],['2025','2026'],False),
    ('penjualan 2025 dan 2026 dibanding pembelian seluruh periode',['2025','2026'],[],True),
    ('penjualan dibanding pembelian',[],[],False),
    ('penjualan dan pembelian 2024',['2024'],['2024'],False),
])
def test_distinct_and_unbounded_scopes_are_preserved(question,sales,purchases,all_purchase):
    specs=domain_specs(question)
    assert specs['penjualan']['periods']==sales
    assert specs['pembelian']['periods']==purchases
    assert specs['pembelian']['all_periods']==all_purchase


def reports():
    return [
        {'id':'sub_mobil','title':'Penjualan Mobil (2025, 2026)',
         'columns':['tahun','unit_terjual','total_omzet'],
         'rows':[[2025,2686,141164414333],[2026,100,20000000000]],'row_count':2,
         'column_metadata':{'unit_terjual':{'kind':'quantity'},'total_omzet':{'kind':'money','primary':True,'label':'Omzet Penjualan'}}},
        {'id':'sub_pembelian','title':'Pembelian Unit (2025)',
         'columns':['tahun','jumlah_transaksi','total_termasuk_pajak'],
         'rows':[[2025,3093,138269876457],[2026,3515,161713890628]],'row_count':2,
         'column_metadata':{'jumlah_transaksi':{'kind':'quantity'},'total_termasuk_pajak':{'kind':'money','primary':True,'label':'Nilai Pembelian Tercatat'}}},
    ]


def test_summary_preserves_all_years_and_never_pairs_latest_row_with_first_year():
    summary=susun_ringkasan_eksekutif_multi(reports(),'bandingkan penjualan dan pembelian 2025 dan 2026')
    assert 'Penjualan Mobil (2025): 2.686' in summary
    assert 'Penjualan Mobil (2026): 100' in summary
    assert 'Pembelian Unit (2025): 3.093' in summary
    assert 'Pembelian Unit (2026): 3.515' in summary
    assert 'Rasio ' not in summary


def test_summary_is_invariant_under_year_row_order():
    data=reports();q='penjualan dan pembelian 2025 vs 2026'
    before=susun_ringkasan_eksekutif_multi(data,q)
    for tab in data:tab['rows'].reverse()
    assert susun_ringkasan_eksekutif_multi(data,q)==before


def test_no_fabricated_cutoff_and_no_ratio_between_different_years():
    data=reports()
    data[0]['rows']=data[0]['rows'][:1]
    data[1]['rows']=data[1]['rows'][1:]
    summary=susun_ringkasan_eksekutif_multi(data,'bandingkan penjualan 2025 dengan pembelian 2026')
    assert 'Juni' not in summary and 'pertengahan tahun' not in summary
    assert 'Rasio ' not in summary

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
