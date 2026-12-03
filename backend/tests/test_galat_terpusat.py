"""Review 3.15: galat tak terduga ditangani terpusat dengan bentuk respons seragam."""
from __future__ import annotations

import ast
import asyncio
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from app.core.galat_terpusat import DETAIL_GALAT_INTERNAL, GalatTerpusatMiddleware
from app.main import app as app_utama

pytestmark = pytest.mark.contract

ROUTER = Path(__file__).resolve().parents[1] / "app" / "routers"
ASAL = "http://localhost:5173"


def _app_uji() -> FastAPI:
    app = FastAPI()
    app.add_middleware(GalatTerpusatMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=[ASAL], allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])

    @app.get("/meledak")
    async def meledak():
        raise RuntimeError("password=rahasia host=10.0.0.5")

    @app.get("/ditolak")
    async def ditolak():
        raise HTTPException(status_code=404, detail="Tidak ditemukan")
    return app


def test_galat_tak_terduga_menjadi_500_seragam_dengan_header_cors_tanpa_isi_galat():
    klien = TestClient(_app_uji())
    resp = klien.get("/meledak", headers={"Origin": ASAL})
    assert resp.status_code == 500
    assert resp.json() == {"detail": DETAIL_GALAT_INTERNAL}
    assert resp.headers.get("access-control-allow-origin") == ASAL
    assert "rahasia" not in resp.text and "10.0.0.5" not in resp.text


def test_http_exception_tetap_milik_handler_fastapi():
    resp = TestClient(_app_uji()).get("/ditolak")
    assert resp.status_code == 404 and resp.json() == {"detail": "Tidak ditemukan"}


def test_galat_setelah_respons_mulai_diteruskan_bukan_ditimpa():
    async def app_stream(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        raise RuntimeError("putus di tengah stream")

    terkirim = []

    async def kirim(pesan):
        terkirim.append(pesan)

    async def terima():
        return {"type": "http.request", "body": b""}

    with pytest.raises(RuntimeError):
        asyncio.run(GalatTerpusatMiddleware(app_stream)(
            {"type": "http", "method": "GET", "path": "/s"}, terima, kirim))
    assert [p["type"] for p in terkirim] == ["http.response.start"]


def test_middleware_terpasang_di_dalam_cors_pada_app_utama():
    urutan = [m.cls for m in app_utama.user_middleware]  # indeks 0 = paling luar
    assert GalatTerpusatMiddleware in urutan
    assert urutan.index(CORSMiddleware) < urutan.index(GalatTerpusatMiddleware)


def _panggil_logger(stmt) -> bool:
    return (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call)
            and getattr(getattr(stmt.value.func, "value", None), "id", None) == "logger")


def _handler_500_generik(handler: ast.ExceptHandler) -> bool:
    if getattr(handler.type, "id", None) != "Exception" or not handler.body:
        return False
    # Hanya handler yang sekadar mencatat lalu melempar 500. Handler yang bekerja dulu (memetakan duplikat
    # menjadi 400, menulis audit kegagalan) tetap sah.
    if not all(_panggil_logger(s) for s in handler.body[:-1]):
        return False
    akhir = handler.body[-1]
    if not isinstance(akhir, ast.Raise) or not isinstance(akhir.exc, ast.Call):
        return False
    kw = {k.arg: k.value for k in akhir.exc.keywords}
    kode, detail = kw.get("status_code"), kw.get("detail")
    return (isinstance(kode, ast.Constant) and kode.value == 500
            and isinstance(detail, ast.Constant) and detail.value == DETAIL_GALAT_INTERNAL)


def test_router_tidak_lagi_membungkus_galat_generik_menjadi_500():
    """Ratchet: pola `except Exception: log; raise HTTPException(500, "Internal server error")` tidak kembali."""
    temuan = []
    for berkas in ROUTER.rglob("*.py"):
        pohon = ast.parse(berkas.read_text(encoding="utf-8"))
        for node in ast.walk(pohon):
            if isinstance(node, ast.ExceptHandler) and _handler_500_generik(node):
                temuan.append(f"{berkas.relative_to(ROUTER)}:{node.lineno}")
    assert not temuan, f"Biarkan GalatTerpusatMiddleware menangani galat tak terduga: {temuan}"
