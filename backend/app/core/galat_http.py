"""Pemetaan galat domain service ke respons HTTP (review 4.3, TD-17).

Service menolak dengan `GalatDomain` (status dan pesan untuk pengguna); router tidak perlu membungkusnya. Satu
penangan global (`pasang_penangan_galat`, dipasang di `app.main`) mengubahnya menjadi respons dengan status dan
`detail` yang sama persis dengan `HTTPException`. `ke_http` untuk router yang perlu mencatat audit sebelum menolak.
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app.services.galat_domain import GalatDomain


async def _penangan_galat_domain(request: Request, exc: GalatDomain) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


def pasang_penangan_galat(app: FastAPI) -> None:
    """Daftarkan pemetaan `GalatDomain` -> respons JSON `{"detail": ...}` pada status galatnya."""
    app.add_exception_handler(GalatDomain, _penangan_galat_domain)


def ke_http(e: Exception) -> HTTPException:
    """HTTPException untuk galat yang sudah ditangkap router: status `GalatDomain`, selain itu 400.

    Dipakai router yang perlu mencatat audit sebelum menolak, sehingga tidak bisa langsung membiarkan galat naik ke
    penangan global. Penangkapnya tetap menyebut tipe galat secara eksplisit; fungsi ini hanya memetakan status.
    """
    if isinstance(e, GalatDomain):
        return HTTPException(status_code=e.status_code, detail=e.detail)
    return HTTPException(status_code=400, detail=str(e))
