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
