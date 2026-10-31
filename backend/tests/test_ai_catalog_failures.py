from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from app.routers.admin import ai_configs, companies


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.mark.anyio
@pytest.mark.parametrize('module,endpoint', [(ai_configs, 'get_ai_configs'), (companies, 'get_companies'), (companies, 'get_branches')])
async def test_catalog_failure_is_not_reported_as_empty(monkeypatch, module, endpoint):
    monkeypatch.setattr(module, 'get_core_pool', AsyncMock(side_effect=RuntimeError('private connection detail')))
    with pytest.raises(HTTPException) as error:
        await getattr(module, endpoint)(user={'role': 'admin'})
    assert error.value.status_code == 500
    assert 'private connection detail' not in error.value.detail


@pytest.mark.anyio
@pytest.mark.parametrize('module,endpoint', [(ai_configs, 'get_ai_configs'), (companies, 'get_companies'), (companies, 'get_branches')])
async def test_catalog_genuinely_empty_is_still_supported(monkeypatch, module, endpoint):
    pool = AsyncMock()
    pool.fetch.return_value = []
    monkeypatch.setattr(module, 'get_core_pool', AsyncMock(return_value=pool))
    assert await getattr(module, endpoint)(user={'role': 'admin'}) == []
