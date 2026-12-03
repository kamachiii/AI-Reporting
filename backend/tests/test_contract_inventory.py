"""Inventaris kontrak guard: modul, jumlah tes minimum, dan simbol inti.

Tujuan: perubahan tidak boleh "lulus" dengan menghapus atau mengecilkan tes
guard. Setiap modul yang ditandai ``pytest.mark.contract`` dicatat di
``tests/contract_inventory.json`` bersama jumlah minimum fungsi ``def test_``.
Tes ini gagal bila:

- ada modul kontrak baru yang belum terdaftar (tambahkan sadar-sadar),
- ada modul terdaftar yang kehilangan penanda ``contract``,
- jumlah tes sebuah modul turun (menghapus tes untuk meluluskan perubahan),
- simbol guard inti hilang dari kode produksi.

Perbarui inventaris HANYA setelah perubahan tes memang disengaja:

    CONTRACT_INVENTORY_UPDATE=1 ./.venv/Scripts/python.exe -m pytest -q tests/test_contract_inventory.py
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
INVENTARIS = TESTS_DIR / "contract_inventory.json"
PENANDA = "pytest.mark.contract"

# Simbol yang menjadi tulang punggung penjaga jawaban. Bila salah satunya
# dihapus/di-rename, kontrak tiga kasus di modul lain ikut hilang makna.
SIMBOL_INTI = (
    ("app.services.vanna_engine", "_ringkasan_vanna_sdk_aman"),
    # Diperiksa di modul pendefinisinya, bukan lewat re-ekspor engine (review 3.12).
    ("app.services.vanna_perbandingan", "_selisih_antar_putaran"),
    ("app.services.vanna_perbandingan", "_total_seluruh_baris"),
    ("app.services.vanna_perbandingan", "_bukti_putaran_sebelumnya"),
    ("app.services.summary_evidence", "build_summary_evidence"),
    ("app.services.narrative_comparisons", "previous_result_evidence"),
    ("app.services.sql_guard", "validate_readonly_query"),
    ("app.services.result_shape_guard", "validate_vanna_result_shape"),
)


def _modul_kontrak() -> dict[str, int]:
    """Modul tes ber-penanda contract -> jumlah minimum fungsi def test_."""
    import re

    hasil: dict[str, int] = {}
    pola = re.compile(r"^\s*def test_", re.MULTILINE)
    for berkas in sorted(TESTS_DIR.glob("test_*.py")):
        source = berkas.read_text(encoding="utf-8")
        if PENANDA not in source:
            continue
        hasil[berkas.stem] = len(pola.findall(source))
    return hasil


def _baca_inventaris() -> dict[str, int]:
    if not INVENTARIS.exists():
        return {}
    data = json.loads(INVENTARIS.read_text(encoding="utf-8"))
    return {k: int(v) for k, v in (data.get("modules") or {}).items()}


def _tulis_inventaris(modul: dict[str, int]) -> None:
    INVENTARIS.write_text(
        json.dumps({"modules": dict(sorted(modul.items()))}, indent=2) + "\n",
        encoding="utf-8")


def test_inventaris_kontrak_lengkap_dan_tidak_menyusut():
    sekarang = _modul_kontrak()
    if os.getenv("CONTRACT_INVENTORY_UPDATE") == "1":
        _tulis_inventaris(sekarang)
        pytest.skip(f"inventaris kontrak ditulis ulang ({len(sekarang)} modul)")

    tersimpan = _baca_inventaris()
    assert tersimpan, (
        f"Inventaris belum ada di {INVENTARIS}. Buat dengan CONTRACT_INVENTORY_UPDATE=1.")

    baru = sorted(set(sekarang) - set(tersimpan))
    hilang = sorted(set(tersimpan) - set(sekarang))
    assert not baru, (f"Modul kontrak belum terdaftar: {baru}. "
                      "Daftarkan lewat CONTRACT_INVENTORY_UPDATE=1 (keputusan sadar).")
    assert not hilang, (f"Modul kontrak hilang/kehilangan penanda: {hilang}. "
                        "Penanda contract tidak boleh dilepas diam-diam.")

    menyusut = {nama: (tersimpan[nama], sekarang[nama]) for nama in tersimpan
                if sekarang[nama] < tersimpan[nama]}
    assert not menyusut, (
        "Jumlah tes kontrak menyusut (dihapus untuk meluluskan perubahan?): "
        + ", ".join(f"{nama}: {lama}->{kini}" for nama, (lama, kini) in menyusut.items())
        + ". Tambah tes pengganti atau perbarui inventaris dengan alasan di PR.")


def test_simbol_guard_inti_masih_ada():
    import importlib

    hilang = []
    for modul, atribut in SIMBOL_INTI:
        try:
            obj = getattr(importlib.import_module(modul), atribut)
        except (ImportError, AttributeError):
            hilang.append(f"{modul}.{atribut}")
            continue
        if not callable(obj):
            hilang.append(f"{modul}.{atribut} (bukan callable)")
    assert not hilang, f"Simbol guard inti hilang: {hilang}"


pytestmark = pytest.mark.contract
