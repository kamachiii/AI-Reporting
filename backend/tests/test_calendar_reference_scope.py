"""Repeated diagnostic calendar references cannot erase the requested scope."""
import copy
import json
from pathlib import Path

import pytest

from app.routers.chat import _mask_sql_if_needed
from app.services.request_semantics import explicit_date_range, explicit_month_ranges
from app.services.vanna_context import request_context


RANGES = [{'start': '2024-01-01', 'end_exclusive': '2024-02-01'},
          {'start': '2024-03-01', 'end_exclusive': '2024-04-01'}]

_FIXTURE = Path(__file__).parent / 'fixtures/calendar-reference-13538.json'
if not _FIXTURE.exists():
    pytest.skip(f'fixture audit {_FIXTURE.name} tidak tersedia (gitignored)',
                allow_module_level=True)


def fixture():
    return json.loads(_FIXTURE.read_text(encoding='utf8'))


@pytest.mark.parametrize('tail', [
    'Periksa juga mengapa Januari tidak muncul.', 'Jelaskan kenapa Maret kosong.',
    'Kenapa Januari 2024 tidak ada?', 'Cek penyebab Januari 2024 tidak muncul.',
    'Jelaskan alasan 15 Januari 2024 bernilai nol.', 'Mengapa 2024-01-15 tidak ada?',
    'Kenapa hanya Januari kosong?', 'Kenapa Januari kosong? Ubah rincian per model.',
    'Kenapa Januari kosong? Ubah rincian per bulan.', 'Kenapa Januari kosong? Tambahkan total faktur.',
])
def test_diagnostic_reference_does_not_erase_disjoint_selection(tail):
    q = 'Penjualan hanya Januari dan Maret 2024 per bulan. ' + tail
    assert explicit_month_ranges(q) == RANGES
    assert request_context(q, q)['domains']['penjualan']['date_ranges'] == RANGES


@pytest.mark.parametrize('q,expected', [
    ('Penjualan Januari 2024. Kenapa Januari kosong?', {'start': '2024-01-01', 'end_exclusive': '2024-02-01'}),
    ('Penjualan April sampai Juni 2024. Mengapa Mei kosong?', {'start': '2024-04-01', 'end_exclusive': '2024-07-01'}),
    ('Penjualan 14 Februari 2024 sampai 2 Maret 2024. Mengapa 29 Februari 2024 kosong?',
     {'start': '2024-02-14', 'end_exclusive': '2024-03-03'}),
])
def test_single_month_and_continuous_selection_retain_exact_bounds(q, expected):
    assert explicit_date_range(q) == expected


@pytest.mark.parametrize('tail', [
    'Kenapa Februari kosong?', 'Kenapa Januari 2025 kosong?',
    'Kenapa 2024-02-15 tidak ada?', 'Kenapa 30 Februari 2024 tidak ada?',
    'Kenapa Januari kosong? Tambahkan Februari 2024.',
    'Kenapa hanya Januari sampai Juni 2024?', 'Kenapa Januari kosong? Ubah ke seluruh 2024.',
    'Kenapa Januari 1999 kosong?', 'Kenapa Januari 22024 kosong?',
    'Kenapa 1999-01-15 tidak ada?', 'Kenapa tahun 1999 kosong?',
])
def test_uncovered_or_new_calendar_is_not_silently_discarded(tail):
    q = 'Penjualan Januari dan Maret 2024. ' + tail
    assert explicit_month_ranges(q) is None


def test_reference_without_explicit_year_does_not_invent_current_year():
    q = 'Penjualan Januari dan Maret. Kenapa Januari kosong?'
    assert explicit_month_ranges(q) is None and explicit_date_range(q) is None


def test_owned_raw_fixture_reproduces_real_coarse_contract_without_mutation():
    raw = fixture()
    before = copy.deepcopy(raw)
    assert not raw['request_context']['domains']['penjualan'].get('date_ranges')
    public = _mask_sql_if_needed(raw, {'role': 'user'})
    assert public['result_metadata']['scope']['date_ranges'] == RANGES
    assert public['rows'] == [[2024, 3, 1, 7]]
    assert 'request_context' not in public and raw == before


def test_explicit_native_year_reset_is_not_undone_by_old_question():
    raw = fixture()
    raw['request_context']['domains']['penjualan']['period_origin'] = 'native_declaration'
    scope = _mask_sql_if_needed(raw, {'role': 'user'})['result_metadata']['scope']
    assert scope['periods'] == ['2024'] and not scope.get('date_ranges')


def test_explicit_all_periods_does_not_resurrect_old_months():
    raw = fixture()
    raw['request_context']['domains']['penjualan'].update(periods=[], all_periods=True)
    scope = _mask_sql_if_needed(raw, {'role': 'user'})['result_metadata']['scope']
    assert scope['all_periods'] and scope['periods'] == [] and not scope.get('date_ranges')


def test_legacy_sql_that_does_not_prove_calendar_is_not_labeled_exact_months():
    raw = fixture()
    raw['sql'] = "SELECT COUNT(*) AS jumlah_unit FROM untt_penjualan WHERE tanggal >= '2024-01-01' AND tanggal < '2025-01-01'"
    scope = _mask_sql_if_needed(raw, {'role': 'user'})['result_metadata']['scope']
    assert not scope.get('date_ranges')
    assert scope.get('calendar_precision') == 'unavailable'


@pytest.mark.parametrize('engine', ['postgresql', 'mysql', 'mariadb', 'sqlserver', 'clickhouse'])
def test_history_and_private_evidence_keep_native_dialect_and_exact_ranges(engine):
    from app.services.previous_result_context import previous_result_context
    raw=fixture()
    raw['database_source']={'db_engine':engine,'database':'fixture','schemas':['dbo' if engine=='sqlserver' else 'fixture' if engine in {'mysql','mariadb','clickhouse'} else 'public']}
    quote=lambda name: '['+name+']' if engine=='sqlserver' else '`'+name+'`' if engine in {'mysql','mariadb','clickhouse'} else '"'+name+'"'
    source=quote('untt_penjualan');column=quote('tanggal')
    raw['sql']=f"SELECT COUNT(*) AS jumlah_unit FROM {source} WHERE (({column} >= '2024-01-01' AND {column} < '2024-02-01') OR ({column} >= '2024-03-01' AND {column} < '2024-04-01'))"
    raw.update(columns=['jumlah_unit'],rows=[[1]])
    before=copy.deepcopy(raw)
    public=_mask_sql_if_needed(raw,{'role':'user'})
    evidence=previous_result_context(raw)
    assert public['result_metadata']['scope']['date_ranges']==RANGES
    assert evidence['tabs'][0]['scope_metadata']['date_ranges']==RANGES
    assert raw==before


def test_missing_request_context_recovers_calendar_without_inventing_physical_sources():
    raw=fixture();raw.pop('request_context')
    public=_mask_sql_if_needed(raw,{'role':'user'})
    assert public['result_metadata']['scope']['date_ranges']==RANGES
    from app.services.public_result_scope import result_request_context
    spec=result_request_context(raw)
    assert not any(field in str(spec) for field in ['amount_source','date_source','metric_sources','fact_source'])


def test_different_declared_year_or_exact_range_keeps_latest_choice():
    raw=fixture();domain=raw['request_context']['domains']['penjualan']
    domain['periods']=['2025']
    public=_mask_sql_if_needed(raw,{'role':'user'})
    assert public['result_metadata']['scope']['periods']==['2025']
    assert not public['result_metadata']['scope'].get('date_ranges')
    domain.update(periods=['2024'],date_range={'start':'2024-04-01','end_exclusive':'2024-07-01'})
    assert _mask_sql_if_needed(raw,{'role':'user'})['result_metadata']['scope']['date_range']==domain['date_range']


def test_multi_domain_parent_does_not_donate_other_domain_years_to_tab():
    parent={'request_context':request_context('Penjualan Januari dan Maret 2024, pembelian seluruh periode',
                                            'Penjualan Januari dan Maret 2024, pembelian seluruh periode')}
    sales=fixture();sales.pop('request_context');sales.update(id='sub_mobil')
    purchase={'id':'sub_pembelian','sql':'SELECT COUNT(*) AS jumlah FROM untt_pembelian',
              'columns':['jumlah'],'rows':[[0]],'row_count':1}
    parent['tabs']=[sales,purchase]
    public=_mask_sql_if_needed(parent,{'role':'user'})
    assert public['tabs'][0]['result_metadata']['scope']['date_ranges']==RANGES
    assert public['tabs'][1]['result_metadata']['scope']['all_periods']
    assert public['tabs'][1]['result_metadata']['scope']['periods']==[]


def test_unknown_precision_stays_unknown_through_explanation_refresh():
    from app.services.previous_result_context import previous_result_context
    raw=fixture();raw['sql']="SELECT COUNT(*) AS jumlah_unit FROM untt_penjualan WHERE tanggal >= '2024-01-01' AND tanggal < '2025-01-01'"
    evidence=previous_result_context(raw)
    explanation={'result_context':evidence}
    public=_mask_sql_if_needed(explanation,{'role':'user'})
    assert public['result_metadata']['scope'].get('calendar_precision')=='unavailable'


def test_old_explanation_with_coarse_saved_scope_recovers_disjoint_sql_evidence():
    raw=fixture()
    tab={'scope':raw['query_context'],'sql':raw['sql'],
         'scope_metadata':{'domain':'penjualan','periods':['2024'],'all_periods':False,'source':'request'}}
    answer={'result_context':{'tabs':[tab]},'database_source':raw['database_source']}
    scope=_mask_sql_if_needed(answer,{'role':'user'})['result_metadata']['scope']
    assert scope['date_ranges']==RANGES


def test_native_active_calendar_is_restored_from_the_same_owned_result_only():
    from app.services.public_result_scope import restore_active_calendar
    from app.services.previous_result_context import previous_result_context
    raw=fixture();active=raw['request_context'];before=copy.deepcopy(active)
    evidence=previous_result_context(raw)
    fixed=restore_active_calendar(active,evidence)
    assert fixed['domains']['penjualan']['date_ranges']==RANGES
    assert active==before
    for field in ['fact_source','date_source','amount_source','metric_sources','source_origin']:
        assert fixed['domains']['penjualan'][field]==active['domains']['penjualan'][field]
    newer=copy.deepcopy(active);newer['resolved_question']='Penjualan seluruh tahun 2025'
    assert restore_active_calendar(newer,evidence)==newer
    assert restore_active_calendar(active,evidence,pending=True)==active


@pytest.mark.parametrize('predicate', [
    'EXTRACT(YEAR FROM tanggal)=2024 AND EXTRACT(MONTH FROM tanggal) IN (1,3)',
    '(EXTRACT(YEAR FROM tanggal)=2024 AND EXTRACT(MONTH FROM tanggal)=1) OR (EXTRACT(YEAR FROM tanggal)=2024 AND EXTRACT(MONTH FROM tanggal)=3)',
])
def test_equivalent_year_month_sql_can_prove_legacy_disjoint_months(predicate):
    raw=fixture();raw['sql']='SELECT COUNT(*) AS jumlah_unit FROM untt_penjualan WHERE '+predicate
    assert _mask_sql_if_needed(raw,{'role':'user'})['result_metadata']['scope']['date_ranges']==RANGES


def test_adjacent_month_sql_union_is_equal_without_erasing_requested_groups():
    raw=fixture();domain=raw['request_context']['domains']['penjualan']
    domain['filters_text']='Penjualan Januari dan Februari 2024. Kenapa Januari kosong?'
    raw['sql']="SELECT COUNT(*) AS jumlah_unit FROM untt_penjualan WHERE tanggal >= '2024-01-01' AND tanggal < '2024-03-01'"
    scope=_mask_sql_if_needed(raw,{'role':'user'})['result_metadata']['scope']
    assert scope['date_ranges']==[RANGES[0],{'start':'2024-02-01','end_exclusive':'2024-03-01'}]


@pytest.mark.parametrize('engine,year,month', [
    ('postgresql','EXTRACT(YEAR FROM tanggal)','EXTRACT(MONTH FROM tanggal)'),
    ('mysql','YEAR(tanggal)','MONTH(tanggal)'),('mariadb','YEAR(tanggal)','MONTH(tanggal)'),
    ('sqlserver','DATEPART(year,tanggal)','DATEPART(month,tanggal)'),
    ('clickhouse','toYear(tanggal)','toMonth(tanggal)'),
])
def test_native_year_month_predicates_prove_the_same_calendar(engine, year, month):
    raw=fixture();raw['database_source']={'db_engine':engine,'database':'fixture','schemas':['dbo' if engine=='sqlserver' else 'public' if engine=='postgresql' else 'fixture']}
    raw['sql']=f'SELECT COUNT(*) AS jumlah_unit FROM untt_penjualan WHERE {year}=2024 AND {month} IN (1,3)'
    assert _mask_sql_if_needed(raw,{'role':'user'})['result_metadata']['scope']['date_ranges']==RANGES


def test_existing_optional_public_calendar_is_preserved_without_source_invention():
    raw=fixture();raw.pop('request_context')
    bounds={'start':'2024-02-14','end_exclusive':'2024-03-03'}
    raw['result_metadata']={'scope':{'domain':'penjualan','periods':['2024'],'date_range':bounds}}
    raw['sql']='SELECT COUNT(*) AS jumlah_unit FROM untt_penjualan'
    assert _mask_sql_if_needed(raw,{'role':'user'})['result_metadata']['scope']['date_range']==bounds


def test_missing_legacy_context_does_not_require_well_formed_optional_result_metadata():
    for metadata in ['legacy', [], 7, None]:
        raw=fixture();raw.pop('request_context');raw['result_metadata']=metadata
        assert _mask_sql_if_needed(raw,{'role':'user'})['result_metadata']['scope']['date_ranges']==RANGES


def test_native_cache_with_missing_scope_metadata_uses_owned_sql_proof():
    from app.services.public_result_scope import restore_active_calendar
    raw=fixture()
    evidence={'query_id':raw['query_id'],'question':raw['query_context'],
              'tabs':[{'sql':raw['sql'],'scope_metadata':'legacy'}]}
    assert restore_active_calendar(raw['request_context'],evidence)['domains']['penjualan']['date_ranges']==RANGES


@pytest.mark.parametrize('predicate', [
    'EXTRACT(YEAR FROM tanggal)=2024 AND (EXTRACT(MONTH FROM tanggal) IN (1,3) OR batal=FALSE)',
    'EXTRACT(YEAR FROM tanggal)=2024 AND NOT EXTRACT(MONTH FROM tanggal) IN (1,3)',
    'EXTRACT(YEAR FROM tanggal)=2024 AND EXTRACT(MONTH FROM other_date) IN (1,3)',
    'EXTRACT(MONTH FROM tanggal) IN (1,3)',
])
def test_unproven_month_constraints_do_not_receive_exact_calendar_metadata(predicate):
    raw=fixture();raw['sql']='SELECT COUNT(*) AS jumlah_unit FROM untt_penjualan WHERE '+predicate
    scope=_mask_sql_if_needed(raw,{'role':'user'})['result_metadata']['scope']
    assert not scope.get('date_ranges') and scope.get('calendar_precision')=='unavailable'
