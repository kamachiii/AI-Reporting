"""Review 3.12 (TD-10): helper Vanna diimpor dari modul pendefinisinya, bukan lewat re-ekspor engine.

Fase 2 memindahkan helper dari `vanna_engine` ke `vanna_audit`, `vanna_perbandingan`, `vanna_fanout_domain`,
dan `vanna_prompt`, lalu engine mengimpornya kembali. Dua aturan dijaga:

1. Kode dan tes yang memanggil helper langsung mengimpor dari modul pendefinisinya. Mengimpor lewat engine
   membuat tes bergantung pada nama lama dan menghalangi engine merapikan impornya.
2. Engine hanya mengimpor helper yang dipakainya sendiri (tidak ada re-ekspor murni). Patch tes pada
   `vanna_engine.<nama>` tetap sah: engine memanggil nama itu, jadi patch mengenai tempat pemakaian.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.contract

AKAR = Path(__file__).resolve().parents[1]
ENGINE = AKAR / "app" / "services" / "vanna_engine.py"
HELPER = ("vanna_audit", "vanna_perbandingan", "vanna_fanout_domain", "vanna_prompt")


def _nama_didefinisikan(berkas: Path) -> set[str]:
    hasil = set()
    for node in ast.parse(berkas.read_text(encoding="utf-8")).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            hasil.add(node.name)
        elif isinstance(node, ast.Assign):
            hasil |= {t.id for t in node.targets if isinstance(t, ast.Name)}
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            hasil.add(node.target.id)
    return hasil


def _milik_helper() -> dict[str, str]:
    hasil = {}
    for modul in HELPER:
        for nama in _nama_didefinisikan(AKAR / "app" / "services" / f"{modul}.py"):
            hasil.setdefault(nama, modul)
    return hasil


def test_helper_tidak_diimpor_lewat_engine():
    milik = _milik_helper()
    temuan = []
    berkas = list((AKAR / "tests").glob("*.py")) + list((AKAR / "app").rglob("*.py")) \
        + list((AKAR / "scripts").rglob("*.py"))
    for path in berkas:
        if path == ENGINE:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module == "app.services.vanna_engine":
                for alias in node.names:
                    if alias.name in milik:
                        temuan.append(f"{path.relative_to(AKAR)}:{node.lineno} {alias.name} -> "
                                      f"app.services.{milik[alias.name]}")
    assert not temuan, f"Impor helper dari modul pendefinisinya: {temuan}"


def test_engine_tidak_menyimpan_re_ekspor_murni():
    pohon = ast.parse(ENGINE.read_text(encoding="utf-8"))
    dipakai = {n.id for n in ast.walk(pohon) if isinstance(n, ast.Name)}
    murni = []
    for node in pohon.body:
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[-1] in HELPER:
            murni += [a.name for a in node.names if (a.asname or a.name) not in dipakai]
    assert not murni, f"Re-ekspor engine yang tidak dipakai engine: {murni}"
