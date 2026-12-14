"""Ratchet kesehatan kode (Jalur K, Fase 2.0).

Angka di bawah adalah batas atas hasil ukur 8 Des 2026. Tes gagal bila angka naik. Bila angka turun karena
perbaikan, turunkan batasnya di berkas ini pada commit yang sama agar tidak naik lagi.

Ukuran:
- baris per modul `app/`: modul besar punya batas sendiri, modul lain paling banyak BATAS_MODUL_BARU baris;
- jumlah `except Exception` di `app/`;
- siklus impor antarmodul `app.*` (termasuk impor di dalam fungsi);
- perbandingan nama engine literal (`engine == "clickhouse"`, `engine in ("mysql", ...)`), target K3 dipindah
  ke paket dialek;
- pola regex di modul gerbang makna;
- tambalan per kasus (11 Des 2026): rujukan run/kasus eval di kode, koreksi otomatis isian model, jenis
  tolakan ke model, dan aturan gerbang makna. Perbaikan menghapus satu kelas kesalahan (pilihan tertutup di skema,
  jalur yang dipilih aplikasi), bukan menambah penanganan untuk satu kasus yang gagal di satu run.
"""
from __future__ import annotations

import ast
import re
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import pytest

pytestmark = pytest.mark.contract

APP = Path(__file__).resolve().parents[1] / "app"

BATAS_MODUL_BARU = 800
BATAS_BARIS = {
    "services/result_shape_guard.py": 2712,
    "services/agen/vanna_agen.py": 2009,
    "services/vanna_engine.py": 1885,
    "services/fanout_engine.py": 1874,
    "services/sql_guard.py": 1409,
    "routers/chat.py": 1050,
    "services/summary_evidence.py": 1008,
    "services/previous_result_context.py": 878,
    "services/eval_runner.py": 838,
}
BATAS_EXCEPT_EXCEPTION = 185
BATAS_SIKLUS = 3
BATAS_MODUL_DALAM_SIKLUS = 10
BATAS_PERBANDINGAN_ENGINE = 0
BATAS_MODUL_PERBANDINGAN_ENGINE = 0
BATAS_REGEX_GERBANG = {
    "services/result_shape_guard.py": 72,
    "services/agen/vanna_agen.py": 20,
    "services/agen/hasil_agen.py": 3,
    # Dipisah dari result_shape_guard (12 Des 2026); tetap dihitung agar regex tidak pindah untuk lolos batas.
    "services/dimensi_permintaan.py": 18,
}

BATAS_TAMBALAN = {
    "rujukan run/kasus eval di app/": 44,
    "koreksi isian model (catatan di katalog_isian/katalog_tanya)": 11,
    "jenis tolakan ke model (DiLuarCakupan/ToolRejection)": 30,
    "aturan gerbang makna (*_error di result_shape_guard/gerbang_flag)": 14,
}
_RUJUKAN_KASUS = re.compile(r"(?:run|asap|eval|kasus|audit)[^#\n]{0,12}#[0-9]{3,5}|kasus [0-9]{1,3}\b", re.I)
_MODUL_ISIAN = ("services/katalog_isian.py", "services/katalog_tanya.py")
_MODUL_ATURAN = ("services/result_shape_guard.py", "services/gerbang_flag.py")

_ENGINE = {"postgresql", "postgres", "mysql", "mariadb", "sqlserver", "mssql", "tsql", "clickhouse"}
_REGEX = re.compile(r"\bre\.(?:compile|search|match|fullmatch|findall|finditer|sub|split)\(")


@lru_cache(maxsize=1)
def _berkas() -> dict[str, str]:
    return {p.relative_to(APP).as_posix(): p.read_text(encoding="utf-8") for p in sorted(APP.rglob("*.py"))}


@lru_cache(maxsize=1)
def _pohon() -> dict[str, ast.Module]:
    return {rel: ast.parse(isi) for rel, isi in _berkas().items()}


def _nama_modul(rel: str) -> str:
    bagian = ["app", *Path(rel).with_suffix("").parts]
    if bagian[-1] == "__init__":
        bagian = bagian[:-1]
    return ".".join(bagian)


def test_ukuran_modul_tidak_bertambah():
    lewat = []
    for rel, isi in _berkas().items():
        baris = len(isi.splitlines())
        batas = BATAS_BARIS.get(rel, BATAS_MODUL_BARU)
        if baris > batas:
            lewat.append(f"{rel}: {baris} > {batas}")
    assert not lewat, "Modul melewati batas baris (pecah modulnya, jangan naikkan batas):\n" + "\n".join(lewat)


def test_batas_baris_tidak_basi():
    berkas = _berkas()
    hilang = [rel for rel in BATAS_BARIS if rel not in berkas]
    assert not hilang, f"Hapus batas untuk modul yang sudah tidak ada: {hilang}"


def test_except_exception_tidak_bertambah():
    pola = re.compile(r"except\s+(?:\(\s*)?Exception\b")
    jumlah = sum(len(pola.findall(isi)) for isi in _berkas().values())
    assert jumlah <= BATAS_EXCEPT_EXCEPTION, (
        f"`except Exception` naik: {jumlah} > {BATAS_EXCEPT_EXCEPTION}. Tangkap galat yang spesifik.")


def _graf_impor() -> dict[str, set[str]]:
    berkas = _berkas()
    pohon = _pohon()
    modul = {_nama_modul(rel): rel for rel in berkas}
    graf: dict[str, set[str]] = defaultdict(set)
    for nama, rel in modul.items():
        for simpul in ast.walk(pohon[rel]):
            kandidat: list[str] = []
            if isinstance(simpul, ast.Import):
                kandidat = [a.name for a in simpul.names]
            elif isinstance(simpul, ast.ImportFrom) and simpul.module and simpul.level == 0:
                kandidat = [simpul.module, *(f"{simpul.module}.{a.name}" for a in simpul.names)]
            for k in kandidat:
                if k in modul and k != nama:
                    graf[nama].add(k)
        graf.setdefault(nama, set())
    return graf


def _komponen_siklus(graf: dict[str, set[str]]) -> list[list[str]]:
    indeks: dict[str, int] = {}
    rendah: dict[str, int] = {}
    tumpukan: list[str] = []
    di_tumpukan: set[str] = set()
    hasil: list[list[str]] = []
    pencacah = [0]

    def kunjungi(v: str) -> None:
        indeks[v] = rendah[v] = pencacah[0]
        pencacah[0] += 1
        tumpukan.append(v)
        di_tumpukan.add(v)
        for w in graf[v]:
            if w not in indeks:
                kunjungi(w)
                rendah[v] = min(rendah[v], rendah[w])
            elif w in di_tumpukan:
                rendah[v] = min(rendah[v], indeks[w])
        if rendah[v] == indeks[v]:
            komponen = []
            while True:
                w = tumpukan.pop()
                di_tumpukan.discard(w)
                komponen.append(w)
                if w == v:
                    break
            if len(komponen) > 1:
                hasil.append(sorted(komponen))

    batas_lama = sys.getrecursionlimit()
    sys.setrecursionlimit(max(batas_lama, 10000))
    try:
        for v in list(graf):
            if v not in indeks:
                kunjungi(v)
    finally:
        sys.setrecursionlimit(batas_lama)
    return hasil


def test_siklus_impor_tidak_bertambah():
    siklus = _komponen_siklus(_graf_impor())
    jumlah_modul = sum(len(k) for k in siklus)
    rincian = "\n".join(", ".join(k) for k in siklus)
    assert len(siklus) <= BATAS_SIKLUS and jumlah_modul <= BATAS_MODUL_DALAM_SIKLUS, (
        f"Siklus impor naik: {len(siklus)} siklus, {jumlah_modul} modul "
        f"(batas {BATAS_SIKLUS}/{BATAS_MODUL_DALAM_SIKLUS}):\n{rincian}")


def _literal_engine(simpul: ast.AST) -> bool:
    if isinstance(simpul, ast.Constant) and isinstance(simpul.value, str):
        return simpul.value.lower() in _ENGINE
    if isinstance(simpul, (ast.Tuple, ast.List, ast.Set)):
        return any(_literal_engine(e) for e in simpul.elts)
    return False


def test_perbandingan_engine_literal_tidak_bertambah():
    per_modul: Counter[str] = Counter()
    for rel, pohon in _pohon().items():
        for simpul in ast.walk(pohon):
            if (isinstance(simpul, ast.Compare)
                    and any(isinstance(o, (ast.Eq, ast.NotEq, ast.In, ast.NotIn)) for o in simpul.ops)
                    and any(_literal_engine(x) for x in (simpul.left, *simpul.comparators))):
                per_modul[rel] += 1
    total = sum(per_modul.values())
    assert total <= BATAS_PERBANDINGAN_ENGINE and len(per_modul) <= BATAS_MODUL_PERBANDINGAN_ENGINE, (
        f"Perbandingan engine literal naik: {total} di {len(per_modul)} modul "
        f"(batas {BATAS_PERBANDINGAN_ENGINE}/{BATAS_MODUL_PERBANDINGAN_ENGINE}). "
        f"Pakai profil dialek, bukan nama engine. Rincian: {dict(per_modul)}")


def test_regex_di_gerbang_makna_tidak_bertambah():
    berkas = _berkas()
    lewat = []
    for rel, batas in BATAS_REGEX_GERBANG.items():
        jumlah = len(_REGEX.findall(berkas[rel]))
        if jumlah > batas:
            lewat.append(f"{rel}: {jumlah} > {batas}")
    assert not lewat, "Pola regex di gerbang makna naik (pakai AST):\n" + "\n".join(lewat)


def _nama_panggilan(simpul: ast.Call) -> str | None:
    f = simpul.func
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)


def _ukur_tambalan() -> dict[str, int]:
    berkas, pohon = _berkas(), _pohon()
    koreksi = sum(1 for rel in _MODUL_ISIAN for s in ast.walk(pohon[rel])
                  if isinstance(s, ast.Call) and isinstance(s.func, ast.Attribute)
                  and s.func.attr in ("append", "extend") and isinstance(s.func.value, ast.Name)
                  and s.func.value.id == "catatan")
    tolakan = sum(1 for p in pohon.values() for s in ast.walk(p)
                  if isinstance(s, ast.Call) and _nama_panggilan(s) in ("DiLuarCakupan", "ToolRejection"))
    aturan = sum(1 for rel in _MODUL_ATURAN for s in ast.walk(pohon[rel])
                 if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)) and s.name.endswith("_error"))
    return dict(zip(BATAS_TAMBALAN, (sum(len(_RUJUKAN_KASUS.findall(isi)) for isi in berkas.values()),
                                     koreksi, tolakan, aturan)))


def test_tambalan_per_kasus_tidak_bertambah():
    # Asap #1233, #1322, #1339: 7 dari 15 kasus bolak-balik lulus/gagal tanpa kode yang menyentuhnya. Menambal
    # kasus yang gagal di satu run mengejar keacakan model; angka-angka ini menahan siklus itu.
    lewat = [f"{nama}: {jumlah} > {BATAS_TAMBALAN[nama]}" for nama, jumlah in _ukur_tambalan().items()
             if jumlah > BATAS_TAMBALAN[nama]]
    assert not lewat, (
        "Penanganan khusus bertambah. Hapus kelas kesalahannya (pilihan tertutup di skema tool, jalur dipilih "
        "aplikasi, definisi di katalog), jangan menambal satu kasus. Kelas harus muncul di >= 2 run atau audit "
        "trafik nyata dan punya tes tanpa model. Lihat AGENTS.md bagian Menguji.\n" + "\n".join(lewat))
