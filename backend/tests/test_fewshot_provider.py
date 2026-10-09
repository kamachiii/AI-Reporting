"""Test fewshot_provider (F3) — penyedia contoh few-shot dari sql_memory & global_kb.

Memastikan:
- ambil_fewshot_memory: hanya approved, terurut times_used DESC, parse plan_json
- ambil_fewshot_global: hanya kind='example', terurut updated_at DESC
- ambil_fewshot: gabungan memory + global sesuai limit total
- Fallback jika query error / tabel belum ada.
"""
import asyncio
import json
import pytest

from app.services.fewshot_provider import (
    ambil_fewshot_memory,
    ambil_fewshot_global,
    ambil_fewshot,
)


def _run(coro):
    return asyncio.run(coro)


class _StubPool:
    def __init__(self, fetch_fn=None):
        self.fetch_fn = fetch_fn

    async def fetch(self, sql, *args):
        if self.fetch_fn:
            return await self.fetch_fn(sql, *args)
        return []


class TestFewshotProvider:
    def test_sql_memory_tidak_dibaca_untuk_fewshot(self):
        async def forbidden_fetch(*args):
            raise AssertionError("SQL Memory tidak boleh diakses")
        assert _run(ambil_fewshot_memory(_StubPool(forbidden_fetch), 1)) == []

    def test_ambil_fewshot_global(self):
        async def fake_fetch(sql, *args):
            assert "WHERE kind = 'example'" in sql
            return [
                {
                    "question": "penjualan 2026",
                    "sql_example": "SELECT * FROM untt_penjualan WHERE thn = '2026'"
                }
            ]

        pool = _StubPool(fetch_fn=fake_fetch)
        res = _run(ambil_fewshot_global(pool, limit=2))
        assert res == []  # Global no longer carries physical SQL examples.

    def test_fewshot_hanya_dari_kb_tenant_yang_diminta(self):
        calls = []
        async def fake_fetch(sql, *args):
            calls.append(sql)
            assert "sql_memory" not in sql
            assert 'FROM tenants' in sql and args==(1,)
            return [{'branch_code':'TST_01','knowledge_base':{'knowledge_items':[
                {'kind':'example','question':'q tenant','sql_example':'SELECT COUNT(*) FROM penjualan',
                 'metadata':{'branch_code':'TST_01'}},
                {'kind':'example','question':'q other','sql_example':'SELECT COUNT(*) FROM penjualan',
                 'metadata':{'branch_code':'TST_03'}}]}}]
        result = _run(ambil_fewshot(_StubPool(fake_fetch), tenant_id=1, max_total=3))
        assert result == [{"pertanyaan": "q tenant", "sql": "SELECT COUNT(*) FROM penjualan"}]
        assert calls

    def test_error_handling_graceful(self):
        async def failing_fetch(sql, *args):
            raise Exception("DB Error")

        pool = _StubPool(fetch_fn=failing_fetch)
        res = _run(ambil_fewshot(pool, tenant_id=1, max_total=5))
        assert res == []
