import pytest
from app.services.vanna_context import request_context
from app.services.vanna_request_state import inherit_request


@pytest.mark.parametrize('question', [
    'Ubah pembelian saja menjadi Januari 2024 berdasarkan invoice, penjualan tetap.',
    'Koreksi pembelian ke Januari 2024; penjualan seperti sebelumnya.',
    'Penjualan tetap, ubah pembelian menjadi Januari 2024.',
])
def test_retained_domain_does_not_receive_other_domains_new_month(question):
    initial='Penjualan dan pembelian dealer valid Februari 2024'
    previous=request_context(initial,initial)
    result=inherit_request(request_context(question,question),previous,question)
    assert result['domains']['penjualan']['date_range']=={'start':'2024-02-01','end_exclusive':'2024-03-01'}
    assert result['domains']['pembelian']['date_range']=={'start':'2024-01-01','end_exclusive':'2024-02-01'}


def test_explicit_common_new_period_still_changes_both_domains():
    initial='Penjualan dan pembelian Februari 2024'
    question='Ubah penjualan dan pembelian menjadi Januari 2025'
    result=inherit_request(request_context(question,question),request_context(initial,initial),question)
    for domain in result['domains'].values():
        assert domain['date_range']=={'start':'2025-01-01','end_exclusive':'2025-02-01'}


def test_explicit_period_on_retained_domain_is_not_discarded():
    initial='Penjualan dan pembelian Februari 2024'
    question='Ubah pembelian ke Januari 2025; penjualan tetap Maret 2024'
    result=inherit_request(request_context(question,question),request_context(initial,initial),question)
    assert result['domains']['penjualan']['date_range']=={'start':'2024-03-01','end_exclusive':'2024-04-01'}
    assert result['domains']['pembelian']['date_range']=={'start':'2025-01-01','end_exclusive':'2025-02-01'}
