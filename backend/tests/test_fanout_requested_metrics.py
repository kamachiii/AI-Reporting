from app.services.vanna_context import request_context
from app.services.vanna_fanout_domain import _fanout_multi_domain_vanna


def test_fanout_schema_hint_does_not_authorize_unrequested_metrics():
    question=('Penjualan valid dan pembelian dealer valid Februari 2024 dalam tab terpisah. '
              'Penjualan jumlah_unit dan omzet; pembelian jumlah_unit dan nilai_pembelian berdasarkan invoice.')
    tabs=_fanout_multi_domain_vanna(question,request_spec=request_context(question,question))
    assert len(tabs)==2
    for tab in tabs:
        assert 'atau dapat dihitung tanpa' not in tab['prompt']
        assert 'Definisi metrik pada petunjuk bukan permintaan untuk menambahkan kolom' in tab['prompt']


def test_explicit_tax_components_remain_in_original_fanout_request():
    question='Bandingkan penjualan dan pembelian dealer Februari 2024. Pembelian tampilkan DPP dan PPN terpisah.'
    tabs=_fanout_multi_domain_vanna(question,request_spec=request_context(question,question))
    purchase=next(tab for tab in tabs if tab['id']=='sub_pembelian')
    assert question in purchase['prompt']
    assert 'SUM(hpdpp)' in purchase['prompt'] and 'SUM(hpppn)' in purchase['prompt']
