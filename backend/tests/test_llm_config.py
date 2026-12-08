"""Resolusi konfigurasi AI user > tenant > global (dipindah dari test_query_planner)."""
import asyncio

import pytest

from app.core.security import encrypt_credential
from app.services.galat_domain import AIConfigError
from app.services.llm_config import resolve_ai_config


def _run(coro):
    return asyncio.run(coro)


class TestResolveAIConfig:
    class FakePool:
        def __init__(self, baris):
            self.baris = baris  # list of (scope, target_id, dict row)

        async def fetchrow(self, sql, scope, target):
            for s, t, row in self.baris:
                if s == scope and t == target:
                    return dict(row)
            return None

    def _row(self, scope, target, key="raiserkunci"):
        return (scope, target, {
            "id": 1, "scope": scope, "target_id": target, "provider": "p",
            "model": "model-x", "api_key": encrypt_credential(key),
            "temperature": 0.1, "api_type": "openai", "base_url": ""})

    def test_user_prioritas_tinggi(self):
        pool = self.FakePool([
            self._row("global", ""),
            self._row("tenant", "JKT_01", key="k-tenant"),
            self._row("user", "user_jkt", key="k-user"),
        ])
        cfg = _run(resolve_ai_config(pool, "user_jkt", "JKT_01"))
        assert cfg["api_key"] == "k-user"  # didekripsi

    def test_fallback_tenant_lalu_global(self):
        pool = self.FakePool([self._row("global", "", key="k-global"),
                              self._row("tenant", "JKT_01", key="k-tenant")])
        assert _run(resolve_ai_config(pool, "user_jkt", "JKT_01"))["api_key"] == "k-tenant"
        pool2 = self.FakePool([self._row("global", "", key="k-global")])
        assert _run(resolve_ai_config(pool2, "user_jkt", "JKT_01"))["api_key"] == "k-global"

    def test_kosong_ada_error(self):
        pool = self.FakePool([])
        with pytest.raises(AIConfigError) as exc:
            _run(resolve_ai_config(pool, "user_jkt", "JKT_01"))
        assert "belum dikonfigurasi" in str(exc.value)

    def test_api_key_rusak_error_jelas(self):
        baris = ("user", "user_jkt", {
            "id": 1, "scope": "user", "target_id": "user_jkt",
            "provider": "p", "model": "m", "api_key": "bukan-fernet",
            "temperature": 0.1, "api_type": "openai", "base_url": ""})
        with pytest.raises(AIConfigError) as exc:
            _run(resolve_ai_config(self.FakePool([baris]), "user_jkt", "JKT_01"))
        assert "FERNET_KEY" in str(exc.value)

    def test_api_key_kosong_error(self):
        baris = ("global", "", {
            "id": 1, "scope": "global", "target_id": "", "provider": "p",
            "model": "m", "api_key": None, "temperature": 0.1,
            "api_type": "openai", "base_url": ""})
        with pytest.raises(AIConfigError):
            _run(resolve_ai_config(self.FakePool([baris]), "user_jkt", "JKT_01"))
