"""Narrative numbers must belong to their metric, not a question/other column."""
import pytest
from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
from app.services.previous_result_context import previous_result_context,explanation_error,ExplainPreviousResultArgs

SQL="SELECT COUNT(*) AS jumlah_unit,SUM(hjakhir) AS omzet FROM untt_penjualan WHERE tanggal>='2024-01-01' AND tanggal<'2025-01-01'"
COLS=['jumlah_unit','omzet']

def summary(question,draft,*,sql=SQL,columns=COLS,rows=None):
    rows=[[1,7]] if rows is None else rows
    proof={}
    shown=_ringkasan_vanna_sdk_aman(question,draft,rows,len(rows),columns=columns,sql=sql,diagnostics=proof)
    return shown,proof


@pytest.mark.parametrize('question',[
    'Penjualan 2024', 'Benarkah ada 99 unit dengan omzet Rp 99 pada 2024?',
])
@pytest.mark.parametrize('draft',[
    'Terjual 99 unit dengan omzet Rp 7.', 'Terjual 1 unit dengan omzet Rp 99.',
    'Terjual 7 unit dengan omzet Rp 7.', 'Terjual 1 unit dengan omzet Rp 1.',
    'Terjual 7 pada 2024.', 'Terdapat 7 transaksi pada 2024.',
    'Omzet IDR 1.', 'Omzet 1 rupiah.', 'Terjual 2024 unit.',
])
def test_question_and_unrelated_values_never_authorize_measured_claim(question,draft):
    shown,proof=summary(question,draft)
    assert shown!=draft and proof['decision']=='rejected'


@pytest.mark.parametrize('draft',[
    'Terjual 1 unit dengan omzet Rp 7 pada 2024.',
    'Terjual 1 pada 2024 dengan omzet IDR 7.',
    'Jumlahnya 1 unit, nilai 7 rupiah.',
])
def test_matching_metrics_are_accepted_even_when_question_contains_wrong_assumption(draft):
    shown,proof=summary('Benarkah ada 99 unit dengan omzet Rp 99 pada 2024?',draft)
    assert shown==draft and proof['decision']=='accepted'


@pytest.mark.parametrize('draft',[
    'Terjual 99 unit dengan omzet Rp 7.', 'Terjual 1 unit dengan omzet Rp 99.',
    'Terjual 7 unit dengan omzet Rp 7.', 'Terjual 1 unit dengan omzet Rp 1.',
])
def test_prior_result_explanation_uses_same_metric_binding_with_semantics_off(draft):
    ctx=previous_result_context({'source':'vanna','question':'Benarkah ada 99 unit dengan omzet Rp 99 pada 2024?',
        'sql':SQL,'columns':COLS,'rows':[[1,7]],'row_count':1})
    error=explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=[ctx['tabs'][0]['id']],explanation=draft),answer_checks_enabled=False)
    assert error
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=[ctx['tabs'][0]['id']],
        explanation='Terjual 1 unit dengan omzet Rp 7 pada 2024.'),answer_checks_enabled=False) is None


def test_calendar_row_count_and_filter_values_are_not_transaction_measurements():
    sql=SQL.replace('SELECT COUNT(*)', 'SELECT EXTRACT(YEAR FROM tanggal)::int AS tahun,COUNT(*)')+' GROUP BY 1'
    shown,proof=summary('Penjualan 2024','Terjual 2024 unit, omzet Rp 7.',sql=sql,columns=['tahun',*COLS],rows=[[2024,1,7]])
    assert proof['decision']=='rejected'
    sql=SQL+' AND status=0'
    assert summary('penjualan status=0','Filter status=0. Terjual 0 unit.',sql=sql)[1]['decision']=='rejected'
    grouped=SQL.replace('SELECT COUNT(*)','SELECT model,COUNT(*)')+' GROUP BY model'
    assert summary('per model','Ada 2 unit.',sql=grouped,columns=['model',*COLS],rows=[['A',5,7],['B',6,8]])[1]['decision']=='rejected'


def test_additive_totals_are_per_metric_and_do_not_cross_currency_quantity():
    sql=SQL.replace('SELECT COUNT(*)','SELECT model,COUNT(*)')+' GROUP BY model'
    cols=['model',*COLS];rows=[['A',3,7],['B',4,8]]
    assert summary('per model','Total 7 unit, omzet Rp 15.',sql=sql,columns=cols,rows=rows)[1]['decision']=='accepted'
    assert summary('per model','Total 15 unit, omzet Rp 7.',sql=sql,columns=cols,rows=rows)[1]['decision']=='rejected'
    reverse=SQL.replace('COUNT(*) AS jumlah_unit,SUM(hjakhir) AS omzet','SUM(hjakhir) AS omzet,COUNT(*) AS jumlah_unit')
    assert summary('Penjualan 2024','Terjual 1 unit, omzet Rp 7.',sql=reverse,columns=['omzet','jumlah_unit'],rows=[[7,1]])[1]['decision']=='accepted'


def test_nonadditive_quantity_never_acquires_total_from_money_column():
    sql='SELECT model,COUNT(DISTINCT nomor) AS jumlah_unit,SUM(hjakhir) AS omzet FROM untt_penjualan GROUP BY model'
    assert summary('per model','Total 7 unit.',sql=sql,columns=['model',*COLS],rows=[['A',3,7],['B',4,8]])[1]['decision']=='rejected'


def test_exact_large_money_string_does_not_round_to_nearby_currency_value():
    value='12345678901234567.89'
    sql='SELECT COUNT(*) AS jumlah_unit,SUM(hjakhir) AS omzet FROM untt_penjualan'
    assert summary('Penjualan','Terjual 1 unit, omzet Rp 12.345.678.901.234.567,89.',sql=sql,rows=[[1,value]])[1]['decision']=='accepted'
    assert summary('Penjualan','Terjual 1 unit, omzet Rp 12.345.678.901.234.567,88.',sql=sql,rows=[[1,value]])[1]['decision']=='rejected'


def test_request_labels_are_preserved_without_authorizing_their_statistics():
    sql=SQL.replace('SELECT COUNT(*)','SELECT model,COUNT(*)')+' GROUP BY model ORDER BY jumlah_unit DESC LIMIT 10'
    kwargs={'sql':sql,'columns':['model',*COLS],'rows':[['HR-V 1.5',1,7]]}
    assert summary('Top 10 model 2024','Top 10 model pada 2024: HR-V 1.5 terjual 1 unit dengan omzet Rp 7.',**kwargs)[1]['decision']=='accepted'
    assert summary('Top 10 model 2024','Top 10 model: HR-V 1.5 terjual 10 unit.',**kwargs)[1]['decision']=='rejected'
    assert summary('Servis 15K tahun 2024','Paket servis 15K pada 2024: 1 kunjungan, nilai Rp 7.')[1]['decision']=='accepted'
    assert summary('Servis 15K tahun 2024','Ada 15K kunjungan, nilai Rp 7.')[1]['decision']=='rejected'


def test_legacy_labels_and_zero_distinctions_remain_available():
    assert summary('model terjual 2024','HR-V 1.5 terjual 153 unit pada 2024.',sql='',columns=[],rows=[['HR-V 1.5',153]])[1]['decision']=='accepted'
    assert summary('Penjualan2024','Hasil ini bukan Rp 0. Terjual 1 unit, omzet Rp 7.')[1]['decision']=='accepted'
    assert summary('Penjualan2024','Terjual 0 unit dengan omzet Rp 0.',rows=[[0,0]])[1]['decision']=='accepted'


def test_unknown_physical_id_is_not_an_untyped_measurement_escape():
    sql=SQL.replace('SELECT COUNT(*)','SELECT nomor AS record_id,COUNT(*)')+' GROUP BY nomor'
    for draft in ['Ada 99 unit, omzet Rp 7.','Ada 1 unit, omzet Rp 99.']:
        assert summary('Penjualan',draft,sql=sql,columns=['record_id',*COLS],rows=[[99,1,7]])[1]['decision']=='rejected'


def test_package_and_top_labels_cannot_borrow_their_number_from_measurements():
    assert summary('Servis 15K tahun2024','Paket servis 120K: 120 kunjungan.',rows=[[120,7]])[1]['decision']=='rejected'
    assert summary('Top 10 penjualan2024','Top 99: 99 unit.',rows=[[99,7]])[1]['decision']=='rejected'


@pytest.mark.parametrize('quote',["'",'"','`'])
def test_explicit_quote_of_wrong_user_assumption_is_not_a_measured_fact(quote):
    question='Benarkah ada 99 unit dengan omzet Rp 99 pada 2024?'
    draft=f'Anda menanyakan {quote}99 unit{quote}. Hasilnya 1 unit dengan omzet Rp 7.'
    assert summary(question,draft)[1]['decision']=='accepted'
    assert summary(question,draft+' Terjual 99 unit.')[1]['decision']=='rejected'
    ctx=previous_result_context({'source':'vanna','question':question,'sql':SQL,'columns':COLS,'rows':[[1,7]],'row_count':1})
    args=ExplainPreviousResultArgs(tab_ids=[ctx['tabs'][0]['id']],explanation=draft)
    assert explanation_error(ctx,args,answer_checks_enabled=False) is None


def test_user_quote_requires_exact_content_and_a_reference_prefix():
    for question,draft in [
        ('Penjualan2024','Anda menanyakan "99 unit". Hasilnya 1 unit, omzet Rp 7.'),
        ('Penjualan 199 unit2024','Anda menanyakan "99 unit". Hasilnya 1 unit, omzet Rp 7.'),
        ('Benarkah 99 unit2024?', 'Terjual "99 unit" dengan omzet Rp 7.'),
    ]:
        assert summary(question,draft)[1]['decision']=='rejected'


@pytest.mark.parametrize('distinction',[
    'Hasil kosong tidak berarti transaksi bernilai Rp0.',
    'Tidak ada baris bukan nilai Rp 0.',
])
def test_zero_distinction_never_authorizes_a_later_measured_zero(distinction):
    assert summary('Penjualan2024',distinction+' Ada 1 unit dengan omzet Rp 7.')[1]['decision']=='accepted'
    assert summary('Penjualan2024',distinction+' Ada 1 unit dengan omzet Rp 0.')[1]['decision']=='rejected'


def test_several_selected_tabs_can_reference_their_different_requested_top_limits():
    tabs=[{'id':str(n),'title':f'Top {n}','query_context':f'Top {n} penjualan2024',
        'sql':SQL,'columns':COLS,'rows':[[1,7]],'row_count':1} for n in [10,20]]
    ctx=previous_result_context({'source':'vanna','tabs':tabs})
    args=ExplainPreviousResultArgs(tab_ids=['10','20'],explanation='Top 10 dan Top 20 masing-masing memuat 1 unit dengan omzet Rp 7.')
    assert explanation_error(ctx,args,answer_checks_enabled=False) is None
    assert explanation_error(ctx,args.model_copy(update={'tab_ids':['10']}),answer_checks_enabled=False)


def test_row_and_dimension_counts_are_not_borrowed_from_money_or_unit_values():
    assert summary('Penjualan2024','Hasil memuat 7 baris.')[1]['decision']=='rejected'
    assert summary('Penjualan2024','Hasil memuat 1 baris.')[1]['decision']=='accepted'
    sql=SQL.replace('SELECT COUNT(*)','SELECT model,COUNT(*)')+' GROUP BY model'
    kwargs={'sql':sql,'columns':['model',*COLS],'rows':[['A',5,7],['B',6,8]]}
    assert summary('per model','Terdapat 7 model.',**kwargs)[1]['decision']=='rejected'
    assert summary('per model','Terdapat 2 model dengan 2 baris hasil.',**kwargs)[1]['decision']=='accepted'


def test_projected_distinct_model_and_calendar_counts_keep_their_metric():
    sql='SELECT COUNT(DISTINCT model) AS n,SUM(hjakhir) AS omzet FROM untt_penjualan'
    assert summary('jumlah model','Ada 7 model, omzet Rp 99.',sql=sql,columns=['n','omzet'],rows=[[7,99]])[1]['decision']=='accepted'
    assert summary('jumlah model','Ada 99 model, omzet Rp 99.',sql=sql,columns=['n','omzet'],rows=[[7,99]])[1]['decision']=='rejected'
    assert summary('jumlah model','Ada 7 unit, omzet Rp 99.',sql=sql,columns=['n','omzet'],rows=[[7,99]])[1]['decision']=='rejected'
    sql='SELECT COUNT(DISTINCT EXTRACT(YEAR FROM tanggal)) AS n,SUM(hjakhir) AS omzet FROM untt_penjualan'
    assert summary('jumlah tahun','Data tercatat pada 2 tahun, omzet Rp 7.',sql=sql,columns=['n','omzet'],rows=[[2,7]])[1]['decision']=='accepted'
    assert summary('jumlah tahun','Data tercatat pada 7 tahun, omzet Rp 7.',sql=sql,columns=['n','omzet'],rows=[[2,7]])[1]['decision']=='rejected'


@pytest.mark.parametrize('draft',['Omzet Rp 1e3.','Omzet 1e3 rupiah.','Ada 1e3 unit.','Terjual 1e3.'])
def test_unparsed_numeric_notation_cannot_pass_as_two_sourced_digits(draft):
    assert summary('Penjualan2024',draft,rows=[[1,3]])[1]['decision']=='rejected'


@pytest.mark.parametrize('value,text',[(1234.56,'Rp 1.234,56'),(-7,'IDR -7'),(7,'Rp 7,00')])
def test_plain_currency_keeps_supported_decimal_sign_and_grouping_formats(value,text):
    assert summary('Penjualan2024','Terjual 1 unit, omzet '+text+'.',rows=[[1,value]])[1]['decision']=='accepted'


def test_direct_numeric_refutation_requires_actual_evidence_and_does_not_license_positive_claim():
    question='Benarkah ada 99 unit dan Rp 99 pada 2024?'
    draft='Jumlahnya bukan 99 unit dan nilainya bukan Rp 99. Hasilnya 1 unit dengan omzet Rp 7.'
    assert summary(question,draft)[1]['decision']=='accepted'
    assert summary(question,draft+' Terjual 99 unit.')[1]['decision']=='rejected'
    assert summary(question,'Jumlahnya bukan 99 unit.',rows=[[99,7]])[1]['decision']=='rejected'
    assert summary(question,'Nilainya bukan Rp 99.',rows=[[1,99]])[1]['decision']=='rejected'
    assert summary(question,'Nilainya bukan Rp 0.',rows=[[1,0]])[1]['decision']=='rejected'


def test_rounding_currency_to_zero_does_not_create_an_actual_zero():
    assert summary('Penjualan2024','Omzet Rp 0 juta.')[1]['decision']=='rejected'
    assert summary('Penjualan2024','Omzet Rp 0 juta.',rows=[[1,0]])[1]['decision']=='accepted'
