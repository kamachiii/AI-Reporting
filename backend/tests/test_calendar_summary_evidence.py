"""Calendar bounds must follow Boolean scope, never flatten disjoint OR arms."""
import json
from datetime import date
from pathlib import Path
import pytest
from app.services.turunan_hasil import _explanation_dates
from app.services.previous_result_context import previous_result_context,explanation_error,ExplainPreviousResultArgs
from app.services.summary_evidence import remove_supported_dates
from app.services.vanna_engine import _ringkasan_vanna_sdk_aman


SQL="SELECT COUNT(*) AS jumlah_unit,SUM(hjakhir) AS omzet FROM sales WHERE ((tanggal >= '2024-01-01' AND tanggal < '2024-02-01') OR (tanggal >= '2024-03-01' AND tanggal < '2024-04-01'))"

_FIXTURE = Path(__file__).parent / 'fixtures/summary-calendar-disjoint-audits.json'
if not _FIXTURE.exists():
    pytest.skip(f'fixture audit {_FIXTURE.name} tidak tersedia (gitignored)',
                allow_module_level=True)


@pytest.mark.parametrize('case',json.loads(_FIXTURE.read_text(encoding='utf8')))
def test_actual_rejected_summaries_have_evidenced_disjoint_dates(case):
    from app.services.database_source import source_scope,SourceConfig
    with source_scope(SourceConfig(db_engine=case['engine'])):
        diagnostics={}
        assert _ringkasan_vanna_sdk_aman(case['question'],case['draft'],case['rows'],case['row_count'],
            columns=case['columns'],sql=case['sql'],diagnostics=diagnostics)==case['draft']
    assert diagnostics['decision']=='accepted'
    assert diagnostics['rejected_numbers']==[]
    assert len(diagnostics['matched_dates'])>=4


def test_disjoint_bounds_keep_each_branch_without_filling_gap():
    dates=_explanation_dates({'sql':SQL,'rows':[]})
    assert {date(2024,1,1),date(2024,1,31),date(2024,2,1),date(2024,3,1),date(2024,3,31),date(2024,4,1)}<=dates
    assert date(2024,2,29) not in dates


@pytest.mark.parametrize('predicate',[
    "tanggal >= '2024-01-01' OR valid=1",
    "NOT (tanggal >= '2024-01-01' AND tanggal < '2024-04-01')",
    "EXISTS(SELECT 1 FROM ignored WHERE d='2024-01-01') OR valid=1",
    "tanggal='2024-01-01' OR posted='2024-03-01'",
    "tanggal>='2024-01-01' OR tanggal<'2024-04-01'",
])
def test_noncalendar_alternative_negation_or_different_date_sources_do_not_prove_bounds(predicate):
    assert not _explanation_dates({'sql':'SELECT COUNT(*) FROM sales WHERE '+predicate,'rows':[]})


def test_unreachable_cte_or_case_literal_never_proves_a_calendar_bound():
    sql="WITH ignored AS(SELECT * FROM facts WHERE d='2024-06-01') SELECT CASE WHEN n=1 THEN '2024-05-01' ELSE NULL END AS label FROM sales WHERE valid=1"
    assert not _explanation_dates({'sql':sql,'rows':[]})


@pytest.mark.parametrize('text',[
    'Cakupan 2024-01-01 s.d. 2024-03-31; jumlah 1, omzet Rp 7.',
    'Periode 1 Januari 2024 sampai 31 Maret 2024; jumlah 1, omzet Rp 7.',
])
def test_dates_at_each_edge_do_not_authorize_a_continuous_span_through_the_gap(text):
    diagnostics={}
    assert _ringkasan_vanna_sdk_aman('Januari dan Maret 2024',text,[[1,7]],1,
        columns=['jumlah_unit','omzet'],sql=SQL,diagnostics=diagnostics)!=text
    assert diagnostics['reason']=='unsupported_date_range'


def test_explanation_uses_the_same_calendar_proof_and_rejects_gap_claim():
    ctx=previous_result_context({'source':'vanna','sql':SQL,'columns':['jumlah_unit','omzet'],
        'rows':[[1,7]],'row_count':1,'question':'Januari dan Maret 2024'})
    tab=ctx['tabs'][0]['id']
    good=ExplainPreviousResultArgs(tab_ids=[tab],explanation='Cakupan 2024-01-01 s.d. 2024-01-31 ditambah 2024-03-01 s.d. 2024-03-31; jumlah 1, omzet Rp 7.')
    assert explanation_error(ctx,good,answer_checks_enabled=False) is None
    bad=good.model_copy(update={'explanation':'Cakupan 2024-01-01 sampai 2024-03-31; jumlah 1, omzet Rp 7.'})
    assert 'rentang' in explanation_error(ctx,bad,answer_checks_enabled=False).lower()


def test_a_legitimate_exclusive_end_is_still_allowed_without_authorizing_gap_day():
    checked,proof=remove_supported_dates('tanggal <2024-02-01 dan tanggal <2024-04-01',SQL,[],[])
    assert len(proof)==2 and '2024' not in checked
    assert remove_supported_dates('tanggal 2024-02-29',SQL,[],[])==('tanggal 2024-02-29',[])


@pytest.mark.parametrize('engine,expression,bound',[
    ('postgresql','tanggal',"DATE '{day}'"),
    ('mysql','DATE(tanggal)',"DATE('{day}')"),
    ('mariadb','tanggal',"CAST('{day}' AS DATE)"),
    ('sqlserver','[tanggal]',"CONVERT(date,'{day}')"),
    ('clickhouse','toDate(tanggal)',"toDate('{day}')"),
])
def test_native_date_forms_keep_the_same_disjoint_scope(engine,expression,bound):
    from app.services.database_source import source_scope,SourceConfig
    from app.services.summary_evidence import _sql_period_years
    from app.services.calendar_evidence import unsupported_date_ranges
    sql=SQL.replace('tanggal',expression)
    for day in ['2024-01-01','2024-02-01','2024-03-01','2024-04-01']:
        sql=sql.replace("'"+day+"'",bound.format(day=day))
    with source_scope(SourceConfig(db_engine=engine)):
        assert date(2024,3,31) in _explanation_dates({'sql':sql,'rows':[]})
        assert _sql_period_years(sql)==[2024]
        assert unsupported_date_ranges('Cakupan 2024-01-01 sampai 2024-03-31',sql)


@pytest.mark.parametrize('wrapped',[
    "WITH filtered AS ({body}) SELECT * FROM filtered",
    "WITH filtered AS (SELECT tanggal AS when_at FROM sales) SELECT * FROM filtered s WHERE {predicate}",
    "{january} UNION ALL {march}",
])
def test_reachable_cte_alias_and_union_preserve_disjoint_filters(wrapped):
    from app.services.calendar_evidence import unsupported_date_ranges
    predicate=SQL.split(' WHERE ',1)[1]
    sql=wrapped.format(body=SQL,predicate=predicate.replace('tanggal','s.when_at'),
        january="SELECT tanggal FROM sales a WHERE a.tanggal>='2024-01-01' AND a.tanggal<'2024-02-01'",
        march="SELECT tanggal FROM sales b WHERE b.tanggal>='2024-03-01' AND b.tanggal<'2024-04-01'")
    assert date(2024,1,31) in _explanation_dates({'sql':sql,'rows':[]})
    assert date(2024,3,31) in _explanation_dates({'sql':sql,'rows':[]})
    assert unsupported_date_ranges('Cakupan 2024-01-01 sampai 2024-03-31',sql)


def test_adjacent_periods_merge_without_losing_legitimate_branch_labels():
    from app.services.calendar_evidence import unsupported_date_ranges
    sql=SQL.replace('2024-03-01','2024-02-01').replace('2024-04-01','2024-03-01')
    assert date(2024,1,31) in _explanation_dates({'sql':sql,'rows':[]})
    assert not unsupported_date_ranges('Cakupan 2024-01-01 sampai 2024-02-29',sql)


def test_cross_schema_tables_and_computed_projection_are_not_the_same_date_source():
    sql="WITH mixed AS (SELECT tanggal+INTERVAL '1 day' AS d FROM reporting.sales) SELECT COUNT(*) FROM mixed WHERE d='2024-06-01'"
    assert not _explanation_dates({'sql':sql,'rows':[]})
    sql="SELECT tanggal FROM a.sales WHERE tanggal='2024-01-01' UNION ALL SELECT tanggal FROM b.sales WHERE tanggal='2024-03-01'"
    # Same table/column labels in different schemas do not establish identity.
    assert not _explanation_dates({'sql':sql,'rows':[]})


def test_intersect_and_except_do_not_treat_excluded_dates_as_positive_alternatives():
    broad="SELECT tanggal FROM sales WHERE tanggal>='2024-01-01' AND tanggal<'2024-04-01'"
    narrow="SELECT tanggal FROM sales WHERE tanggal>='2024-03-01' AND tanggal<'2024-04-01'"
    dates=_explanation_dates({'sql':broad+' INTERSECT '+narrow,'rows':[]})
    assert date(2024,3,1) in dates and date(2024,1,1) not in dates
    excluded="SELECT tanggal FROM sales WHERE tanggal='2025-07-17'"
    assert date(2025,7,17) not in _explanation_dates({'sql':broad+' EXCEPT '+excluded,'rows':[]})


@pytest.mark.parametrize('operator',['AND','OR'])
@pytest.mark.parametrize('left',[
    ("tanggal>='2024-01-01' AND tanggal<'2024-02-01'",range(1,32)),
    ("tanggal IN ('2024-01-01','2024-01-03')",[1,3]),
    ("tanggal BETWEEN '2024-01-03' AND '2024-01-06'",range(3,7)),
])
def test_boolean_calendar_set_laws_and_predicate_order(operator,left):
    from app.services.calendar_evidence import sql_calendar_constraints
    right="'2024-01-04' <= tanggal AND '2024-01-09' > tanggal"
    actual=[]
    for predicate in (f'({left[0]}) {operator} ({right})',f'({right}) {operator} ({left[0]})'):
        constraints=sql_calendar_constraints('SELECT COUNT(*) FROM sales WHERE '+predicate)
        actual.append({day for day in range(1,32) if any(
            (lo is None or lo<=date(2024,1,day).toordinal()) and (hi is None or date(2024,1,day).toordinal()<hi)
            for value in constraints for lo,hi in value.intervals)})
    expected=set(left[1])&set(range(4,9)) if operator=='AND' else set(left[1])|set(range(4,9))
    assert actual==[expected,expected]

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
