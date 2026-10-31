"""Excel must export the exact owned persisted answer, never client fallback."""
import copy
import io
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import openpyxl
import pytest
from fastapi.testclient import TestClient

import app.routers.chat as router
from app.core.security import require_user_role
from app.main import app


SQL = 'SELECT tahun, bulan, jumlah_unit, omzet FROM laporan'


@pytest.fixture
def export_case(monkeypatch):
    answer = {'query_id': 91, 'conversation_id': 7, 'question': 'Penjualan Maret 2024',
              'sql': SQL, 'columns': ['tahun', 'bulan', 'jumlah_unit', 'omzet'],
              'rows': [[2024, 3, 1, 7]], 'row_count': 1,
              'column_metadata': {'omzet': {'kind': 'currency'}}}
    state = SimpleNamespace(answer=answer, audit={'generated_sql': SQL, 'ai_json_filter': {},
                                                  'prompt_text': answer['question']},
                            candidates=None, calls=[])

    class Core:
        async def fetchrow(self, sql, *args):
            state.calls.append((sql, args))
            assert 'user_id' in sql and 'branch_code' in sql
            assert args[:3] == (91, 99, 'TST_01')
            return state.audit

        async def fetch(self, sql, *args):
            state.calls.append((sql, args))
            assert 'JOIN conversations' in sql and 'c.user_id' in sql and 'c.branch_code' in sql
            assert 99 in args and 'TST_01' in args
            if state.candidates is not None:
                return state.candidates
            return [{'id': 80, 'conversation_id': 7, 'content': json.dumps(state.answer)}]

    monkeypatch.setattr(router, 'get_core_pool', AsyncMock(return_value=Core()))
    # Any tenant access or re-execution would make the exported evidence drift.
    tenant = AsyncMock(side_effect=RuntimeError('PRIVATE_TENANT_NOT_AVAILABLE'))
    monkeypatch.setattr(router, '_konteks_ekspor', tenant)
    monkeypatch.setattr(router, 'verify_and_execute', tenant)
    state.tenant = tenant
    previous = dict(router._chat_calls)
    router._chat_calls.clear()
    app.dependency_overrides[require_user_role] = lambda: {
        'user_id': 99, 'username': 'tester01', 'role': 'user', 'allowed_branches': ['TST_01']}
    state.client = TestClient(app, raise_server_exceptions=False)
    yield state
    app.dependency_overrides.clear()
    router._chat_calls.clear()
    router._chat_calls.update(previous)


def request(state, **changes):
    payload = {'branch_code': 'TST_01', 'query_id': 91, 'question': 'CLIENT_WRONG_PERIOD',
               'columns': ['tahun', 'bulan', 'jumlah_unit', 'omzet'], 'rows': [[2024, 3, 99, 999]]}
    return state.client.post('/chat/export-excel', json={**payload, **changes})


def workbook(response):
    assert response.status_code == 200, response.text
    return openpyxl.load_workbook(io.BytesIO(response.content))


def test_export_uses_snapshot_without_sql_or_client_fallback(export_case):
    state = export_case
    response = request(state)
    ws = workbook(response).active
    assert [ws.cell(6, c).value for c in range(1, 5)] == [2024, 'Maret 2024', 1, 7]
    assert 'CLIENT_WRONG_PERIOD' not in str(list(ws.values))
    assert 'Hasil tersimpan' in ws['A3'].value and 'Log #91' in ws['A3'].value
    assert 'Penjualan_Maret_2024' in response.headers['content-disposition']
    state.tenant.assert_not_awaited()


def test_followup_export_keeps_original_prompt_and_resolved_calendar_context(export_case):
    state=export_case
    state.answer.update(question='per model',query_context='Penjualan hanya Januari dan Maret 2024; rincian per model')
    sheet=workbook(request(state)).active
    assert sheet['A2'].value.startswith('Kueri: per model')
    assert 'Januari dan Maret 2024' in sheet['A2'].value
    assert sheet['C6'].value==1 and sheet['D6'].value==7


@pytest.mark.parametrize('scope,label', [
    ({'start':'2024-01-01','end_exclusive':'2024-04-01','grain':'month'},
     '2024-01-01 sampai 2024-03-31 · Bulanan'),
    ({'start':'2024-02-29','end_exclusive':'2024-03-01','grain':'day'},
     '2024-02-29 sampai 2024-02-29 · Harian'),
    ({'grain':'year'},'Periode sesuai pertanyaan · Tahunan'),
])
def test_template_export_preserves_confirmed_form_scope_from_owned_snapshot(export_case,scope,label):
    state=export_case
    state.answer.update(question='Penjualan per model',query_context='Penjualan per model',
                        request_context={'version':2,'template_scope':scope})
    sheet=workbook(request(state,report_scope='CLIENT_WRONG_SCOPE')).active
    assert f'Cakupan form tersimpan: {label}' in sheet['A2'].value
    assert 'CLIENT_WRONG_SCOPE' not in sheet['A2'].value
    assert sheet['C6'].value==1 and sheet['D6'].value==7
    state.tenant.assert_not_awaited()


@pytest.mark.parametrize('context', [None,{},'legacy',{'template_scope':None},
    {'template_scope':{'grain':'question'}},{'template_scope':{'start':'bad','end_exclusive':'2024-03-01'}}])
def test_old_template_without_reliable_form_scope_does_not_invent_one(export_case,context):
    export_case.answer['request_context']=context
    sheet=workbook(request(export_case,report_scope='CLIENT_WRONG_SCOPE')).active
    assert 'Cakupan form tersimpan:' not in sheet['A2'].value
    assert 'CLIENT_WRONG_SCOPE' not in sheet['A2'].value


@pytest.mark.parametrize('rows', [[], [[2024, 3, 0, 0]], [[2024, 3, None, None]],
                                  [[2024, 3, '9007199254740993', '123456789012345.6789']]])
def test_empty_null_zero_and_exact_precision_preserved(export_case, rows):
    state = export_case
    state.answer.update(rows=rows, row_count=len(rows))
    ws = workbook(request(state)).active
    if rows:
        assert [ws.cell(6, c).value for c in (3, 4)] == rows[0][2:]
    else:
        assert ws['C6'].value != 99 and ws['D6'].value != 999


@pytest.mark.parametrize('marker', ['partial', 'truncated', 'incomplete'])
def test_scope_notices_come_from_server(export_case, marker):
    state = export_case
    if marker == 'partial':
        state.answer.update(is_partial=True, partial_reason='Hasil utama tersedia; servis belum selesai.')
    elif marker == 'truncated':
        state.answer['truncated'] = True
    else:
        state.audit['ai_json_filter'] = {'answer_completion': {
            'origin': 'current_request', 'data_available': True, 'answer_complete': False,
            'narrative_complete': False, 'reason': 'provider_failure_after_sql', 'cleanup_completed': True}}
    ws = workbook(request(state, report_notice='CLIENT_NOTICE')).active
    assert ws['A4'].value and 'CLIENT_NOTICE' not in ws['A4'].value
    assert not ws._charts


@pytest.mark.parametrize('audit', [None, {}])
def test_unowned_or_missing_query_cannot_export_client_rows(export_case, audit):
    export_case.audit = audit
    response = request(export_case)
    assert response.status_code == 404
    assert not response.content.startswith(b'PK')


@pytest.mark.parametrize('candidate', [None, 'not JSON', {'query_id': 92},
    {'query_id': True}, {'query_id': 91, 'rows': [[9]], 'columns': []},
    {'query_id': 91, 'rows': [[9, 8]], 'columns': ['a']},
    {'query_id': 91, 'rows': [{'a': 9}], 'columns': ['a', 'b']},
    {'query_id': 91, 'rows': [], 'columns': ['a', 'a']}])
def test_legacy_missing_or_invalid_snapshot_fails_closed(export_case, candidate):
    state = export_case
    state.candidates = [] if candidate is None else [{'id': 80, 'conversation_id': 7,
        'content': candidate if isinstance(candidate, str) else json.dumps(candidate)}]
    response = request(state)
    assert response.status_code == 409
    assert 'PRIVATE_' not in response.text
    state.tenant.assert_not_awaited()


def test_nested_reference_is_not_a_snapshot_match(export_case):
    state = export_case
    other = {**state.answer, 'query_id': 92, 'result_context': {'query_id': 91}}
    state.candidates = [{'id': 81, 'conversation_id': 7, 'content': json.dumps(other)},
                        {'id': 80, 'conversation_id': 7, 'content': json.dumps(state.answer)}]
    assert workbook(request(state)).active['C6'].value == 1


def test_historical_source_revision_does_not_reexecute(export_case):
    export_case.answer['database_source'] = {'db_engine': 'clickhouse', 'revision': 1, 'fingerprint': 'old'}
    export_case.audit['ai_json_filter'] = {'database_source': export_case.answer['database_source']}
    assert workbook(request(export_case)).active['C6'].value == 1
    export_case.tenant.assert_not_awaited()


@pytest.mark.parametrize('sql', ['DROP TABLE laporan', 'SELECT * FROM secret', 'SELECT 9',
                                 SQL + '; SELECT 99'])
def test_unknown_sql_reference_is_rejected_without_tenant_access(export_case, sql):
    response = request(export_case, sql=sql)
    assert response.status_code == 422
    assert not response.content.startswith(b'PK')
    export_case.tenant.assert_not_awaited()


def test_owned_sql_reference_is_optional_and_never_executed(export_case):
    assert workbook(request(export_case, sql=SQL)).active['C6'].value == 1
    export_case.tenant.assert_not_awaited()


def multitab(state):
    sales = {**copy.deepcopy(state.answer), 'id': 'sales', 'title': 'Penjualan 2024'}
    service = {'id': 'service', 'title': 'Servis 2024', 'sql': 'SELECT jumlah_wo FROM servis',
               'columns': ['jumlah_wo'], 'rows': [[0]], 'row_count': 1}
    state.answer.update(is_multi_tab=True, tabs=[sales, service])
    state.audit['ai_json_filter'] = {'tabs_sql': {t['id']: t['sql'] for t in state.answer['tabs']}}


@pytest.mark.parametrize('child_scope,expected', [
    ('missing','2024-01-01 sampai 2024-03-31 · Bulanan'),
    (None,None),
    ({'start':'2025-01-01','end_exclusive':'2026-01-01','grain':'year'},
     '2025-01-01 sampai 2025-12-31 · Tahunan'),
])
def test_template_form_scope_keeps_tab_override_or_explicit_absence(export_case,child_scope,expected):
    state=export_case
    state.answer['request_context']={'template_scope':{'start':'2024-01-01','end_exclusive':'2024-04-01','grain':'month'}}
    multitab(state)
    if child_scope!='missing':state.answer['tabs'][1]['request_context']={'template_scope':child_scope}
    book=workbook(request(state))
    assert '2024-01-01 sampai 2024-03-31' in book.worksheets[0]['A2'].value
    header=book.worksheets[1]['A2'].value
    if expected:assert f'Cakupan form tersimpan: {expected}' in header
    else:assert 'Cakupan form tersimpan:' not in header


def test_all_tabs_ignore_client_names_rows_columns_and_order(export_case):
    state = export_case
    multitab(state)
    ws = workbook(request(state, tabs=[{'id': 'service', 'tab_name': 'CLIENT_TAB', 'rows': [[999]]},
                                       {'id': 'sales', 'rows': [[99]]}]))
    assert ws.sheetnames == ['Servis 2024', 'Penjualan 2024']
    assert ws.worksheets[0]['A6'].value == 0 and ws.worksheets[1]['C6'].value == 1


def test_selected_tab_not_default_sql(export_case):
    multitab(export_case)
    ws = workbook(request(export_case, tab_id='service')).active
    assert ws['A6'].value == 0 and ws['A5'].value == 'Jumlah Wo'
    assert '1 dari 2' in ws['A4'].value


def test_selected_tab_keeps_its_truncation_and_parent_partial_notice(export_case):
    multitab(export_case)
    export_case.answer.update(is_partial=True, tab_gagal=[{'id': 'parts', 'title': 'Sparepart'}])
    export_case.answer['tabs'][1]['truncated'] = True
    ws = workbook(request(export_case, tab_id='service')).active
    assert all(text in ws['A4'].value for text in ['parsial', 'Sparepart', 'terpotong', '1 dari 2'])
    assert ws['A6'].value == 0


def test_known_more_rows_are_not_reported_as_complete(export_case):
    export_case.answer['total_full_count'] = 100
    assert 'terpotong' in workbook(request(export_case)).active['A4'].value


def test_duplicate_tab_labels_require_stable_id(export_case):
    multitab(export_case)
    export_case.answer['tabs'][1]['title'] = 'Penjualan 2024'
    assert request(export_case, tab_name='Penjualan 2024').status_code == 422
    assert workbook(request(export_case, tab_id='service')).active['A6'].value == 0


@pytest.mark.parametrize('value', [0, -1])
def test_invalid_query_id_is_not_data_only_mode(export_case, value):
    assert request(export_case, query_id=value).status_code == 422


def test_lookup_pages_past_nested_references_without_history_window(monkeypatch):
    from app.services.export_snapshot import load_owned_answer
    import asyncio
    audit = {'generated_sql': SQL, 'ai_json_filter': {}}
    nested = [{'id': 200-i, 'conversation_id': 7,
               'content': json.dumps({'query_id': 1000+i, 'result_context': {'query_id': 91}})} for i in range(100)]
    core = SimpleNamespace(fetchrow=AsyncMock(return_value=audit), fetch=AsyncMock(side_effect=[nested,
        [{'id': 80, 'conversation_id': 7, 'content': json.dumps({'query_id': 91})}]]))
    _, answer = asyncio.run(load_owned_answer(core, 91, 99, 'TST_01'))
    assert answer['query_id'] == 91
    assert core.fetch.await_count == 2
    assert core.fetch.await_args_list[1].args[-2] == 101


def test_conversation_hint_stays_owned_and_does_not_change_query_identity():
    from app.services.export_snapshot import load_owned_answer
    import asyncio
    core = SimpleNamespace(fetchrow=AsyncMock(return_value={'generated_sql': SQL}), fetch=AsyncMock(return_value=[
        {'id': 80, 'conversation_id': 7, 'content': json.dumps({'query_id': 91, 'conversation_id': 7})}]))
    asyncio.run(load_owned_answer(core, 91, 99, 'TST_01', conversation_id=7))
    sql, *args = core.fetch.await_args.args
    assert 'c.user_id=$1' in sql and 'c.branch_code=$2' in sql and 'c.id=$5' in sql
    assert 'AS MATERIALIZED' in sql and sql.index('JOIN conversations') < sql.index('content ~')
    assert args[-1] == 7 and args[:2] == [99, 'TST_01']


def test_persisted_conversation_id_mismatch_is_not_used(export_case):
    export_case.answer['conversation_id'] = 8
    assert request(export_case).status_code == 409


@pytest.mark.parametrize('selector', [{'tab_id': 'missing'}, {'tabs': [{'id': 'missing'}]},
                                    {'tabs': [{'id': 'sales'}, {'id': 'sales'}]}])
def test_unknown_or_duplicate_tab_is_not_replaced_by_another(export_case, selector):
    multitab(export_case)
    response = request(export_case, **selector)
    assert response.status_code == 422


def test_lost_branch_access_denies_owned_snapshot(export_case):
    assert request(export_case, branch_code='TST_02').status_code == 403


def test_no_query_id_does_not_attach_latest_audit(export_case):
    ws = workbook(request(export_case, query_id=None, columns=['unit'], rows=[[99]])).active
    assert ws['A6'].value == 99
    assert 'kiriman pengguna' in ws['A4'].value
    assert not export_case.calls


def test_no_query_reference_does_not_accept_sql(export_case):
    response = request(export_case, query_id=None, sql=SQL)
    assert response.status_code == 422
    assert not export_case.calls


def test_snapshot_lookup_failure_does_not_export_payload(export_case, monkeypatch):
    monkeypatch.setattr(router, 'get_core_pool', AsyncMock(side_effect=RuntimeError('PRIVATE_CORE_DOWN')))
    response = request(export_case)
    assert response.status_code == 500 and 'PRIVATE_' not in response.text
    assert not response.content.startswith(b'PK')
