"""Banner masalah layanan AI: status per cabang dari insiden provider terbaru."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.core.security import require_user_role
from app.main import app
from app.services.status_layanan import JENDELA_MENIT, status_ai_cabang

TERAKHIR = datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)


@pytest.mark.anyio
async def test_tanpa_kegagalan_provider_terbaru_tidak_bermasalah():
    pool = AsyncMock()
    pool.fetchval.return_value = None
    assert await status_ai_cabang(pool, 'TST_01') == {'bermasalah': False, 'terakhir': None}
    pool.fetchval.assert_awaited_once()  # tidak perlu mencari pemulihan
    sql, cabang, menit = pool.fetchval.await_args.args
    assert "code = 'provider_failure'" in sql and cabang == 'TST_01' and menit == JENDELA_MENIT


@pytest.mark.anyio
async def test_gagal_dan_belum_ada_panggilan_berhasil_sesudahnya_bermasalah():
    pool = AsyncMock()
    pool.fetchval.side_effect = [TERAKHIR, False]
    assert await status_ai_cabang(pool, 'TST_01') == {'bermasalah': True, 'terakhir': TERAKHIR.isoformat()}
    sql, cabang, waktu = pool.fetchval.await_args_list[1].args
    assert 'ai_usage_calls' in sql and "status = 'completed'" in sql and waktu == TERAKHIR


@pytest.mark.anyio
async def test_panggilan_ai_berhasil_sesudah_kegagalan_berarti_pulih():
    pool = AsyncMock()
    pool.fetchval.side_effect = [TERAKHIR, True]
    assert (await status_ai_cabang(pool, 'TST_01'))['bermasalah'] is False


def test_rute_menolak_cabang_di_luar_penugasan_dan_tidak_membocorkan_rincian(monkeypatch):
    from app.routers import chat_templates
    monkeypatch.setattr(chat_templates, 'get_core_pool', AsyncMock(return_value=object()))
    monkeypatch.setattr('app.services.status_layanan.status_ai_cabang',
                        AsyncMock(return_value={'bermasalah': True, 'terakhir': TERAKHIR.isoformat()}))
    app.dependency_overrides[require_user_role] = lambda: {'user_id': 4, 'role': 'user', 'allowed_branches': ['TST_01']}
    try:
        klien = TestClient(app)
        assert klien.get('/chat/layanan-ai', params={'branch_code': 'TST_02'}).status_code == 403
        ok = klien.get('/chat/layanan-ai', params={'branch_code': 'TST_01'})
        assert ok.status_code == 200 and set(ok.json()) == {'bermasalah', 'terakhir'}
    finally:
        app.dependency_overrides.clear()
