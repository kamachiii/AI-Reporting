from app.services.vanna_fanout_domain import _fanout_multi_domain_vanna
from app.services.vanna_context import request_context


def test_combined_year_total_is_not_forced_into_yearly_groups():
    tabs = _fanout_multi_domain_vanna('Tampilkan total gabungan penjualan dan pembelian 2023 dan 2024, satu total untuk kedua tahun')
    assert tabs and len(tabs) == 2
    for tab in tabs:
        assert '; per tahun' not in tab['_shape_question']
        assert 'satu kelompok per tahun' not in tab['prompt']
        assert 'jangan menggabungkannya menjadi satu total' not in tab['prompt'].lower()
        assert 'satu total gabungan' in tab['prompt'].lower()
        assert 'tahun' not in tab['_expected_columns']


def test_daily_multi_year_request_is_not_replaced_by_year_groups():
    tabs = _fanout_multi_domain_vanna('Rincikan penjualan dan pembelian per hari tahun 2023 dan 2024')
    for tab in tabs:
        assert 'per hari' in tab['_shape_question']
        assert '; per tahun' not in tab['_shape_question']
        assert 'tahun' not in tab['_expected_columns']


def test_fanout_uses_parent_periods_for_followup_without_reconstruction():
    parent = request_context('penjualan dan pembelian 2024', 'penjualan dan pembelian 2024')
    tabs = _fanout_multi_domain_vanna('penjualan dan pembelian perbulan', request_spec=parent)
    for tab in tabs:
        assert '2024' in tab['_shape_question']
        assert 'seluruh periode' not in tab['_shape_question']


def test_plain_year_comparison_still_has_both_year_groups():
    for tab in _fanout_multi_domain_vanna('bandingkan penjualan dan pembelian 2023 dan 2024'):
        assert '; per tahun' in tab['_shape_question']
        assert 'tahun' in tab['_expected_columns']
