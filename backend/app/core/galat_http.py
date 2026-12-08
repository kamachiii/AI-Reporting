"""Pemetaan galat domain service ke HTTPException (review 4.3, TD-17)."""
from __future__ import annotations

from contextlib import contextmanager

from fastapi import HTTPException

from app.services.galat_domain import GalatDomain


@contextmanager
def galat_http():
    """Ubah `GalatDomain` dari service menjadi HTTPException dengan status dan detail yang sama."""
    try:
        yield
    except GalatDomain as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail) from e


def ke_http(e: Exception) -> HTTPException:
    """HTTPException untuk galat yang sudah ditangkap router: status `GalatDomain`, selain itu 400.

    Dipakai router yang perlu mencatat audit sebelum menolak, sehingga tidak bisa memakai `galat_http()`.
    Penangkapnya tetap menyebut tipe galat secara eksplisit; fungsi ini hanya memetakan status.
    """
    if isinstance(e, GalatDomain):
        return HTTPException(status_code=e.status_code, detail=e.detail)
    return HTTPException(status_code=400, detail=str(e))
