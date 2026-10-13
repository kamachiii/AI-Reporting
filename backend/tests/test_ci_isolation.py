"""Missing unit-test dependencies must not reach a developer database."""
import asyncio
import asyncpg
import pytest
from fastapi import HTTPException
from app.services.admin_audit import audit_admin


@pytest.mark.parametrize('connector', ['connect', 'create_pool'])
def test_unit_database_connections_fail_before_network(connector):
    with pytest.raises(AssertionError, match='Unit test attempted a real PostgreSQL'):
        asyncio.run(getattr(asyncpg, connector)(host='127.0.0.1', port=5433))


def test_mocked_audit_dependency_still_records_success(mock_admin_audit_pool):
    @audit_admin('ci-probe', target='branch_code', branch='branch_code')
    async def endpoint(branch_code, user):
        return {'ok': True}

    assert asyncio.run(endpoint(branch_code='TST_01', user={'user_id': 7})) == {'ok': True}
    mock_admin_audit_pool.execute.assert_awaited_once()
    assert 'success' in mock_admin_audit_pool.execute.await_args.args


def test_mocked_audit_dependency_still_records_rejection(mock_admin_audit_pool):
    @audit_admin('ci-probe', target='branch_code', branch='branch_code')
    async def endpoint(branch_code, user):
        raise HTTPException(403, 'denied')

    with pytest.raises(HTTPException) as caught:
        asyncio.run(endpoint(branch_code='TST_01', user={'user_id': 7}))
    assert caught.value.status_code == 403
    mock_admin_audit_pool.execute.assert_awaited_once()
    assert 'error' in mock_admin_audit_pool.execute.await_args.args
