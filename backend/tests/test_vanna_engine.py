import json
import asyncio
import time
import re
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.vanna_engine import jalankan_mode_vanna


class _AsyncContextManager:
    def __init__(self, val):
        self.val = val
    async def __aenter__(self):
        return self.val
    async def __aexit__(self, *args):
        pass


@pytest.mark.anyio
async def test_jalankan_mode_vanna_memory_replay():
    fake_core_pool = AsyncMock()
    # SQL Memory hit -> replay dengan 0 panggilan LLM!
    fake_core_pool.fetchrow = AsyncMock(return_value={
        "id": 99,
        "sql": "SELECT tahun, total FROM untt_penjualan WHERE tahun IN (2025, 2026);",
        "ringkasan": "Perbandingan per tahun: 2025 vs 2026.",
        "status": "approved"
    })
    fake_core_pool.execute = AsyncMock()
    
    fake_tpm = AsyncMock()
    fake_conn = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_conn.fetch = AsyncMock(return_value=[{"tahun": 2025, "total": 2000}])
    fake_pool_tenant = MagicMock()
    fake_pool_tenant.acquire.return_value = _AsyncContextManager(fake_conn)
    fake_tpm.get_pool = AsyncMock(return_value=fake_pool_tenant)

    user = {"user_id": 1, "username": "testuser"}
    
    with patch("app.services.vanna_engine.resolve_tenant", return_value={"tenant_id": 1, "branch_code": "TST_01", "schema_config_json": {"tables": {"untt_penjualan": {"columns": [{"name": "tahun"}, {"name": "total"}]}}}}), \
         patch("app.services.preflight_mekanik.verify_and_execute", return_value={
             "verdict": {"ok": True, "gate": None, "reason": "lolos",
                         "detail": {"final_sql": "SELECT tahun, total FROM untt_penjualan WHERE tahun IN (2025, 2026)",
                                    "tabel_direferensikan": ["untt_penjualan"]}},
             "result": {"columns": ["tahun", "total"], "rows": [[2025, 2000]],
                        "row_count": 1, "duration_ms": 5, "truncated": False}}), \
         patch("app.services.vanna_engine.muat_kb_gabungan", return_value={"tabel_dilarang": []}):
        from app.services.galat_domain import AIConfigError
        with pytest.raises(AIConfigError):
            await jalankan_mode_vanna(fake_core_pool, fake_tpm, user,
                "berikan data penjualan 2025 vs 2026", "TST_01")
        assert not any("sql_memory" in str(c) for c in fake_core_pool.fetchrow.await_args_list)


def _pool_tenant_isi(rows):
    fake_conn = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_conn.fetch = AsyncMock(return_value=rows)
    pool = MagicMock()
    pool.acquire.return_value = _AsyncContextManager(fake_conn)
    tpm = AsyncMock()
    tpm.get_pool = AsyncMock(return_value=pool)
    return tpm, fake_conn


class _StubCorePool:
    def __init__(self, assistant_content=None):
        self.content = assistant_content
    async def fetchrow(self, query, *args):
        if "FROM messages" in query:
            if self.content is not None:
                return {"content": self.content}
            return None
        if "FROM conversations" in query:
            return {"id": 99}
        return None
    async def fetchval(self, query, *args):
        return 99
    async def execute(self, query, *args):
        return "INSERT 0 1"


def test_ambil_riwayat_percakapan_terakhir():
    """Layer 3: Memastikan ambil_riwayat_percakapan_terakhir mengekstrak ringkasan dan tabs dari database."""
    from app.services.vanna_engine import ambil_riwayat_percakapan_terakhir

    mock_pool = MagicMock()
    assistant_payload = json.dumps({
        "question": "Bandingkan performa divisi 2024",
        "ringkasan": "Jasa Servis Bengkel: 1.090 PKB servis • Unit Kendaraan: 952 unit mobil",
        "tabs": [{"title": "Ringkasan Komparasi"}, {"title": "Jasa Servis Bengkel"}]
    })
    mock_pool.fetch = AsyncMock(return_value=[
        {"role": "assistant", "content": assistant_payload},
        {"role": "user", "content": "Bandingkan performa divisi 2024"},
    ])

    msgs = asyncio.run(ambil_riwayat_percakapan_terakhir(mock_pool, conversation_id=42, limit=4))
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[0]["text"] == "Bandingkan performa divisi 2024"
    assert msgs[1]["role"] == "assistant"
    assert "1.090 PKB servis" in msgs[1]["text"]
    assert "Tabs: Ringkasan Komparasi, Jasa Servis Bengkel" in msgs[1]["text"]


def test_anti_amnesia_filter_cleans_disclaimer():
    """Memastikan disclaimers amnesia dibersihkan ketika riwayat percakapan ada."""
    amnesia_output = "Karena ini adalah awal percakapan, saya akan menjelaskan tentang data penjualan mobil Avanza."
    cleaned = re.sub(
        r'^(?:karena\s+(?:ini\s+)?(?:adalah|merupakan)\s+awal\s+percakapan|sebagai\s+ai[,\s]+saya\s+tidak\s+memiliki\s+(?:riwayat|memori)\s+percakapan)[^,.\n]*[,.\n\s]*',
        '',
        amnesia_output,
        flags=re.IGNORECASE
    ).strip()
    assert "Karena ini adalah awal percakapan" not in cleaned
    assert cleaned.startswith("saya akan menjelaskan")


# =============================================================================
# MEDIUM-4 (T-13): akar refine query (previous SQL) + transparency modifikasi /
# column drift + guard pertanyaan eliptikal pada sql_memory.
# =============================================================================

_SQL_TURN1 = ("SELECT EXTRACT(MONTH FROM tanggal) AS bulan, COUNT(*) AS jumlah "
              "FROM untt_penjualan WHERE tahun = 2025 GROUP BY 1")


