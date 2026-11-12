"""Audits13800/13801: derived claims need scoped arithmetic, not numeric aliases."""
import pytest

from app.services.database_source import source_scope
from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
from app.services.previous_result_context import (
    previous_result_context, explanation_error, ExplainPreviousResultArgs,
)

ANNUAL = ("SELECT toYear(tanggal) AS tahun,COUNT(nomor) AS jumlah_unit FROM untt_penjualan "
          "WHERE batal=0 AND retur=0 AND tanggal>=toDate('2024-01-01') "
          "AND tanggal<toDate('2026-01-01') GROUP BY tahun ORDER BY tahun LIMIT 500")
MONTHLY = ANNUAL.replace('AS tahun,COUNT', 'AS tahun,toMonth(tanggal) AS bulan,COUNT').replace(
    'GROUP BY tahun ORDER BY tahun', 'GROUP BY tahun,bulan ORDER BY tahun,bulan')
QUESTION = 'Bandingkan jumlah unit penjualan 2024 dan 2025 per tahun untuk seluruh model'
DRAFT = ('2024: 952 unit. 2025: 350 unit. '
         'Jadi 2025 lebih rendah 602 unit dibanding 2024 (turun sekitar 63%).')


def test_audit_13827_amount_before_direction_uses_same_scoped_arithmetic():
    text='2025 tercatat 602 unit lebih rendah dibanding 2024 (sekitar 63% lebih sedikit).'
    actual,proof=shown(text)
    assert actual==text and proof['decision']=='accepted'


def test_audit_13834_direct_change_verb_uses_same_difference_and_percentage():
    text='Jadi volume unit 2025 turun 602 unit dibanding 2024 (sekitar 63% lebih rendah).'
    actual,proof=shown(text)
    assert actual==text and proof['decision']=='accepted'


@pytest.mark.parametrize('text',[
    '2025 naik 602 unit dibanding 2024 (sekitar 63% lebih tinggi).',
    '2025 turun 601 unit dibanding 2024 (sekitar 63% lebih rendah).',
    '2025 turun 602 unit dibanding 2024 (sekitar 36% lebih rendah).',
])
def test_direct_change_verb_still_requires_correct_direction_difference_and_rate(text):
    actual,proof=shown(text)
    assert actual!=text and proof['decision']=='rejected'


@pytest.mark.parametrize('text',[
    '2025 tercatat 603 unit lebih rendah dibanding 2024 (sekitar 63% lebih sedikit).',
    '2025 tercatat 602 unit lebih tinggi dibanding 2024 (sekitar 63% lebih sedikit).',
    '2025 tercatat 602 unit lebih rendah dibanding 2024 (sekitar 64% lebih sedikit).',
    '2025 tercatat 602 unit lebih rendah dibanding 2024 (sekitar 63% lebih banyak).',
])
def test_amount_before_direction_does_not_mask_wrong_arithmetic_or_operator(text):
    actual,proof=shown(text)
    assert actual!=text and proof['decision']=='rejected'


def shown(draft, *, sql=ANNUAL, columns=None, rows=None, count=None):
    rows = [[2024,952],[2025,350]] if rows is None else rows
    proof = {}
    with source_scope({'db_engine':'clickhouse'}):
        result = _ringkasan_vanna_sdk_aman(QUESTION, draft, rows,
            len(rows) if count is None else count, columns=columns or ['tahun','jumlah_unit'],
            sql=sql, diagnostics=proof)
    return result, proof


def test_live_annual_difference_and_rounded_rate_preserve_agent_narrative():
    actual, proof = shown(DRAFT)
    assert actual == DRAFT
    assert proof['decision'] == 'accepted'
    assert proof['matched_comparison_phrases']
    assert 602 not in proof['metric_values']['quantity']
    assert 63 not in proof['allowed_numbers']


@pytest.mark.parametrize('draft', [
    DRAFT.replace('602','603'), DRAFT.replace('63%','64%'),
    DRAFT.replace('lebih rendah','lebih tinggi'), DRAFT.replace('turun sekitar','naik sekitar'),
    DRAFT.replace('dibanding 2024','dibanding 2023'),
    DRAFT+' Ada 602 transaksi lain.', DRAFT+' Omzet Rp 63.',
])
def test_arithmetic_claim_does_not_authorize_wrong_direction_scope_or_reused_numbers(draft):
    actual, proof = shown(draft)
    assert actual != draft and proof['decision'] == 'rejected'


def test_monthly_threshold_is_checked_against_each_group_of_the_named_year():
    draft = 'Sepanjang 2025 semua bulan yang ada di bawah 60 unit.'
    rows = [[2024,1,100],[2024,2,47],[2025,1,59],[2025,2,44]]
    actual, proof = shown(draft, sql=MONTHLY, columns=['tahun','bulan','jumlah_unit'], rows=rows)
    assert actual == draft and proof['decision'] == 'accepted'
    assert 60 not in proof['allowed_numbers']


@pytest.mark.parametrize('draft', [
    'Sepanjang 2024 semua bulan yang ada di bawah 60 unit.',
    'Sepanjang 2025 semua bulan yang ada di bawah 50 unit.',
    'Sepanjang 2023 semua bulan yang ada di bawah 60 unit.',
])
def test_threshold_cannot_borrow_another_year_or_infer_a_missing_year(draft):
    actual, proof = shown(draft, sql=MONTHLY, columns=['tahun','bulan','jumlah_unit'],
                          rows=[[2024,1,100],[2025,1,59],[2025,2,44]])
    assert actual != draft and proof['decision'] == 'rejected'


@pytest.mark.parametrize('sql,count', [
    (ANNUAL.replace('COUNT(nomor)','AVG(nomor)'),2),
    (ANNUAL.replace('COUNT(nomor)','COUNT(DISTINCT nomor)'),2),
    (ANNUAL.replace('LIMIT 500','LIMIT 2'),2),
    (ANNUAL.replace('ORDER BY tahun','HAVING COUNT(nomor)>10 ORDER BY tahun'),2),
    (ANNUAL,500),
])
def test_unsupported_aggregate_or_incomplete_population_does_not_gain_a_derived_allowance(sql,count):
    actual, proof = shown(DRAFT,sql=sql,count=count)
    assert actual != DRAFT and proof['decision'] != 'accepted'


def test_raw_order_does_not_change_arithmetic_support():
    assert shown(DRAFT,rows=[[2025,350],[2024,952]])[0] == DRAFT


def test_zero_base_does_not_prove_a_percentage():
    draft='2025 lebih tinggi 350 unit dibanding 2024 (naik sekitar 100%).'
    assert shown(draft,rows=[[2024,0],[2025,350]])[0] != draft


def test_wrong_direction_is_rejected_even_when_delta_is_also_a_measured_value():
    draft='2025 lebih rendah 350 unit dibanding 2024.'
    actual,proof=shown(draft,rows=[[2024,350],[2025,700]])
    assert actual != draft and proof['reason']=='unsupported_comparison'


def test_threshold_is_rejected_even_when_number_is_a_real_value_in_another_year():
    draft='Sepanjang 2025 semua bulan yang ada di bawah 60 unit.'
    actual,proof=shown(draft,sql=MONTHLY,columns=['tahun','bulan','jumlah_unit'],
        rows=[[2024,1,60],[2025,1,65],[2025,2,44]])
    assert actual != draft and proof['reason']=='unsupported_comparison'


def test_explanation_uses_the_same_scoped_derived_evidence():
    with source_scope({'db_engine':'clickhouse'}):
        context=previous_result_context({'source':'vanna','question':QUESTION,'sql':ANNUAL,
            'columns':['tahun','jumlah_unit'],'rows':[[2024,952],[2025,350]],'row_count':2})
        args=ExplainPreviousResultArgs(tab_ids=[context['tabs'][0]['id']],explanation=DRAFT)
        assert explanation_error(context,args,answer_checks_enabled=False) is None


@pytest.mark.parametrize('draft', [
    'Terjadi penurunan **602 unit** (-63,2%) dari 2024 ke 2025.',
    'Penjualan turun 602 unit (63,24%) dari 2024 ke 2025.',
    'Terjadi kenaikan sebanyak 602 unit (+172%) dari 2025 ke 2024.',
])
def test_direction_first_and_markdown_comparisons_match_the_same_arithmetic(draft):
    actual,proof=shown(draft)
    assert actual==draft and proof['decision']=='accepted'


@pytest.mark.parametrize('draft', [
    'Terjadi penurunan **603 unit** (-63,2%) dari 2024 ke 2025.',
    'Terjadi penurunan **602 unit** (+63,2%) dari 2024 ke 2025.',
    'Terjadi kenaikan **602 unit** (-63,2%) dari 2024 ke 2025.',
    'Terjadi penurunan **602 unit** (-63,2%) dari 2025 ke 2024.',
    'Terjadi penurunan **602 unit** (-63,2%) dari 2023 ke 2025.',
])
def test_direction_first_cannot_change_sign_base_value_or_year(draft):
    actual,proof=shown(draft)
    assert actual!=draft and proof['decision']=='rejected'


@pytest.mark.parametrize('draft,accepted', [
    ('2025 lebih rendah 602 unit (sekitar 63,2% di bawah 2024).',True),
    ('2024 lebih tinggi 602 unit (172% di atas 2025).',True),
    ('2025 lebih rendah 602 unit (sekitar 63,2% di atas 2024).',False),
    ('2025 lebih rendah 602 unit (sekitar 63,3% di bawah 2024).',False),
    ('2025 lebih rendah 602 unit (sekitar 63,2% di bawah 2023).',False),
])
def test_comparison_base_inside_parentheses_is_still_bound_to_the_correct_year(draft,accepted):
    actual,proof=shown(draft)
    assert (actual==draft) is accepted
    assert (proof['decision']=='accepted') is accepted


@pytest.mark.parametrize('draft,accepted', [
    ('2025 lebih rendah **602 unit** dibanding 2024 (sekitar 63% lebih rendah).',True),
    ('2025 lebih rendah 602 unit dibanding 2024 (63,24%).',True),
    ('2025 lebih rendah 602 unit dibanding 2024 (sekitar 63% lebih tinggi).',False),
    ('2025 lebih rendah 602 unit dibanding 2024 (naik sekitar 63% lebih rendah).',False),
])
def test_adjacent_percentage_keeps_its_direction_and_rounding(draft,accepted):
    actual,proof=shown(draft)
    assert (actual==draft) is accepted
    assert (proof['decision']=='accepted') is accepted


@pytest.mark.parametrize('draft,accepted', [
    ('2024 (total 952 unit, 12 bulan). 2025 (total 350 unit, 11 bulan dalam hasil).',True),
    ('2025 memiliki 11 bulan dalam hasil.',True),
    ('2025 memiliki 12 bulan dalam hasil.',False),
    ('2024 (total 952 unit, 11 bulan).',False),
    ('2023 memiliki 11 bulan dalam hasil.',False),
    ('2025 memiliki 11 bulan dalam hasil. Ada 11 unit tambahan.',False),
])
def test_calendar_cardinality_uses_the_named_year_not_a_global_count(draft,accepted):
    rows=[[2024,m,80 if m<12 else 72] for m in range(1,13)]
    rows += [[2025,m,32 if m<11 else 30] for m in range(1,12)]
    actual,proof=shown(draft,sql=MONTHLY,columns=['tahun','bulan','jumlah_unit'],rows=rows)
    assert (actual==draft) is accepted
    assert (proof['decision']=='accepted') is accepted


@pytest.mark.parametrize('draft,accepted', [
    ('2024 lebih tinggi 602 unit dibanding 2025, atau 2025 sekitar 63% lebih rendah dari 2024.',True),
    ('2025 lebih rendah sekitar 63,2% dibanding 2024.',True),
    ('2024 sekitar 172% lebih tinggi dari 2025.',True),
    ('2025 sekitar 63% lebih tinggi dari 2024.',False),
    ('2025 sekitar 64% lebih rendah dari 2024.',False),
    ('2024 sekitar 63% lebih tinggi dari 2025.',False),
    ('2023 sekitar 63% lebih rendah dari 2024.',False),
    ('Bukan 2025 sekitar 63% lebih rendah dari 2024.',False),
])
def test_standalone_rate_is_bound_to_both_periods_and_its_own_base(draft,accepted):
    actual,proof=shown(draft)
    assert (actual==draft) is accepted
    assert (proof['decision']=='accepted') is accepted


@pytest.mark.parametrize('clause,accepted', [
    ('turun sekitar 63% dari 2024',True),
    ('sekitar 63,2% terhadap tahun 2024',True),
    ('penurunan sebesar 63,24% dibanding periode 2024',True),
    ('turun sekitar 63% dari 2025',False),
    ('tidak turun sekitar 63% dari 2024',False),
    ('turun sekitar 63%, ada 17 unit lain',False),
    ('turun 63% dan 64% dari 2024',False),
])
def test_adjacent_comparison_clause_keeps_its_base_and_checks_every_number(clause,accepted):
    draft='2025 lebih rendah 602 unit dibanding 2024 ('+clause+').'
    actual,proof=shown(draft)
    assert (actual==draft) is accepted
    assert (proof['decision']=='accepted') is accepted


@pytest.mark.parametrize('values,accepted', [([35,35],False),([20,35],True)])
def test_month_threshold_uses_month_totals_when_rows_also_include_days(values,accepted):
    sql=MONTHLY.replace('AS bulan,COUNT','AS bulan,toDayOfMonth(tanggal) AS hari,COUNT').replace(
        'GROUP BY tahun,bulan ORDER BY tahun,bulan','GROUP BY tahun,bulan,hari ORDER BY tahun,bulan,hari')
    rows=[[2025,1,i+1,value] for i,value in enumerate(values)]
    draft='Sepanjang 2025 semua bulan yang ada di bawah 60 unit.'
    actual,proof=shown(draft,sql=sql,columns=['tahun','bulan','hari','jumlah_unit'],rows=rows)
    assert (actual==draft) is accepted
    assert (proof['decision']=='accepted') is accepted

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
