from app.services.vanna_context import request_context
from app.services.vanna_request_state import apply_interpretation,RequestInterpretation
from app.services.vanna_fanout_domain import _fanout_multi_domain_vanna


def test_fanout_uses_each_disjoint_range_in_prompt_and_title_without_filling_gap():
    original='Penjualan dan pembelian 2024'
    spec=apply_interpretation(request_context(original,original),RequestInterpretation(periods=['2024-01','2024-03']))
    tabs=_fanout_multi_domain_vanna('Bandingkan penjualan dan pembelian, ikuti periode yang dipilih.',request_spec=spec)
    assert len(tabs)==2
    for tab in tabs:
        for bound in ['2024-01-01','2024-02-01','2024-03-01','2024-04-01']:
            assert bound in tab['prompt'] and bound in tab['title']
        assert 'setiap rentang' in tab['prompt']
        assert 'seluruh periode yang tersedia' not in tab['prompt']
        assert '(seluruh periode)' not in tab['title']


def test_monthly_exact_range_does_not_keep_all_time_sales_hint():
    question='Penjualan dan pembelian Januari 2024 perbulan'
    tabs=_fanout_multi_domain_vanna(question,request_spec=request_context(question,question))
    for tab in tabs:
        assert 'seluruh periode yang tersedia' not in tab['prompt']
        assert '2024-01-01' in tab['prompt'] and '2024-02-01' in tab['prompt']
