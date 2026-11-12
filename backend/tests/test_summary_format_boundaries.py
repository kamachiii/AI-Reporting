import json
from pathlib import Path
import pytest
from app.services.summary_evidence import remove_supported_filter_codes
from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
from app.services.previous_result_context import previous_result_context,explanation_error,ExplainPreviousResultArgs

_FIXTURE = Path(__file__).parent / 'fixtures/summary-filter-punctuation-audits.json'
if not _FIXTURE.exists():
    pytest.skip(f'fixture audit {_FIXTURE.name} tidak tersedia (gitignored)',
                allow_module_level=True)

CASES=json.loads(_FIXTURE.read_text(encoding='utf8'))
SQL="SELECT COUNT(*) AS jumlah_unit,SUM(hjakhir) AS omzet FROM sales WHERE batal=0 AND retur=0 AND ((tanggal>='2024-01-01' AND tanggal<'2024-02-01') OR (tanggal>='2024-03-01' AND tanggal<'2024-04-01'))"


@pytest.mark.parametrize('case',CASES)
def test_actual_filter_codes_with_punctuation_are_not_statistics(case):
    from app.services.database_source import SourceConfig,source_scope
    with source_scope(SourceConfig(db_engine='mariadb')):
        proof={}
        assert _ringkasan_vanna_sdk_aman(case['question'],case['draft'],case['rows'],case['row_count'],
            columns=case['columns'],sql=case['sql'],diagnostics=proof)==case['draft']
    assert proof['decision']=='accepted' and proof['rejected_numbers']==[]
    assert len(proof['matched_filter_codes'])==2


@pytest.mark.parametrize('text',["batal=0, retur=0.","batal=0,retur=0.","batal='0', retur='0'.","batal=0; retur=0)"])
def test_separator_and_sentence_punctuation_preserve_exact_filter_codes(text):
    checked,proof=remove_supported_filter_codes(text,SQL)
    assert len(proof)==2 and '0' not in checked


@pytest.mark.parametrize('text',["batal=0.5", "batal=0,5", "batal=0foo", "batal=0.foo", "batal=1", "other=0", "batal='0'foo", "batal='0", "batal=0'"])
def test_code_labels_never_mask_partial_numbers_unknown_values_or_unbalanced_quotes(text):
    assert remove_supported_filter_codes(text,SQL)==(text,[])


def test_filter_zero_does_not_allow_zero_transactions_or_money():
    for draft in ['Filter batal=0, retur=0. Terjual 0 unit, omzet Rp 7.',
                  'Filter batal=0, retur=0. Terjual 1 unit, omzet Rp 0.']:
        proof={}
        assert _ringkasan_vanna_sdk_aman('Penjualan Januari dan Maret 2024',draft,[[1,7]],1,
            columns=['jumlah_unit','omzet'],sql=SQL,diagnostics=proof)!=draft
        assert proof['decision']=='rejected' and len(proof['matched_filter_codes'])==2


@pytest.mark.parametrize('span',[
    '2024-01-01 - 2024-03-31', '2024-01-01-2024-03-31',
    '1 Januari 2024 - 31 Maret 2024', '2024-1-1 sampai 2024-3-31',
    '01/01/2024 - 31/03/2024', '01-01-2024 - 31-03-2024',
])
def test_supported_date_spellings_never_fill_the_gap_between_january_and_march(span):
    proof={};draft='Cakupan '+span+': 1 unit, omzet Rp 7.'
    assert _ringkasan_vanna_sdk_aman('Penjualan Januari dan Maret 2024',draft,[[1,7]],1,
        columns=['jumlah_unit','omzet'],sql=SQL,diagnostics=proof)!=draft
    assert proof['reason']=='unsupported_date_range'


@pytest.mark.parametrize('separator',[' - ',' – '])
def test_exact_entity_date_range_label_is_not_a_calendar_claim(separator):
    label='Campaign 2024-01-01'+separator+'2024-03-31'
    sql=SQL.replace('SELECT COUNT(*)','SELECT model,COUNT(*)')+' GROUP BY model'
    draft=label+': 1 unit, omzet Rp 7.'
    proof={}
    assert _ringkasan_vanna_sdk_aman('Penjualan per model Januari dan Maret 2024',draft,[[label,1,7]],1,
        columns=['model','jumlah_unit','omzet'],sql=sql,diagnostics=proof)==draft
    assert proof['decision']=='accepted'
    wrong=draft+' Cakupan 2024-01-01 sampai 2024-03-31.'
    assert _ringkasan_vanna_sdk_aman('Penjualan per model Januari dan Maret 2024',wrong,[[label,1,7]],1,
        columns=['model','jumlah_unit','omzet'],sql=sql)!=wrong
    ctx=previous_result_context({'source':'vanna','question':'per model Januari dan Maret 2024','sql':sql,
        'columns':['model','jumlah_unit','omzet'],'rows':[[label,1,7]],'row_count':1})
    assert explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=[ctx['tabs'][0]['id']],explanation=draft),answer_checks_enabled=False) is None


@pytest.mark.parametrize('span',[
    '2024-01-01 - 2024-01-31', '1 Januari 2024 - 31 Januari 2024',
    '2024-1-1 sampai 2024-1-31', '01/01/2024 - 31/01/2024',
    '01-01-2024 - 31-01-2024', '2024-01-01 hingga <2024-02-01',
])
def test_equivalent_supported_date_formats_remain_accepted(span):
    draft='Cakupan '+span+': 1 unit, omzet Rp 7.'
    proof={}
    assert _ringkasan_vanna_sdk_aman('Penjualan Januari dan Maret 2024',draft,[[1,7]],1,
        columns=['jumlah_unit','omzet'],sql=SQL,diagnostics=proof)==draft
    assert proof['decision']=='accepted' and not proof['rejected_date_ranges']


@pytest.mark.parametrize('labels,span',[
    (['2024-01-01','2024-03-31'],'2024-01-01 - 2024-03-31'),
    (['1 Januari 2024','31 Maret 2024'],'1 Januari 2024 - 31 Maret 2024'),
    (['01/01/2024','31/03/2024'],'01/01/2024 - 31/03/2024'),
])
def test_calendar_endpoints_returned_as_labels_do_not_authorize_gap(labels,span):
    sql=SQL.replace('SELECT COUNT(*)','SELECT model,COUNT(*)')+' GROUP BY model'
    rows=[[label,1,7] for label in labels]
    draft='Cakupan '+span+': 2 unit, omzet Rp 14.'
    proof={}
    assert _ringkasan_vanna_sdk_aman('Penjualan Januari dan Maret 2024',draft,rows,2,
        columns=['model','jumlah_unit','omzet'],sql=sql,diagnostics=proof)!=draft
    assert proof['reason']=='unsupported_date_range'
    ctx=previous_result_context({'source':'vanna','question':'per model Januari dan Maret 2024','sql':sql,
        'columns':['model','jumlah_unit','omzet'],'rows':rows,'row_count':2})
    error=explanation_error(ctx,ExplainPreviousResultArgs(tab_ids=[ctx['tabs'][0]['id']],explanation=draft),answer_checks_enabled=False)
    assert error and 'Rentang tanggal' in error


def test_constant_period_annotation_cannot_hide_unsupported_date_span():
    label='Campaign 2024-01-01 - 2024-03-31'
    sql=SQL.replace('SELECT COUNT(*)',"SELECT '"+label+"' AS model,COUNT(*)")
    proof={}
    _ringkasan_vanna_sdk_aman('Penjualan Januari dan Maret 2024',label+': 1 unit, omzet Rp 7.',
        [[label,1,7]],1,columns=['model','jumlah_unit','omzet'],sql=sql,diagnostics=proof)
    assert proof['reason']=='unsupported_date_range'

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
