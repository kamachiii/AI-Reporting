from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.security import require_admin_role, require_user_role
from app.main import app
from app.services.ai_entitlements import (
    AIEntitlementError, check_ai_entitlement, quota_window,
    raise_if_quota_exhausted, subscription_state,
)


def test_quota_window_supports_timezone_reset_and_calendar_periods():
    now = datetime(2026, 10, 29, 20, 10, tzinfo=UTC)
    start, end = quota_window(now, 'daily', time(2, 30), 'Asia/Jakarta')
    assert start == datetime(2026, 10, 29, 19, 30, tzinfo=UTC)
    assert end == datetime(2026, 10, 30, 19, 30, tzinfo=UTC)

    weekly_start, weekly_end = quota_window(now, 'weekly', time(0), 'UTC')
    assert weekly_start == datetime(2026, 10, 26, tzinfo=UTC)
    assert weekly_end == datetime(2026, 11, 2, tzinfo=UTC)

    monthly_start, monthly_end = quota_window(now, 'monthly', time(0), 'UTC')
    assert monthly_start == datetime(2026, 10, 1, tzinfo=UTC)
    assert monthly_end == datetime(2026, 11, 1, tzinfo=UTC)


def test_quota_window_uses_wall_clock_across_dst_and_manual_reset():
    now = datetime(2026, 3, 8, 16, tzinfo=UTC)
    start, end = quota_window(now, 'daily', time(0), 'America/Los_Angeles')
    assert end - start == timedelta(hours=23)

    marker = datetime(2026, 3, 8, 15, tzinfo=UTC)
    reset_start, reset_end = quota_window(now, 'daily', time(0), 'UTC', marker)
    assert reset_start == marker
    assert reset_end == datetime(2026, 3, 9, tzinfo=UTC)


def test_tenant_token_quota_blocks_when_usage_matches_quota():
    from app.services.chat_pipeline import KuotaTokenHabis

    with pytest.raises(KuotaTokenHabis) as caught:
        raise_if_quota_exhausted({'tokens_remaining': 0}, 'TST')

    assert caught.value.failure_info['code'] == 'token_quota_exhausted'
    assert caught.value.failure_info['sql_executed'] is False


def test_tenant_token_quota_allows_positive_or_unlimited_usage():
    raise_if_quota_exhausted({'tokens_remaining': 1}, 'TST')
    raise_if_quota_exhausted({'tokens_remaining': None}, 'TST')


def test_tenant_token_quota_retains_legacy_usage_key():
    from app.services.chat_pipeline import KuotaTokenHabis

    with pytest.raises(KuotaTokenHabis):
        raise_if_quota_exhausted({'remaining_tokens': 0}, 'TST')
    raise_if_quota_exhausted({'remaining_tokens': 1}, 'TST')


def test_subscription_state_boundaries_and_precedence():
    now = datetime(2026, 10, 10, tzinfo=UTC)
    ends = datetime(2026, 10, 10, tzinfo=UTC)
    assert subscription_state({'subscription_ends_at': ends}, now) == 'expired'
    assert subscription_state({'subscription_ends_at': ends, 'subscription_grace_days': 2}, now) == 'grace'
    assert subscription_state({'subscription_ends_at': ends, 'subscription_grace_days': 2}, now + timedelta(days=2)) == 'expired'
    assert subscription_state({'subscription_starts_at': now + timedelta(seconds=1)}, now) == 'scheduled'
    assert subscription_state({'subscription_suspended': True, 'subscription_starts_at': now + timedelta(days=1)}, now) == 'suspended'
    assert subscription_state({}, now) == 'active'


@pytest.mark.anyio
async def test_entitlement_rejection_has_safe_distinct_identity():
    pool = SimpleNamespace(fetchrow=AsyncMock(return_value={
        'branch_code': 'TST', 'subscription_suspended': False,
        'subscription_starts_at': None,
        'subscription_ends_at': datetime(2026, 10, 1, tzinfo=UTC),
        'subscription_grace_days': 0,
    }))
    with pytest.raises(AIEntitlementError) as caught:
        await check_ai_entitlement(pool, 'TST', datetime(2026, 10, 2, tzinfo=UTC))
    assert caught.value.failure_info['code'] == 'ai_subscription_expired'
    assert caught.value.failure_info['sql_executed'] is False


def _override_admin():
    app.dependency_overrides[require_admin_role] = lambda: {'user_id': 1, 'username': 'admin', 'role': 'admin'}


def test_admin_quota_list_returns_flattened_window_and_unknown_cost_counts(monkeypatch):
    import app.routers.admin.ai_quotas as quota_router

    row = {
        'branch_code': 'TST', 'branch_name': 'Test Branch', 'company_name': 'Test Co',
        'is_active': True, 'daily_token_quota': 1000,
        'daily_cost_quota_usd': Decimal('3.00'), 'monthly_cost_quota_usd': Decimal('12.00'),
        'quota_period': 'weekly', 'quota_reset_time': time(4, 15),
        'quota_timezone': 'Asia/Jakarta', 'quota_manual_reset_at': None,
        'subscription_starts_at': None, 'subscription_ends_at': None,
        'subscription_grace_days': 0, 'subscription_suspended': False,
    }
    stats = {
        'cycle_reported_tokens': 100, 'cycle_estimated_tokens': 25,
        'cycle_cost_usd': Decimal('1.25'), 'cycle_unknown_cost_calls': 2,
        'monthly_cost_usd': Decimal('2.50'), 'monthly_unknown_cost_calls': 3,
    }
    pool = SimpleNamespace(fetch=AsyncMock(return_value=[row]), fetchrow=AsyncMock(return_value=stats))
    _override_admin()
    try:
        monkeypatch.setattr(quota_router, 'get_core_pool', AsyncMock(return_value=pool))
        response = TestClient(app).get('/admin/ai-quotas')
        assert response.status_code == 200
        tenant = response.json()['tenants'][0]
        assert tenant['branch_code'] == 'TST'
        assert tenant['subscription_state'] == 'active'
        assert tenant['quota_period'] == 'weekly' and tenant['quota_reset_time'] == '04:15'
        assert tenant['tokens_used'] == 125 and tenant['tokens_remaining'] == 875
        assert tenant['cycle_cost_usd'] == '1.25'
        assert tenant['cycle_cost_remaining_usd'] == '1.75'
        assert tenant['monthly_cost_usd'] == '2.50'
        assert tenant['monthly_cost_remaining_usd'] == '9.50'
        assert tenant['cycle_unknown_cost_calls'] == 2
        assert tenant['monthly_unknown_cost_calls'] == 3
    finally:
        app.dependency_overrides.pop(require_admin_role, None)


def test_quota_api_validates_settings_and_audits_partial_update(mock_admin_audit_pool):
    import app.routers.admin.ai_quotas as quota_router

    _override_admin()
    pool = SimpleNamespace(fetchrow=AsyncMock(return_value={
        'branch_code': 'TST', 'subscription_starts_at': None,
        'subscription_ends_at': None,
    }), execute=AsyncMock(return_value='UPDATE 1'))
    try:
        with patch.object(quota_router, 'get_core_pool', AsyncMock(return_value=pool)):
            client = TestClient(app)
            assert client.patch('/admin/ai-quotas/TST', json={'quota_timezone': 'Not/AZone'}).status_code == 422
            assert client.patch('/admin/ai-quotas/TST', json={'quota_period': None}).status_code == 422
            assert client.patch('/admin/ai-quotas/TST', json={'quota_reset_time': '04:15:30'}).status_code == 422
            assert client.patch('/admin/ai-quotas/TST', json={'subscription_grace_days': 31}).status_code == 422
            assert client.patch('/admin/ai-quotas/TST', json={'monthly_cost_quota_usd': '0'}).status_code == 422
            assert client.patch('/admin/ai-quotas/TST', json={
                'subscription_starts_at': '2026-11-10T00:00:00Z',
                'subscription_ends_at': '2026-11-01T00:00:00Z',
            }).status_code == 422
            response = client.patch('/admin/ai-quotas/TST', json={
                'quota_period': 'weekly', 'quota_reset_time': '04:15',
                'quota_timezone': 'Asia/Jakarta', 'subscription_grace_days': 7,
            })
        assert response.status_code == 200
        sql = pool.execute.call_args.args[0]
        assert 'quota_period=$1' in sql and 'subscription_grace_days=$4' in sql
        assert 'daily_token_quota=' not in sql
        mock_admin_audit_pool.execute.assert_awaited()
    finally:
        app.dependency_overrides.pop(require_admin_role, None)


def test_quota_update_accepts_postgresql_integer_maximum_and_rejects_overflow():
    from app.routers.admin.ai_quotas import QuotaUpdate

    assert QuotaUpdate(daily_token_quota=2_147_483_647).daily_token_quota == 2_147_483_647
    with pytest.raises(ValueError):
        QuotaUpdate(daily_token_quota=2_147_483_648)


def test_admin_reset_action_stores_marker_and_audits(mock_admin_audit_pool):
    import app.routers.admin.ai_quotas as quota_router

    _override_admin()
    pool = SimpleNamespace(execute=AsyncMock(return_value='UPDATE 1'))
    try:
        with patch.object(quota_router, 'get_core_pool', AsyncMock(return_value=pool)):
            response = TestClient(app).post('/admin/ai-quotas/TST/reset')
        assert response.status_code == 200
        assert 'quota_manual_reset_at=CURRENT_TIMESTAMP' in pool.execute.call_args.args[0]
        mock_admin_audit_pool.execute.assert_awaited()
    finally:
        app.dependency_overrides.pop(require_admin_role, None)


def test_blocked_rest_chat_and_sse_do_not_start_provider(monkeypatch):
    import app.routers.chat as chat_router
    import app.services.vanna_engine as vanna

    expired = {
        'branch_code': 'TST', 'subscription_suspended': False,
        'subscription_starts_at': None,
        'subscription_ends_at': datetime(2026, 1, 1, tzinfo=UTC),
        'subscription_grace_days': 0,
    }
    pool = SimpleNamespace(fetchrow=AsyncMock(return_value=expired))
    provider = AsyncMock()
    narrator = AsyncMock()
    monkeypatch.setattr(chat_router, 'get_core_pool', AsyncMock(return_value=pool))
    monkeypatch.setattr(vanna, 'jalankan_mode_vanna', provider)
    monkeypatch.setattr(vanna, 'buat_penjelasan_naratif', narrator)
    app.dependency_overrides[require_user_role] = lambda: {
        'user_id': 7, 'username': 'u', 'role': 'user', 'allowed_branches': ['TST']}
    try:
        client = TestClient(app)
        chat = client.post('/chat/query', json={'branch_code': 'TST', 'question': 'total', 'mode': 'vanna'})
        stream = client.post('/chat/query-stream', json={'branch_code': 'TST', 'question': 'total', 'mode': 'vanna'})
        explain = client.post('/chat/explain', json={'branch_code': 'TST', 'question': 'total', 'sql': 'SELECT 1', 'rows': []})
        for response in (chat, stream, explain):
            assert response.status_code == 403
            assert response.json()['failure']['code'] == 'ai_subscription_expired'
        provider.assert_not_awaited()
        narrator.assert_not_awaited()
    finally:
        app.dependency_overrides.pop(require_user_role, None)


def test_blocked_tenant_eval_does_not_start_ai_generation(monkeypatch):
    import app.routers.admin.eval as eval_router

    expired = {
        'branch_code': 'TST', 'subscription_suspended': False,
        'subscription_starts_at': None,
        'subscription_ends_at': datetime(2026, 1, 1, tzinfo=UTC),
        'subscription_grace_days': 0,
    }
    pool = SimpleNamespace(fetchrow=AsyncMock(return_value=expired))
    runner = AsyncMock()
    monkeypatch.setattr(eval_router, 'get_core_pool', AsyncMock(return_value=pool))
    monkeypatch.setattr(eval_router, '_resolve_tenant_atau_404', AsyncMock(return_value={'tenant_id': 3}))
    monkeypatch.setattr(eval_router, 'jalankan_eval', runner)
    app.dependency_overrides[require_admin_role] = lambda: {'user_id': 1, 'username': 'admin', 'role': 'admin'}
    try:
        response = TestClient(app).post(
            '/admin/tenants/TST/eval-run?tester_user_id=7')
        assert response.status_code == 403
        assert response.json()['detail']['failure']['code'] == 'ai_subscription_expired'
        runner.assert_not_awaited()
    finally:
        app.dependency_overrides.pop(require_admin_role, None)


def test_blocked_template_does_not_claim_pending_item(monkeypatch):
    import app.routers.chat_templates as templates

    expired = {
        'branch_code': 'TST', 'subscription_suspended': False,
        'subscription_starts_at': None,
        'subscription_ends_at': datetime(2026, 1, 1, tzinfo=UTC),
        'subscription_grace_days': 0,
    }
    pool = SimpleNamespace(
        fetchrow=AsyncMock(side_effect=[{'branch_code': 'TST'}, expired]),
        acquire=AsyncMock(side_effect=AssertionError('template item must not be claimed')),
    )
    monkeypatch.setattr(templates, 'get_core_pool', AsyncMock(return_value=pool))
    app.dependency_overrides[require_user_role] = lambda: {
        'user_id': 7, 'username': 'u', 'role': 'user', 'allowed_branches': ['TST']}
    try:
        response = TestClient(app).post('/chat/template-runs/4/items/0')
        assert response.status_code == 403
        assert response.json()['failure']['code'] == 'ai_subscription_expired'
        pool.acquire.assert_not_awaited()
    finally:
        app.dependency_overrides.pop(require_user_role, None)


def test_quota_api_rejects_usd_budget_without_known_pricing(mock_admin_audit_pool):
    """Kuota biaya USD hanya boleh aktif bila ada manual_pricing USD yang valid."""
    import app.routers.admin.ai_quotas as quota_router

    _override_admin()
    pool = SimpleNamespace(fetchrow=AsyncMock(return_value={
        'branch_code': 'TST', 'subscription_starts_at': None,
        'subscription_ends_at': None,
    }), execute=AsyncMock(return_value='UPDATE 1'),
        fetch=AsyncMock(return_value=[{'manual_pricing': None}]))
    try:
        with patch.object(quota_router, 'get_core_pool', AsyncMock(return_value=pool)):
            client = TestClient(app)
            blocked = client.patch('/admin/ai-quotas/TST',
                                   json={'daily_cost_quota_usd': '3.00'})
            assert blocked.status_code == 422
            assert 'manual_pricing' in blocked.json()['detail']
            assert pool.execute.await_count == 0
    finally:
        app.dependency_overrides.pop(require_admin_role, None)


def test_quota_api_accepts_usd_budget_when_pricing_is_configured(mock_admin_audit_pool):
    import app.routers.admin.ai_quotas as quota_router

    _override_admin()
    pool = SimpleNamespace(fetchrow=AsyncMock(return_value={
        'branch_code': 'TST', 'subscription_starts_at': None,
        'subscription_ends_at': None,
    }), execute=AsyncMock(return_value='UPDATE 1'),
        fetch=AsyncMock(return_value=[{'manual_pricing': {
            'currency': 'USD', 'input_per_million': 0,
            'output_per_million': 0}}]))
    try:
        with patch.object(quota_router, 'get_core_pool', AsyncMock(return_value=pool)):
            response = TestClient(app).patch(
                '/admin/ai-quotas/TST',
                json={'daily_cost_quota_usd': '3.00', 'monthly_cost_quota_usd': '12.00'})
        assert response.status_code == 200
        assert pool.execute.await_count == 1
    finally:
        app.dependency_overrides.pop(require_admin_role, None)
