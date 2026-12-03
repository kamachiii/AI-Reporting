"""Kontrak daftar rute API.

Menghapus endpoint adalah keputusan produk, bukan efek samping refactor. Tes ini
membandingkan seluruh rute aplikasi dengan snapshot yang di-commit, sehingga
perubahan daftar rute selalu terlihat di diff:

- rute hilang  -> tes gagal (mis. tes lama yang "lulus" karena route 404),
- rute baru    -> tes gagal sampai snapshot diperbarui secara sadar.

Perbarui snapshot HANYA setelah perubahan rute memang disengaja:

    ROUTE_SNAPSHOT_UPDATE=1 ./.venv/Scripts/python.exe -m pytest -q tests/test_route_snapshot.py

Selain snapshot, ada dua daftar kebijakan: rute wajib (jalur jawaban & admin)
dan rute yang sudah dihapus bersama mesin memori lama (migrasi 032).
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.main import app

SNAPSHOT = Path(__file__).with_name("snapshots") / "api_routes.txt"

# Rute internal framework / dokumentasi: tidak pernah masuk kontrak.
_INTERNAL = ("/openapi.json", "/docs", "/redoc", "/docs/oauth2-redirect",
             "/metrics", "/static")

# Jalur inti yang tidak boleh hilang tanpa keputusan eksplisit.
RUTE_WAJIB = {
    ("POST", "/auth/login"),
    # Menu panel mengikuti hak hari ini; tanpa rute ini frontend hanya tahu
    # keadaan saat login, sehingga akses yang dicabut tetap tampil di menu.
    ("GET", "/auth/me"),
    ("POST", "/chat/query"),
    ("POST", "/chat/query-stream"),
    ("GET", "/chat/history"),
    ("POST", "/chat/explain"),
    # Satu laporan dashboard untuk semua tingkat admin. Pemakaian langsung
    # adalah dashboard panel; angka kuota per cabang juga dilayani di sini.
    ("GET", "/admin/ai-metrics/dashboard"),
    ("GET", "/admin/tenants"),
    # Panel admin perusahaan/cabang: kelola pengguna di dalam wilayahnya.
    # Dashboard-nya memakai /admin/ai-metrics/dashboard di atas, jadi tidak ada
    # lagi rute dashboard kedua yang terpisah.
    ("POST", "/admin/perusahaan/pengguna"),
    ("PUT", "/admin/perusahaan/pengguna/{user_id}"),
    ("PUT", "/admin/perusahaan/pengguna/{user_id}/status"),
}

# Dihapus bersama mesin memori lama (migrasi 032). Prefix dicek agar nama
# parameter path yang berbeda tetap tertangkap.
_PREFIX_TERLARANG = (
    "/chat/confirm-memory",
    "/chat/reject-memory",
    "/admin/memories",
    "/admin/promosi",
    # Fase 2.9 (keputusan K3, 2026-12-02): "latih AI" pgvector palsu. Vektor disimpan ke tenant_vector_kb
    # tetapi tidak ada jalur runtime Vanna yang membacanya, dan sentence_transformers tidak ada di requirements.
    "/chat/train",
    "/admin/vanna/",
)


def _iter_rute(route, kedalaman: int = 0):
    """Telusuri route bersarang (FastAPI >=0.1xx membungkus include_router
    dalam objek _IncludedRouter, sehingga app.routes tidak lagi datar)."""
    yield route
    if kedalaman > 6:
        return
    for anak in getattr(route, "routes", None) or []:
        yield from _iter_rute(anak, kedalaman + 1)
    router_asli = getattr(route, "original_router", None)
    for anak in getattr(router_asli, "routes", None) or []:
        yield from _iter_rute(anak, kedalaman + 1)


def _rute_sekarang() -> set[tuple[str, str]]:
    hasil: set[tuple[str, str]] = set()
    for route in _iter_rute(app):
        path = getattr(route, "path", "") or ""
        if not path or any(path.startswith(p) for p in _INTERNAL):
            continue
        for method in getattr(route, "methods", None) or set():
            if method in {"HEAD", "OPTIONS"}:
                continue
            hasil.add((method.upper(), path))
    return hasil


def _baca_snapshot() -> set[tuple[str, str]]:
    if not SNAPSHOT.exists():
        return set()
    hasil = set()
    for baris in SNAPSHOT.read_text(encoding="utf-8").splitlines():
        baris = baris.strip()
        if not baris or baris.startswith("#"):
            continue
        method, _, path = baris.partition(" ")
        hasil.add((method.strip().upper(), path.strip()))
    return hasil


def _tulis_snapshot(rute: set[tuple[str, str]]) -> None:
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    isi = ["# Snapshot rute API — perbarui dengan ROUTE_SNAPSHOT_UPDATE=1",
           "# format: METHOD path"]
    isi += [f"{method} {path}" for method, path in sorted(rute, key=lambda r: (r[1], r[0]))]
    SNAPSHOT.write_text("\n".join(isi) + "\n", encoding="utf-8")


def test_daftar_rute_sesuai_snapshot():
    sekarang = _rute_sekarang()
    if os.getenv("ROUTE_SNAPSHOT_UPDATE") == "1":
        _tulis_snapshot(sekarang)
        pytest.skip(f"snapshot rute ditulis ulang ({len(sekarang)} rute)")

    tersimpan = _baca_snapshot()
    assert tersimpan, (
        f"Snapshot rute belum ada di {SNAPSHOT}. Buat dengan "
        "ROUTE_SNAPSHOT_UPDATE=1 lalu jalankan ulang tes.")

    hilang = sorted(tersimpan - sekarang)
    baru = sorted(sekarang - tersimpan)
    assert not hilang and not baru, (
        "Daftar rute API berubah.\n"
        f"  dihapus : {hilang}\n"
        f"  ditambah: {baru}\n"
        "Bila perubahan disengaja, perbarui snapshot dengan ROUTE_SNAPSHOT_UPDATE=1 "
        "dan jelaskan alasannya di PR.")


def test_rute_inti_tetap_ada():
    sekarang = _rute_sekarang()
    hilang = sorted(RUTE_WAJIB - sekarang)
    assert not hilang, f"Rute inti hilang: {hilang}"


def test_rute_mesin_memori_lama_tidak_kembali():
    sekarang = _rute_sekarang()
    muncul = sorted((m, p) for m, p in sekarang
                    if any(p.startswith(pref) for pref in _PREFIX_TERLARANG))
    assert not muncul, (
        f"Rute mesin lama hidup lagi: {muncul}. "
        "Migrasi 032 menghapus sql_memory/promosi_kb dan fase 2.9 menghapus latih pgvector; "
        "menghidupkan kembali memerlukan keputusan produk.")


# Ikut subset cepat: perubahan rute harus ketahuan sebelum commit.
pytestmark = pytest.mark.contract
