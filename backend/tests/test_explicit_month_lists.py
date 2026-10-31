"""Explicit calendar unions survive without optional Agent metadata."""
import pytest
from app.services.vanna_context import request_context,project_request_context
from app.services.vanna_request_state import inherit_request,RequestInterpretation,apply_interpretation
from app.services.public_result_scope import public_result_scope

JAN={'start':'2024-01-01','end_exclusive':'2024-02-01'}
MAR={'start':'2024-03-01','end_exclusive':'2024-04-01'}


@pytest.mark.parametrize('question',[
    'Total gabungan penjualan valid hanya Januari dan Maret 2024, bukan Februari. Jangan isi celah antarbulan. Kolom jumlah_unit,omzet.',
    'Penjualan Januari dan Maret 2024',
    'Penjualan Januari 2024 dan Maret 2024',
    'Penjualan Januari, Maret 2024',
    'Penjualan Januari, Maret, dan Desember 2024',
])
def test_explicit_month_list_does_not_require_tool_interpretation(question):
    context=request_context(question,question)
    expected=[JAN,MAR]+([{'start':'2024-12-01','end_exclusive':'2025-01-01'}] if 'Desember' in question else [])
    assert context['domains']['penjualan']['date_ranges']==expected
    assert public_result_scope(context,'')['date_ranges']==expected
    # A coarse year declaration must not erase explicit request precision.
    result=apply_interpretation(context,RequestInterpretation(periods=['2024']))
    assert result['domains']['penjualan']['date_ranges']==expected


def test_disjoint_scope_survives_actual_followup_and_domain_projection():
    question='Penjualan dan pembelian Januari dan Maret 2024, bukan Februari'
    initial=request_context(question,question)
    question='Rincikan per bulan, tetap hanya kedua bulan tadi dan hanya bulan dengan transaksi.'
    result=inherit_request(request_context(question,question),initial,question)
    assert result['domains']['pembelian']['date_ranges']==[JAN,MAR]
    assert result['domains']['penjualan']['date_ranges']==[JAN,MAR]
    assert project_request_context(result,'sub_pembelian','pembelian perbulan')['domains']['pembelian']['date_ranges']==[JAN,MAR]


def test_month_lists_keep_each_domains_year():
    question='Penjualan Januari dan Maret 2024, pembelian Februari dan April 2023'
    result=request_context(question,question)
    assert result['domains']['penjualan']['date_ranges']==[JAN,MAR]
    assert result['domains']['pembelian']['date_ranges']==[
        {'start':'2023-02-01','end_exclusive':'2023-03-01'},
        {'start':'2023-04-01','end_exclusive':'2023-05-01'}]


@pytest.mark.parametrize('question',[
    'Penjualan Januari dan Maret',
    'Penjualan Januari 2023 dan Maret',
    'Penjualan 1 Januari dan Maret 2024',
    'Penjualan Januari dan Maret 2024 atau 2025',
    'Penjualan bukan hanya Januari dan Maret 2024',
    'Penjualan selain Januari dan Maret 2024',
    'Penjualan seluruh periode, kecuali Januari dan Maret 2024',
    'Penjualan Januari, Maret dan Mei 2024 atau April',
    'Penjualan Januari dan Maret 2024 ditambah 2024-06-01',
])
def test_incomplete_alternative_and_excluded_lists_are_not_positive_bounded_scope(question):
    domain=request_context(question,question)['domains']['penjualan']
    assert not domain.get('date_ranges') and not domain.get('date_range')


def test_continuous_range_stays_continuous_and_different_years_stay_explicit():
    question='Penjualan Januari sampai Maret 2024'
    domain=request_context(question,question)['domains']['penjualan']
    assert domain['date_range']=={'start':'2024-01-01','end_exclusive':'2024-04-01'}
    question='Penjualan Januari 2023 dan Maret 2024'
    domain=request_context(question,question)['domains']['penjualan']
    assert domain['date_ranges']==[{'start':'2023-01-01','end_exclusive':'2023-02-01'},MAR]


def test_explicit_annual_domain_does_not_inherit_other_domains_month_list():
    question='Penjualan 2024, pembelian Januari dan Maret 2024'
    domains=request_context(question,question)['domains']
    assert not domains['penjualan'].get('date_ranges') and not domains['penjualan'].get('date_range')
    assert domains['pembelian']['date_ranges']==[JAN,MAR]
