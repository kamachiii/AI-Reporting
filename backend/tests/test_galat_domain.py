"""Review 4.3 (TD-17): galat domain service dipetakan ke HTTPException dengan status dan detail yang sama."""
import asyncio
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.galat_http import pasang_penangan_galat
from app.services.galat_domain import Bentrok, GalatDomain, PermintaanDitolak, Terlarang, TidakDitemukan, TidakValid


def _aplikasi(galat):
    app = FastAPI()
    pasang_penangan_galat(app)

    @app.get("/uji")
    async def uji():
        raise galat

    return app


@pytest.mark.parametrize("kelas,status", [(TidakDitemukan, 404), (PermintaanDitolak, 400), (Bentrok, 409),
                                          (TidakValid, 422), (Terlarang, 403)])
def test_galat_domain_dijawab_dengan_status_dan_detail_yang_sama(kelas, status):
    respons = TestClient(_aplikasi(kelas("pesan untuk pengguna"))).get("/uji")
    assert respons.status_code == status
    assert respons.json() == {"detail": "pesan untuk pengguna"}


def test_galat_lain_tidak_disentuh():
    with pytest.raises(KeyError):
        TestClient(_aplikasi(KeyError("x"))).get("/uji")


def test_aplikasi_asli_memasang_penangan():
    from app.main import app
    assert GalatDomain in app.exception_handlers


def test_galat_domain_lewat_susunan_middleware_asli_tetap_membawa_header_cors():
    """Penangan global dan middleware galat terpusat/CORS aplikasi asli saling kompatibel."""
    from app.main import app

    async def uji():
        raise Bentrok("sudah dipakai")

    app.add_api_route("/__uji_galat_domain", uji, methods=["GET"])
    try:
        respons = TestClient(app).get("/__uji_galat_domain", headers={"Origin": "http://localhost:5173"})
    finally:
        app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", "") != "/__uji_galat_domain"]
    assert respons.status_code == 409
    assert respons.json() == {"detail": "sudah dipakai"}
    assert respons.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_router_tidak_lagi_membungkus_dengan_galat_http():
    from pathlib import Path
    router = Path(__file__).resolve().parents[1] / "app" / "routers"
    masih = [f.name for f in router.rglob("*.py") if "galat_http()" in f.read_text(encoding="utf-8")]
    assert not masih, f"Biarkan GalatDomain naik ke penangan global: {masih}"


def test_galat_dalam_transaksi_service_naik_sebagai_404_dari_router(monkeypatch):
    """Penolakan di dalam transaksi service tetap berstatus 404 dengan pesan lama (dijawab penangan global)."""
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
    with pytest.raises(TidakDitemukan) as e:
        asyncio.run(companies.delete_company("TIDAK_ADA", user={"user_id": 1, "role": "admin"}))
    assert (e.value.status_code, e.value.detail) == (404, "Perusahaan tidak ditemukan")
    Conn.execute.assert_not_awaited()


# K5: tiga `_http` lokal (katalog, kategori, perusahaan) diganti `ke_http`. Status per galat service harus sama
# dengan pemetaan lama, dan galat tetap turunan tipe bawaan lama supaya `except ValueError/LookupError` tidak berubah.
from app.core.galat_http import ke_http  # noqa: E402
from app.services.katalog_data import KatalogBentrok, KatalogTidakAda  # noqa: E402
from app.services.katalog_definisi import DefinisiTidakValid  # noqa: E402
from app.services.kategori_pohon import KategoriBentrok, KategoriTidakAda, KategoriTidakValid  # noqa: E402
from app.services.profil_data import ProfilTidakTersedia  # noqa: E402


@pytest.mark.parametrize("galat,status,bawaan", [
    (KategoriTidakValid("x"), 400, ValueError),
    (KategoriTidakAda("x"), 404, Exception),
    (KategoriBentrok("x"), 409, Exception),
    (KatalogTidakAda("x"), 404, LookupError),
    (KatalogBentrok("x"), 409, ValueError),
    (DefinisiTidakValid("x"), 400, ValueError),
    (ProfilTidakTersedia("x"), 409, Exception),
    (ValueError("x"), 400, ValueError),
])
def test_ke_http_sama_dengan_pemetaan_lama(galat, status, bawaan):
    hasil = ke_http(galat)
    assert (hasil.status_code, hasil.detail) == (status, "x")
    assert isinstance(galat, bawaan)


def test_router_admin_tanpa_pemeta_http_lokal():
    from pathlib import Path
    admin = Path(__file__).resolve().parents[1] / "app" / "routers" / "admin"
    lokal = [f.name for f in admin.glob("*.py") if "def _http" in f.read_text(encoding="utf-8")]
    assert not lokal, f"Pakai app.core.galat_http.ke_http, bukan pemeta lokal: {lokal}"
