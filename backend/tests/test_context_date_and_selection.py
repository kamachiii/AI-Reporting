from app.services.vanna_context import request_context
from app.services.vanna_request_state import RequestInterpretation, apply_interpretation, inherit_request


def test_year_metadata_does_not_erase_explicit_month_range():
    question='Penjualan valid Februari 2024 per bulan'
    spec=request_context(question,question)
    assert spec['domains']['penjualan']['date_range']=={'start':'2024-02-01','end_exclusive':'2024-03-01'}
    result=apply_interpretation(spec,RequestInterpretation(action='new_topic',domain='penjualan',periods=['2024']))
    assert result['domains']['penjualan']['date_range']==spec['domains']['penjualan']['date_range']


def test_selected_prior_domain_inherits_period_and_native_sources():
    initial='Penjualan dan pembelian dealer valid Februari 2024'
    prior=request_context(initial,initial)
    prior=apply_interpretation(prior,RequestInterpretation(domain_updates={'pembelian':{
        'date_source':'untt_pembelian.tglinvoice','fact_source':'untt_pembelian',
        'metric_sources':{'jumlah_unit':{'source':'untt_pembelian','aggregation':'count'},
                          'nilai_pembelian':{'source':'untt_pembelian.hpunit','aggregation':'sum'}}}}))
    followup='Pembeliannya saja, tetap cakupan dan definisi sebelumnya.'
    result=inherit_request(request_context(followup,followup),prior,followup)
    domain=result['domains']['pembelian']
    assert domain['periods']==['2024']
    assert domain['date_range']=={'start':'2024-02-01','end_exclusive':'2024-03-01'}
    assert domain['date_source']=='untt_pembelian.tglinvoice'
    assert domain['metric_sources']['nilai_pembelian']['source']=='untt_pembelian.hpunit'


def test_new_year_replaces_prior_month_range():
    initial='Penjualan Februari 2024'
    prior=request_context(initial,initial)
    followup='Ubah penjualan menjadi seluruh tahun 2025'
    current=inherit_request(request_context(followup,followup),prior,followup)
    result=apply_interpretation(current,RequestInterpretation(domain='penjualan',periods=['2025']))
    assert result['domains']['penjualan']['periods']==['2025']
    assert not result['domains']['penjualan'].get('date_range')


def test_new_topic_service_does_not_inherit_purchase_month():
    prior=request_context('Pembelian Februari 2024','Pembelian Februari 2024')
    question='Ganti topik. Seluruh WO servis tanpa filter tahun.'
    result=inherit_request(request_context(question,question),prior,question)
    assert set(result['domains'])=={'servis'}
    assert not result['domains']['servis'].get('periods')
    assert not result['domains']['servis'].get('date_range')
