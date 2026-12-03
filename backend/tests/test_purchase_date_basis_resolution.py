"""Audit13732: a business date label must not invent a physical column."""
from copy import deepcopy
import pytest

from app.services.request_semantics import purchase_date_column
from app.services.vanna_context import request_context
from app.services.vanna_request_state import RequestInterpretation,apply_interpretation,inherit_request
from app.services.vanna_fanout_domain import _fanout_multi_domain_vanna
from app.services.result_shape_guard import purchase_semantics_error

QUESTION='Total pembelian dealer valid Februari 2024 berdasarkan tanggal posting, bukan invoice. Kolom jumlah_unit,nilai_pembelian.'
SQL="SELECT COUNT(*) AS jumlah_unit,SUM(hpunit) AS nilai_pembelian FROM untt_pembelian WHERE NOT batal AND NOT retur AND tanggal>='2024-02-01' AND tanggal<'2024-03-01'"


@pytest.mark.parametrize('label,basis', [('posting','posting'),('invoice accounting','invoice_accounting')])
def test_business_date_labels_do_not_create_unverified_physical_columns(label,basis):
    q=QUESTION.replace('posting',label)
    domain=request_context(q,q)['domains']['pembelian']
    assert domain.get('date_source') is None
    assert domain['requested_date_basis']==basis
    assert purchase_date_column(q) is None
    assert all(metric.get('date_source') is None for metric in domain['metric_sources'].values())
    assert domain['date_range']=={'start':'2024-02-01','end_exclusive':'2024-03-01'}
    assert domain['amount_source']=='untt_pembelian.hpunit'


@pytest.mark.parametrize('suffix,column', [('', 'tglinvoice'),('berdasarkan tanggal pembelian','tanggal'),
                                          ('berdasarkan tanggal invoice','tglinvoice')])
def test_existing_invoice_default_and_explicit_purchase_date_remain_candidates(suffix,column):
    q='Total pembelian dealer Februari 2024 '+suffix
    assert purchase_date_column(q)==column
    assert request_context(q,q)['domains']['pembelian']['date_source']=='untt_pembelian.'+column


def test_native_kb_date_choice_survives_a_monthly_modifier():
    original=request_context(QUESTION,QUESTION)
    declared=apply_interpretation(original,RequestInterpretation(domain_updates={'pembelian':{
        'date_source':'untt_pembelian.tanggal','definition_evidence':'glossary:12'}}))
    assert original['domains']['pembelian'].get('date_source') is None
    modifier='rincikan perbulan'
    result=inherit_request(request_context(modifier,QUESTION+'; '+modifier),declared,modifier)
    domain=result['domains']['pembelian']
    assert domain['date_source']=='untt_pembelian.tanggal'
    assert domain['requested_date_basis']=='posting'
    assert domain['date_range']==original['domains']['pembelian']['date_range']


def test_explicit_unknown_basis_releases_old_metric_date_binding_but_preserves_calculation():
    q='Pembelian dealer Februari 2024 berdasarkan tanggal invoice'
    prior=apply_interpretation(request_context(q,q),RequestInterpretation(domain_updates={'pembelian':{
        'date_source':'untt_pembelian.tglinvoice',
        'metric_sources':{'value':{'source':'untt_pembelian.hpunit','aggregation':'sum','date_source':'untt_pembelian.tglinvoice'}},
        'definition_evidence':'fixture invoice mapping'}}))
    before=deepcopy(prior)
    correction='Koreksi pembelian berdasarkan tanggal posting, tetap Februari 2024'
    result=inherit_request(request_context(correction,correction),prior,correction)
    domain=result['domains']['pembelian']
    assert domain['requested_date_basis']=='posting' and domain.get('date_source') is None
    assert domain['metric_sources']['value']=={'source':'untt_pembelian.hpunit','aggregation':'sum','date_source':None}
    assert domain['source_provenance']['date_source']!='vanna_native_tool_declaration'
    assert prior==before


def test_fanout_preserves_business_date_choice_without_inventing_a_column_name():
    q='Bandingkan penjualan dan pembelian dealer Februari 2024 berdasarkan tanggal posting'
    spec=request_context(q,q)
    tabs=_fanout_multi_domain_vanna(q,request_spec=spec)
    purchase=next(t for t in tabs if t['id']=='sub_pembelian')
    assert 'posting' in purchase['hint'].casefold()
    assert 'tglposting' not in purchase['hint'] and 'untt_pembelian.None' not in purchase['hint']
    assert 'KB' in purchase['hint']


def test_optional_meaning_check_uses_a_declared_date_not_a_label_spelling():
    spec=apply_interpretation(request_context(QUESTION,QUESTION),RequestInterpretation(domain_updates={'pembelian':{
        'date_source':'untt_pembelian.tanggal','definition_evidence':'glossary:12'}}))
    assert purchase_semantics_error(SQL,QUESTION,request_spec=spec) is None
    assert purchase_semantics_error(SQL.replace('tanggal>=','tglinvoice>=').replace('tanggal<','tglinvoice<'),
                                    QUESTION,request_spec=spec)
    assert purchase_semantics_error(SQL.replace('SUM(hpunit)','SUM(hpdpp)'),QUESTION,request_spec=spec)
    assert purchase_semantics_error(SQL.replace('2024-02-01','2024-01-01').replace('2024-03-01','2025-01-01'),
                                    QUESTION,request_spec=spec)
