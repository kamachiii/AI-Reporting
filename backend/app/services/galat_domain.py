"""Galat domain lapisan service (review 4.3, TD-17).

Service tidak mengenal HTTP: ia menolak dengan galat domain yang membawa status dan pesan untuk pengguna.
Router memetakannya ke `HTTPException` yang sama persis lewat `app.core.galat_http.galat_http`, sehingga
status dan detail respons tidak berubah ketika SQL dipindah dari router ke service.
"""
from __future__ import annotations


class GalatDomain(Exception):
    status_code = 400

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class TidakDitemukan(GalatDomain):
    status_code = 404


class PermintaanDitolak(GalatDomain):
    status_code = 400


class Bentrok(GalatDomain):
    status_code = 409


class TidakValid(GalatDomain):
    status_code = 422


class Terlarang(GalatDomain):
    status_code = 403
