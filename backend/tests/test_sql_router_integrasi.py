"""Review 3.6 (TS-L1): SQL router diperiksa terhadap skema core PostgreSQL nyata.

Tes router lama memakai pool palsu yang mencocokkan potongan string, jadi nama kolom/tabel yang salah tetap lulus.
Di sini setiap SQL di `app/routers` yang dapat disusun tanpa input runtime di-PREPARE pada core DB: PostgreSQL
mengurai, mencocokkan tabel/kolom, dan menyimpulkan tipe parameter tanpa menjalankan query. Semua berjalan di
transaksi yang di-rollback.

SQL yang dapat disusun:
- literal string biasa (termasuk gabungan literal yang berdampingan);
- f-string yang semua sisipannya konstanta string tingkat modul (mis. `_KOLOM_CASE`).

F-string yang menyisipkan nilai runtime (klausa WHERE/SET dinamis) belum tercakup. Jumlahnya per berkas dikunci
`BATAS_DINAMIS`, jadi hanya boleh turun; tujuan 3.6 adalah 100% dengan memindah klausa itu ke bentuk yang dapat
diperiksa atau menguji bentuk dasarnya secara eksplisit.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

AKAR = Path(__file__).resolve().parents[1]
ROUTER = AKAR / "app" / "routers"
_KATA_SQL = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE|WITH)\s", re.I)
_STATUS_PERINTAH = re.compile(r"^(INSERT|UPDATE|DELETE|SELECT)( \d+)+$")

# Berkas -> jumlah f-string SQL dengan sisipan runtime (belum dapat di-PREPARE). Hanya boleh turun.
# SQL router tersusun saat 3.6 dimulai (2026-12-03). Hanya boleh naik.
LANTAI_TERSUSUN = 165

BATAS_DINAMIS = {
    "admin/ai_quotas.py": 1,
    "admin/audit_logs.py": 2,
    "admin/delegasi.py": 1,
    "admin/errors.py": 2,
    "admin/eval.py": 2,
    "admin/global_kb.py": 2,
}


def _konstanta_modul(pohon: ast.Module) -> dict[str, str]:
    hasil = {}
    for node in pohon.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    hasil[t.id] = node.value.value
    return hasil


def _docstring(pohon: ast.Module) -> set[int]:
    hasil = set()
    for node in ast.walk(pohon):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            awal = node.body[0]
            if isinstance(awal, ast.Expr) and isinstance(awal.value, ast.Constant):
                hasil.add(id(awal.value))
    return hasil


def _susun_fstring(node: ast.JoinedStr, konstanta: dict[str, str]) -> str | None:
    bagian = []
    for v in node.values:
        if isinstance(v, ast.Constant):
            bagian.append(v.value)
        elif (isinstance(v, ast.FormattedValue) and isinstance(v.value, ast.Name) and v.value.id in konstanta
              and v.format_spec is None and v.conversion == -1):
            bagian.append(konstanta[v.value.id])
        else:
            return None
    return "".join(bagian)


def kumpulkan_sql_router():
    """Kembalikan (tersusun, dinamis): tersusun = [(berkas, baris, sql)], dinamis = {berkas: jumlah}."""
    tersusun, dinamis = [], {}
    for path in sorted(ROUTER.rglob("*.py")):
        relatif = path.relative_to(ROUTER).as_posix()
        pohon = ast.parse(path.read_text(encoding="utf-8"))
        konstanta, docstring = _konstanta_modul(pohon), _docstring(pohon)
        bagian_fstring = set()
        for node in ast.walk(pohon):
            if isinstance(node, ast.JoinedStr):
                bagian_fstring |= {id(v) for v in node.values}
                teks = "".join(v.value for v in node.values if isinstance(v, ast.Constant))
                if not _KATA_SQL.match(teks):
                    continue
                sql = _susun_fstring(node, konstanta)
                if sql is None:
                    dinamis[relatif] = dinamis.get(relatif, 0) + 1
                else:
                    tersusun.append((relatif, node.lineno, sql))
        for node in ast.walk(pohon):
            if (isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in bagian_fstring
                    and id(node) not in docstring and _KATA_SQL.match(node.value)
                    and not _STATUS_PERINTAH.match(node.value.strip())):
                tersusun.append((relatif, node.lineno, node.value))
    return tersusun, dinamis


@pytest.mark.contract
def test_sql_router_dinamis_tidak_bertambah():
    tersusun, dinamis = kumpulkan_sql_router()
    assert len(tersusun) >= LANTAI_TERSUSUN, "Pengumpul SQL router kehilangan query; periksa pola pemindaian."
    naik = {f: n for f, n in dinamis.items() if n > BATAS_DINAMIS.get(f, 0)}
    assert not naik, (f"F-string SQL dengan sisipan runtime bertambah: {naik}. Susun dari konstanta modul atau "
                      "tambahkan tes integrasi bentuk dasarnya.")
    turun = {f: n for f, n in BATAS_DINAMIS.items() if dinamis.get(f, 0) < n}
    assert not turun, f"Jumlah SQL dinamis turun, perketat BATAS_DINAMIS: {turun} (sekarang {dinamis})."


@pytest.mark.integration
def test_semua_sql_router_tersusun_lolos_prepare_di_skema_core():
    from tests.test_fase1_integrasi import _jalan

    tersusun, _ = kumpulkan_sql_router()

    async def uji(conn):
        gagal = []
        for berkas, baris, sql in tersusun:
            tx = conn.transaction()
            await tx.start()
            try:
                await conn.prepare(sql)
            except Exception as galat:  # noqa: BLE001 - semua galat dilaporkan bersama lokasinya
                gagal.append(f"{berkas}:{baris} {type(galat).__name__}: {galat}")
            finally:
                await tx.rollback()
        return gagal

    gagal = _jalan(uji)
    assert not gagal, "SQL router tidak cocok dengan skema core:\n" + "\n".join(gagal)
