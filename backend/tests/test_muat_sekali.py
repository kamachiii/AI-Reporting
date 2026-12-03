"""Review 3.17: state dan riwayat percakapan dibaca sekali per permintaan chat native."""
import datetime as dt
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.vanna_conversation_store import CoreConversationStore, NativeContextConflict


@pytest.fixture
def anyio_backend():
    return "asyncio"


class PoolState:
    """Meniru tabel vanna_conversation_states untuk satu stream: SELECT, UPDATE berlease, dan lease."""

    def __init__(self, state=None):
        self.state = dict(state or {})
        self.baca = 0
        self.lease_hidup = True

    async def fetchval(self, sql, *a):
        if sql.startswith("SELECT id"):
            return 42
        if sql.startswith("INSERT"):  # acquire_lease
            return a[4]
        if sql.startswith("UPDATE"):  # patch_state berlease: state || patch
            if not self.lease_hidup:
                return None
            self.state.update(json.loads(a[5]))
            return 1
        raise AssertionError(sql)

    async def fetchrow(self, sql, *a):
        self.baca += 1
        return {"state": json.dumps(self.state), "transcript": None, "revision": 0}

    async def execute(self, sql, *a):
        return "UPDATE 1"


@pytest.mark.anyio
async def test_state_dibaca_sekali_selama_lease_dan_tulisan_sendiri_terlihat_sama_dengan_database():
    pool = PoolState({"active_request": {"tahun": 2024}})
    store = CoreConversationStore(pool, 42, 7, "TST_01")
    await store.acquire_lease(330)
    pertama = await store.load_state()
    await store.patch_state({"last_operation": {"kind": "processing", "at": dt.date(2026, 12, 3)}})
    kedua = await store.load_state()
    ketiga = await store.load_state()
    assert pool.baca == 1
    # Salinan cache sama persis dengan yang akan dibaca dari database (serialisasi JSON yang sama).
    assert kedua == json.loads(json.dumps(pool.state)) == ketiga
    assert kedua["last_operation"]["at"] == "2026-12-03"
    assert pertama == {"active_request": {"tahun": 2024}}


@pytest.mark.anyio
async def test_salinan_state_tidak_bisa_mengubah_cache():
    pool = PoolState({"active_request": {"tahun": 2024}})
    store = CoreConversationStore(pool, 42, 7, "TST_01")
    await store.acquire_lease(330)
    hasil = await store.load_state()
    hasil["active_request"]["tahun"] = 1999
    assert (await store.load_state())["active_request"]["tahun"] == 2024


@pytest.mark.anyio
async def test_tanpa_lease_dan_setelah_lease_dilepas_state_selalu_dibaca_ulang():
    pool = PoolState({"a": 1})
    store = CoreConversationStore(pool, 42, 7, "TST_01")
    await store.load_state()
    await store.load_state()
    assert pool.baca == 2
    await store.acquire_lease(330)
    await store.load_state()
    await store.release_lease()
    pool.state["a"] = 2  # permintaan berikutnya menulis
    assert (await store.load_state())["a"] == 2
    assert pool.baca == 4


@pytest.mark.anyio
async def test_lease_habis_membuang_cache():
    pool = PoolState({"a": 1})
    store = CoreConversationStore(pool, 42, 7, "TST_01")
    await store.acquire_lease(330)
    await store.load_state()
    pool.lease_hidup = False
    with pytest.raises(NativeContextConflict):
        await store.patch_state({"a": 3})
    assert store._state_cache is None


@pytest.mark.anyio
async def test_jalur_sdk_memakai_riwayat_native_tanpa_query_kepemilikan_dan_riwayat(monkeypatch):
    from app.services import vanna_engine as engine
    core = SimpleNamespace(fetchval=AsyncMock(return_value=42))
    muat = AsyncMock(return_value=[{"role": "user", "text": "dari db"}])
    monkeypatch.setattr(engine, "ambil_riwayat_percakapan_terakhir", muat)
    riwayat = [{"role": "user", "text": "penjualan 2024"}]
    store = SimpleNamespace(lease_held=True, app_id=42)
    owned, history = await engine._riwayat_milik(core, {"user_id": 7}, "TST_01", 42, store, riwayat)
    assert owned == 42 and history == riwayat and history is not riwayat
    history.insert(0, {"role": "assistant"})
    assert len(riwayat) == 1  # jalur SDK menyisipkan entri tanpa mengubah riwayat native
    core.fetchval.assert_not_called()
    muat.assert_not_called()


@pytest.mark.anyio
@pytest.mark.parametrize("store", [None, SimpleNamespace(lease_held=False, app_id=42),
                                   SimpleNamespace(lease_held=True, app_id=99)])
async def test_tanpa_lease_percakapan_sama_riwayat_dibaca_dari_database(monkeypatch, store):
    from app.services import vanna_engine as engine
    core = SimpleNamespace(fetchval=AsyncMock(return_value=42))
    muat = AsyncMock(return_value=[{"role": "user", "text": "dari db"}])
    monkeypatch.setattr(engine, "ambil_riwayat_percakapan_terakhir", muat)
    owned, history = await engine._riwayat_milik(core, {"user_id": 7}, "TST_01", 42, store, [{"role": "x"}])
    assert owned == 42 and history == [{"role": "user", "text": "dari db"}]
    core.fetchval.assert_awaited_once()


@pytest.mark.anyio
async def test_percakapan_bukan_milik_pengguna_tidak_memuat_riwayat(monkeypatch):
    from app.services import vanna_engine as engine
    core = SimpleNamespace(fetchval=AsyncMock(return_value=None))
    muat = AsyncMock()
    monkeypatch.setattr(engine, "ambil_riwayat_percakapan_terakhir", muat)
    assert await engine._riwayat_milik(core, {"user_id": 7}, "TST_01", 42, None, None) == (None, [])
    muat.assert_not_called()


@pytest.mark.anyio
async def test_jalur_native_meneruskan_riwayat_ke_jalur_sdk(monkeypatch):
    from app.services import vanna_engine as engine
    store = SimpleNamespace(load_state=AsyncMock(return_value={}), patch_state=AsyncMock(),
                            sdk_user_id="dms-user-7", lease_held=True, app_id=42)
    sdk = AsyncMock(side_effect=RuntimeError("berhenti setelah serah terima"))
    monkeypatch.setattr(engine, "_jalankan_mode_vanna_sdk", sdk)
    monkeypatch.setattr("app.services.database_source.source_metadata", lambda: {})
    riwayat = [{"role": "user", "text": "penjualan 2024"}]
    with pytest.raises(RuntimeError, match="serah terima"):
        await engine._proses_native_chat.__wrapped__(SimpleNamespace(fetchrow=AsyncMock(return_value=None)), None, {"user_id": 7}, "penjualan 2024 per bulan",
                                         "TST_01", 42, None, store, riwayat)
    assert sdk.await_args.kwargs["riwayat_awal"] is riwayat


def test_helper_riwayat_tidak_mengambil_dekorator_sumber_jalur_sdk():
    """Helper disisipkan di atas jalur SDK; dekorator `source_for_chat` harus tetap milik jalur SDK."""
    from app.services import vanna_engine as engine
    assert hasattr(engine._jalankan_mode_vanna_sdk, "__wrapped__")
    assert not hasattr(engine._riwayat_milik, "__wrapped__")
