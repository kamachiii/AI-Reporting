"""Reopening a public template snapshot must not reinterpret a SQL marker."""
from copy import deepcopy

import pytest

from app.routers.chat import SQL_DISEMBUNYIKAN, _mask_sql_if_needed


@pytest.fixture
def hidden_sql(monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, 'sql_visible_roles', 'admin')


def snapshot(engine):
    schema = 'public' if engine == 'postgresql' else 'dbo' if engine == 'sqlserver' else 'fixture'
    sql = (f'SELECT nama AS model, COUNT(*) AS jumlah_unit, AVG(hjakhir) AS mean '
           f'FROM {schema}.untt_penjualan WHERE tanggal >= \'2024-01-01\' '
           "AND tanggal < '2024-02-01' GROUP BY nama")
    return {'sql': sql, 'columns': ['model', 'jumlah_unit', 'mean'],
            'rows': [['HR-V 1.5', 1, 7]], 'row_count': 1,
            'question': 'Penjualan Januari 2024 per model, jumlah unit dan rata-rata harga.',
            'query_id': 19,
            'database_source': {'db_engine': engine, 'database': 'fixture', 'schemas': [schema]}}


@pytest.mark.parametrize('engine', ['postgresql', 'mysql', 'mariadb', 'sqlserver', 'clickhouse'])
def test_public_template_snapshot_keeps_count_average_and_period_when_reopened(engine, hidden_sql):
    original = snapshot(engine)
    first = _mask_sql_if_needed(original, {'role': 'user'})
    assert first['sql'] == SQL_DISEMBUNYIKAN
    assert first['column_metadata']['jumlah_unit']['aggregation'] == 'count'
    assert first['column_metadata']['mean']['aggregation'] == 'avg'
    assert first['column_metadata']['mean']['additive'] is False
    for _ in range(2):
        reopened = _mask_sql_if_needed(deepcopy(first), {'role': 'user'})
        assert reopened['column_metadata'] == first['column_metadata']
        assert reopened['result_metadata'] == first['result_metadata']
        assert reopened['rows'] == first['rows']
        assert reopened['sql'] == SQL_DISEMBUNYIKAN
        assert 'request_context' not in reopened and 'result_context' not in reopened
    assert original['sql'] != SQL_DISEMBUNYIKAN


def test_fanout_template_snapshot_preserves_each_domain_metadata(hidden_sql):
    sales = snapshot('postgresql')
    service = {'id': 'sub_servis', 'sql': "SELECT COUNT(*) AS jumlah_wo FROM srvt_wo WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01'",
               'columns': ['jumlah_wo'], 'rows': [[9]], 'row_count': 1}
    sales['id'] = 'sub_mobil'
    first = _mask_sql_if_needed({'tabs': [sales, service], 'is_partial': True}, {'role': 'user'})
    second = _mask_sql_if_needed(first, {'role': 'user'})
    assert [t['column_metadata'] for t in second['tabs']] == [t['column_metadata'] for t in first['tabs']]
    assert [t['result_metadata'] for t in second['tabs']] == [t['result_metadata'] for t in first['tabs']]
    assert second['is_partial'] is True


@pytest.mark.parametrize('sql', [SQL_DISEMBUNYIKAN, '  '+SQL_DISEMBUNYIKAN+'\n', '', None])
def test_legacy_snapshot_without_original_sql_does_not_invent_source_metadata(sql, hidden_sql):
    body = {'sql': sql, 'columns': ['mean'], 'rows': [[7]], 'row_count': 1}
    public = _mask_sql_if_needed(body, {'role': 'user'})
    assert 'column_metadata' not in public
    assert 'result_metadata' not in public
    assert public['rows'] == [[7]]


def test_visible_original_sql_still_rebuilds_verified_presentation_metadata(hidden_sql):
    body = snapshot('sqlserver')
    body['column_metadata'] = {'mean': {'aggregation': 'sum', 'additive': True}}
    public = _mask_sql_if_needed(body, {'role': 'admin'})
    assert public['column_metadata']['mean']['aggregation'] == 'avg'
    assert public['column_metadata']['mean']['additive'] is False
    assert public['sql'] == body['sql']


@pytest.mark.parametrize('engine', ['postgresql', 'mysql', 'mariadb', 'sqlserver', 'clickhouse'])
def test_template_history_endpoint_preserves_already_public_snapshot(engine, hidden_sql):
    from unittest.mock import AsyncMock, patch
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.security import require_user_role
    answer = _mask_sql_if_needed(snapshot(engine), {'role': 'user'})
    row = {'id': 44, 'user_id': 17, 'branch_code': 'FIX_CH', 'name': 'Saved',
           'items': [{'question': 'Saved', 'status': 'completed', 'answer': answer}]}
    pool = type('Pool', (), {'fetchrow': AsyncMock(return_value=row)})()
    app.dependency_overrides[require_user_role] = lambda: {'user_id': 17, 'role': 'user', 'allowed_branches': ['FIX_CH']}
    try:
        with patch('app.routers.chat_templates.get_core_pool', AsyncMock(return_value=pool)):
            response = TestClient(app).get('/chat/template-runs/44')
        assert response.status_code == 200
        reopened = response.json()['items'][0]['answer']
        assert reopened['column_metadata'] == answer['column_metadata']
        assert reopened['result_metadata'] == answer['result_metadata']
        assert reopened['rows'] == answer['rows']
        assert pool.fetchrow.call_args.args[1:] == (44, 17)
    finally:
        app.dependency_overrides.pop(require_user_role, None)


def test_real_sql_with_leading_comment_still_rebuilds_metadata(hidden_sql):
    body = snapshot('postgresql')
    body['sql'] = '-- report note\n' + body['sql']
    public = _mask_sql_if_needed(body, {'role': 'user'})
    assert public['column_metadata']['mean']['aggregation'] == 'avg'
