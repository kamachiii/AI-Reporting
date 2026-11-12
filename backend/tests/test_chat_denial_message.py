"""Pesan penolakan chat harus menjelaskan peran admin tanpa cabang."""
import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
import jwt

from app.core.config import settings
from app.core.security import require_user_role


class _FakePool:
    def __init__(self, role):
        self._role = role

    async def fetchrow(self, query, *args):
        if "FROM users" in query:
            return {"role": self._role, "is_active": True}
        return None

    async def fetchval(self, query, *args):
        return None

    async def fetch(self, query, *args):
        return []


def _credentials():
    token = jwt.encode({"sub": "1", "user_id": 1, "username": "admin"},
                       settings.secret_key, algorithm=settings.algorithm)
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def _guard_with(pool):
    import app.core.database as db_module
    original = db_module.get_core_pool
    db_module.get_core_pool = lambda: _async_value(pool)
    try:
        asyncio.run(require_user_role(_credentials()))
    finally:
        db_module.get_core_pool = original


async def _async_value(value):
    return value


def test_admin_chat_denial_explains_company_role():
    with pytest.raises(HTTPException) as caught:
        _guard_with(_FakePool("admin"))
    assert caught.value.status_code == 403
    assert "company role" in caught.value.detail


def test_other_roles_keep_generic_denial():
    with pytest.raises(HTTPException) as caught:
        _guard_with(_FakePool("gudang"))
    assert caught.value.status_code == 403
    assert "company role" not in caught.value.detail
