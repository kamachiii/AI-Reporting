"""Audit13659/13665: calendar scope and clause punctuation are not quantities."""
import json
from pathlib import Path
import pytest

from app.services.database_source import source_scope
from app.services.summary_evidence import remove_supported_dates, remove_supported_quantity_phrases
from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
from app.services.previous_result_context import previous_result_context, explanation_error, ExplainPreviousResultArgs

_FIXTURE = Path(__file__).parent / 'fixtures/summary-calendar-and-clause-audits-20261022.json'
if not _FIXTURE.exists():
    pytest.skip(f'fixture audit {_FIXTURE.name} tidak tersedia (gitignored)',
                allow_module_level=True)

CASES = json.loads(_FIXTURE.read_text(encoding='utf8'))
FEB = "SELECT COUNT(*) AS jumlah_unit FROM sales WHERE tanggal>='2024-02-01' AND tanggal<'2024-03-01'"


@pytest.mark.parametrize('case', CASES, ids=lambda c: str(c['audit_id']))
def test_actual_calendar_and_clause_summaries_are_accepted_without_new_numeric_allowances(case):
    diagnostics = {}
    with source_scope({'db_engine': case['engine']}):
        shown = _ringkasan_vanna_sdk_aman(case['question'], case['draft'], case['rows'], case['row_count'],
                                        columns=case['columns'], sql=case['sql'], diagnostics=diagnostics)
    assert shown == case['draft']
    assert diagnostics['decision'] == 'accepted'
    assert not diagnostics['rejected_quantity_phrases']
    assert not diagnostics['rejected_numbers']


@pytest.mark.parametrize('checks', [False, True])
def test_explanation_uses_the_same_short_calendar_evidence(checks):
    case = CASES[0]
    with source_scope({'db_engine': case['engine']}):
        context = previous_result_context({'source': 'vanna', 'question': case['question'],
            'columns': case['columns'], 'sql': case['sql'], 'rows': case['rows'], 'row_count': case['row_count']})
        args = ExplainPreviousResultArgs(tab_ids=[context['tabs'][0]['id']], explanation=case['draft'])
        assert explanation_error(context, args, answer_checks_enabled=checks) is None


@pytest.mark.parametrize('span,sql', [
    ('1–31 Jan', "SELECT COUNT(*) AS jumlah_unit,SUM(hjakhir) AS omzet FROM sales WHERE tanggal='2024-01-01' OR tanggal='2024-01-31'"),
    ('1–30 Feb', FEB.replace('COUNT(*) AS jumlah_unit', 'COUNT(*) AS jumlah_unit,SUM(hjakhir) AS omzet')),
])
def test_a_short_invalid_or_gap_span_cannot_borrow_its_day_from_money(span, sql):
    draft = f'Cakupan {span}: 1 unit, omzet Rp 31.'
    proof = {}
    shown = _ringkasan_vanna_sdk_aman('Penjualan 2024', draft, [[1, 31]], 1,
        columns=['jumlah_unit', 'omzet'], sql=sql, diagnostics=proof)
    assert shown != draft and proof['reason'] == 'unsupported_date_range'
    context = previous_result_context({'source':'vanna', 'question':'Penjualan 2024',
        'columns':['jumlah_unit','omzet'], 'rows':[[1,31]], 'row_count':1, 'sql':sql})
    assert explanation_error(context, ExplainPreviousResultArgs(tab_ids=[context['tabs'][0]['id']],
        explanation=draft), answer_checks_enabled=False)


def test_calendar_range_uses_one_proven_sql_interval_not_only_boundary_dates():
    checked, proof = remove_supported_dates('Cakupan 1–29 Feb, bukan jumlah unit.', FEB, [], [])
    assert len(proof) == 1 and '29' not in checked
    assert len(proof[0]['source_dates']) == 29


@pytest.mark.parametrize('engine,expression,literal', [
    ('postgresql', 'tanggal', "DATE '{day}'"),
    ('mysql', 'tanggal', "CAST('{day}' AS DATE)"),
    ('mariadb', 'tanggal', "CAST('{day}' AS DATE)"),
    ('sqlserver', '[tanggal]', "CONVERT(date,'{day}')"),
    ('clickhouse', 'toDate(tanggal)', "toDate('{day}')"),
])
def test_native_calendar_operators_prove_the_same_short_range(engine, expression, literal):
    sql = ('SELECT COUNT(*) AS n FROM sales WHERE '+expression+'>='+literal.format(day='2024-02-01')
           +' AND '+expression+'<'+literal.format(day='2024-03-01'))
    with source_scope({'db_engine':engine}):
        checked, proof = remove_supported_dates('Cakupan 1–29 Feb 2024.', sql, [], [])
    assert len(proof) == 1 and '29' not in checked


@pytest.mark.parametrize('unsupported', ['Ada 29 unit.', 'Omzet Rp 29.'])
def test_a_proven_day_never_becomes_an_allowed_business_number(unsupported):
    draft = 'Cakupan 1–29 Feb. Terjual 4 unit, omzet Rp 7. '+unsupported
    proof = {}
    sql = FEB.replace('COUNT(*) AS jumlah_unit', 'COUNT(*) AS jumlah_unit,SUM(hjakhir) AS omzet')
    assert _ringkasan_vanna_sdk_aman('Penjualan Februari 2024', draft, [[4,7]], 1,
        columns=['jumlah_unit','omzet'], sql=sql, diagnostics=proof) != draft
    assert proof['decision'] == 'rejected' and proof['matched_dates']


@pytest.mark.parametrize('text', ['2024-02-29.', '29/02/2024.', '29-02-2024.'])
def test_a_sentence_period_is_not_a_date_suffix(text):
    checked, proof = remove_supported_dates('Berakhir '+text, FEB, [], [])
    assert len(proof) == 1 and checked.endswith(' .')


@pytest.mark.parametrize('text', ['2024-02-29.5', '2024-02-29.field', '29/02/2024.foo',
                               '29-02-2024/more', '2024-02-29-other'])
def test_date_identifier_or_fraction_suffix_is_never_partially_masked(text):
    assert remove_supported_dates(text, FEB, [], []) == (text, [])


@pytest.mark.parametrize('sql,text', [
    (FEB, 'Cakupan 1–30 Feb'),
    (FEB.replace('2024', '2023'), 'Cakupan 1–29 Feb'),
    (FEB.replace("tanggal<'2024-03-01'", "tanggal<'2024-02-29'"), 'Cakupan 1–29 Feb'),
    ("SELECT * FROM sales WHERE tanggal='2024-02-01' OR tanggal='2024-02-29'", 'Cakupan 1–29 Feb'),
    ("SELECT * FROM sales WHERE a='2024-02-01' AND b='2024-02-29'", 'Cakupan 1–29 Feb'),
    ("SELECT * FROM sales WHERE tanggal>='2024-02-01' OR valid=1", 'Cakupan 1–29 Feb'),
    ("SELECT * FROM sales WHERE NOT(tanggal>='2024-02-01' AND tanggal<'2024-03-01')", 'Cakupan 1–29 Feb'),
    ("SELECT * FROM sales WHERE tanggal>='2023-02-01' AND tanggal<'2025-03-01'", 'Cakupan 1–28 Feb'),
])
def test_unproven_invalid_ambiguous_or_disjoint_calendar_span_remains_unmasked(sql, text):
    assert remove_supported_dates(text, sql, [], []) == (text, [])


@pytest.mark.parametrize('text', ['2024, unit = COUNT(*)', '2024. Unit = COUNT(*)'])
def test_clause_boundary_does_not_create_a_quantity_phrase(text):
    checked, _, unsupported = remove_supported_quantity_phrases(text, [3, 2])
    assert checked == text and not unsupported


@pytest.mark.parametrize('text', ['2024 unit', 'Terjual 2024 unit', '2024,unit', '1e3, unit', '1..2 unit'])
def test_measured_or_malformed_quantities_are_still_rejected(text):
    _, _, unsupported = remove_supported_quantity_phrases(text, [3, 2])
    assert unsupported

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
