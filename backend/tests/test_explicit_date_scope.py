from app.services.request_semantics import domain_specs
from app.services.request_semantics import explicit_date_range
import pytest
from app.services.vanna_context import request_context
from app.services.vanna_fanout_domain import _fanout_multi_domain_vanna


def test_shared_month_range_is_inherited_without_widening_years():
    context = request_context('penjualan dan pembelian Januari 2024 sampai Maret 2025',
                              'penjualan dan pembelian Januari 2024 sampai Maret 2025')
    for domain in context['domains'].values():
        assert domain['date_range']['start'] == '2024-01-01'
        assert domain['date_range']['end_exclusive'] == '2025-04-01'


def test_explicit_year_on_other_domain_is_not_replaced_by_month():
    context = domain_specs('penjualan tahun 2024 dibanding pembelian Februari 2024')
    assert not context['penjualan'].get('date_range')
    assert context['pembelian']['date_range']['end_exclusive'] == '2024-03-01'


def test_range_prompt_uses_exact_bounds_instead_of_full_year_filter():
    question = 'total penjualan dan pembelian Januari 2024 sampai Maret 2025'
    context = request_context(question, question)
    for tab in _fanout_multi_domain_vanna(question, request_spec=context):
        assert '2025-04-01' in tab['prompt']
        assert '; per tahun' not in tab['_shape_question']


def test_shared_year_range_keeps_both_month_endpoints():
    assert explicit_date_range('Penjualan April hingga Juni 2024') == {
        'start':'2024-04-01','end_exclusive':'2024-07-01'}


@pytest.mark.parametrize('text', [
    'Penjualan Januari dan Maret 2024',
    'Bandingkan Januari vs Maret 2024',
    'Penjualan Desember sampai Februari 2024',
    'Penjualan 31 Februari sampai Maret 2024',
])
def test_incomplete_or_ambiguous_calendar_is_not_silently_the_last_month(text):
    assert explicit_date_range(text) is None


def test_named_day_range_with_shared_year_is_inclusive_at_end():
    assert explicit_date_range('Penjualan 28 Februari hingga 1 Maret 2024') == {
        'start':'2024-02-28','end_exclusive':'2024-03-02'}
