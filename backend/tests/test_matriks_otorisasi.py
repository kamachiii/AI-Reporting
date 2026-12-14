"""Review 3.5: matriks otorisasi rute (aktor x aksi), wajib untuk setiap rute baru.

Setiap rute API harus tercatat di `snapshots/matriks_otorisasi.txt` dengan guard yang dituntutnya:

- `publik`   : tanpa guard (hanya rute yang memang terbuka, misalnya login dan health);
- `user`     : `require_user_role` (role chat, admin ditolak);
- `admin`    : `require_admin_role` (admin sistem);
- `platform` : `require_platform_admin` (admin root/platform);
- `company`  : `require_company_admin` (admin perusahaan atau di atasnya);
- `token`    : hanya bearer token yang diverifikasi di dalam handler (misalnya `/auth/me`).

Tes gagal bila ada rute tanpa baris matriks, baris tanpa rute, atau guard rute berbeda dari matriks.
Selain itu setiap rute non-publik dipanggil tanpa token dan wajib ditolak (401/403) sebelum menyentuh
database atau validasi body.

Perbarui matriks HANYA setelah meninjau guard rute baru:

    MATRIKS_OTORISASI_UPDATE=1 ./.venv/Scripts/python.exe -m pytest -q tests/test_matriks_otorisasi.py
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.core import security
from app.main import app
from tests.test_route_snapshot import _iter_rute

pytestmark = pytest.mark.contract

MATRIKS = Path(__file__).with_name("snapshots") / "matriks_otorisasi.txt"
# /redoc hanya terdaftar bila API_DOCS_ENABLED=true (conftest menyalakannya), lihat test_dokumentasi_api_tertutup.
# /auth/logout publik (review 4.5): hanya menghapus cookie sesi, tidak membaca atau mengubah data.
_PUBLIK_DIIZINKAN = {"/health", "/", "/auth/login", "/auth/logout", "/redoc"}


def _nama_guard() -> dict[int, str]:
    return {
        id(security.require_user_role): "user",
        id(security.require_admin_role): "admin",
        id(security.require_platform_admin): "platform",
        id(security.require_company_admin): "company",
    }


def _guard_rute(dependant, peta) -> set[str]:
    hasil = set()
    for dep in dependant.dependencies:
        if id(dep.call) in peta:
            hasil.add(peta[id(dep.call)])
        elif getattr(dep.call, "__qualname__", "") == "require_roles.<locals>._guard":
            hasil.add("roles-khusus")
        elif dep.call is security.oauth2_scheme:
            hasil.add("token")
        hasil |= _guard_rute(dep, peta)
    return hasil


def _rute() -> dict[tuple[str, str], str]:
    peta = _nama_guard()
    hasil = {}
    for route in _iter_rute(app):
        if not isinstance(route, APIRoute):
            continue
        guard = _guard_rute(route.dependant, peta)
        if len(guard) > 1:
            guard.discard("token")  # bearer scheme ikut terbawa oleh setiap guard
        nilai = "+".join(sorted(guard)) if guard else "publik"
        for method in route.methods:
            if method in {"HEAD", "OPTIONS"}:
                continue
            hasil[(method, route.path)] = nilai
    return hasil


def _baca_matriks() -> dict[tuple[str, str], str]:
    hasil = {}
    for baris in MATRIKS.read_text(encoding="utf-8").splitlines():
        baris = baris.strip()
        if not baris or baris.startswith("#"):
            continue
        method, path, guard = baris.split()
        hasil[(method, path)] = guard
    return hasil


def test_setiap_rute_punya_baris_matriks_dan_guard_sesuai():
    sekarang = _rute()
    if os.environ.get("MATRIKS_OTORISASI_UPDATE") == "1":
        isi = ["# Matriks otorisasi rute: METHOD PATH GUARD. Ditinjau manusia, lihat test_matriks_otorisasi.py."]
        isi += [f"{m} {p} {g}" for (m, p), g in sorted(sekarang.items(), key=lambda x: (x[0][1], x[0][0]))]
        MATRIKS.write_text("\n".join(isi) + "\n", encoding="utf-8")
        pytest.skip("Matriks otorisasi diperbarui.")
    matriks = _baca_matriks()
    tanpa_baris = sorted(set(sekarang) - set(matriks))
    yatim = sorted(set(matriks) - set(sekarang))
    beda = sorted((k, matriks[k], sekarang[k]) for k in set(matriks) & set(sekarang) if matriks[k] != sekarang[k])
    assert not tanpa_baris, f"Rute baru tanpa baris matriks otorisasi: {tanpa_baris}"
    assert not yatim, f"Baris matriks tanpa rute: {yatim}"
    assert not beda, f"Guard rute berubah (rute, matriks, sekarang): {beda}"


def test_rute_publik_hanya_yang_disengaja():
    publik = {p for (_m, p), g in _rute().items() if g == "publik"}
    assert publik <= _PUBLIK_DIIZINKAN, f"Rute tanpa guard di luar daftar publik: {sorted(publik - _PUBLIK_DIIZINKAN)}"


def _path_contoh(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1", path)


_TERLINDUNG = sorted((m, p) for (m, p), g in _rute().items() if g != "publik")


@pytest.mark.parametrize("method,path", _TERLINDUNG, ids=[f"{m} {p}" for m, p in _TERLINDUNG])
def test_rute_terlindung_menolak_tanpa_token(method, path, monkeypatch):
    async def tidak_boleh(*_a, **_k):
        raise AssertionError("database disentuh sebelum autentikasi")
    monkeypatch.setattr("app.core.database.get_core_pool", tidak_boleh)
    klien = TestClient(app, raise_server_exceptions=False)
    resp = klien.request(method, _path_contoh(path), json={})
    assert resp.status_code in (401, 403), (method, path, resp.status_code, resp.text[:200])


def test_tidak_ada_rute_berguard_root_saja():
    # Tab panel admin tampil untuk semua admin sistem (root dan delegasi platform_admins). Guard
    # `admin` hanya meloloskan users.role = 'admin', sehingga tab terlihat tetapi API-nya 403 bagi
    # delegasi. Pembatasan khusus root ditulis di handler lewat `is_root_admin`, bukan lewat guard ini.
    root_saja = sorted(k for k, g in _rute().items() if g == "admin")
    assert not root_saja, f"Rute memakai require_admin_role: {root_saja}"
