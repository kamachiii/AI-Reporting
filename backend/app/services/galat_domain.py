"""Galat domain lapisan service (review 4.3, TD-17).

Service tidak mengenal HTTP: ia menolak dengan galat domain yang membawa status dan pesan untuk pengguna.
Penangan global (`app.core.galat_http.pasang_penangan_galat`) memetakannya ke respons dengan status dan detail
yang sama persis dengan `HTTPException`, sehingga status dan detail tidak berubah ketika SQL dipindah dari router
ke service. Router tidak perlu menangkapnya, kecuali yang harus mencatat audit dulu (`ke_http`).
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


# Galat jalur chat. Tidak diturunkan dari GalatDomain: router chat memetakan ketiganya sendiri
# (AIConfigError -> 503, PlanningError/SqlComposerError -> 502 dengan pesan generik).
class AIConfigError(Exception):
    """Config AI tidak tersedia (user > tenant > global) atau API key rusak."""


class PlanningError(Exception):
    """Gateway AI gagal atau keluarannya tidak terbaca."""


class SqlComposerError(ValueError):
    """Penyusunan query gagal. Subclass ValueError agar penanganan HTTP 400 lama tetap bekerja."""
