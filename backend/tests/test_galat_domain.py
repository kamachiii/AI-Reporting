"""Review 4.3 (TD-17): galat domain service dipetakan ke HTTPException dengan status dan detail yang sama."""
import asyncio
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.core.galat_http import galat_http
from app.services.galat_domain import Bentrok, PermintaanDitolak, Terlarang, TidakDitemukan, TidakValid


@pytest.mark.parametrize("kelas,status", [(TidakDitemukan, 404), (PermintaanDitolak, 400), (Bentrok, 409),
                                          (TidakValid, 422), (Terlarang, 403)])
def test_galat_domain_jadi_http_yang_sama(kelas, status):
    with pytest.raises(HTTPException) as e, galat_http():
        raise kelas("pesan untuk pengguna")
    assert (e.value.status_code, e.value.detail) == (status, "pesan untuk pengguna")
    assert isinstance(e.value.__cause__, kelas)


def test_galat_lain_tidak_disentuh():
    with pytest.raises(KeyError), galat_http():
        raise KeyError("x")


def test_galat_dalam_transaksi_service_tetap_404_di_router(monkeypatch):
    """Penolakan di dalam transaksi service tetap sampai ke klien sebagai 404 dengan pesan lama."""
    from contextlib import asynccontextmanager

    from app.routers.admin import companies
    from app.services import admin_audit

    class Conn:
        fetchval = AsyncMock(return_value=None)
        execute = AsyncMock()

        @asynccontextmanager
        async def transaction(self):
            yield

    class Pool:
        @asynccontextmanager
        async def acquire(self):
            yield Conn()

    monkeypatch.setattr(companies, "get_core_pool", AsyncMock(return_value=Pool()))
    monkeypatch.setattr(admin_audit, "get_core_pool", AsyncMock(return_value=Pool()))
    monkeypatch.setattr(admin_audit, "tulis_audit", AsyncMock())
    with pytest.raises(HTTPException) as e:
        asyncio.run(companies.delete_company("TIDAK_ADA", user={"user_id": 1, "role": "admin"}))
    assert (e.value.status_code, e.value.detail) == (404, "Perusahaan tidak ditemukan")
    Conn.execute.assert_not_awaited()
