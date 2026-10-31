from app.services.vanna_context import request_context
from app.services.vanna_request_state import inherit_request


def test_explicit_dimension_correction_keeps_each_domain_period():
    previous = request_context('penjualan 2023 dibanding pembelian 2024', 'penjualan 2023 dibanding pembelian 2024')
    question = 'ubah rincian penjualan dan pembelian per model'
    result = inherit_request(request_context(question, question), previous, question)
    assert result['domains']['penjualan']['periods'] == ['2023']
    assert result['domains']['pembelian']['periods'] == ['2024']


def test_one_domain_correction_keeps_other_domain_and_period():
    previous = request_context('penjualan dan pembelian 2024', 'penjualan dan pembelian 2024')
    question = 'ubah pembelian jadi tahun 2025'
    result = inherit_request(request_context(question, question), previous, question)
    assert result['domains']['penjualan']['periods'] == ['2024']
    assert result['domains']['pembelian']['periods'] == ['2025']


def test_new_topic_does_not_inherit_other_domain():
    previous = request_context('penjualan dan pembelian 2024', 'penjualan dan pembelian 2024')
    question = 'sekarang tampilkan servis 2025'
    result = inherit_request(request_context(question, question), previous, question)
    assert set(result['domains']) == {'servis'}
    assert result['domains']['servis']['periods'] == ['2025']
