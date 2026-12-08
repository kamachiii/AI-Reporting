"""Kalender kanonik berbasis AST (Fase 1.3).

Gerbang makna dulu mengenali grain dengan regex pada SQL yang dirender ulang. Itu hanya cocok dengan cara
PostgreSQL menulis tanggal: SQL Server merender EXTRACT sebagai `DATEPART(month, x)`, MySQL membungkus kolom dengan
konversi tanggal implisit, ClickHouse memakai `toStartOfMonth`. Modul ini membaca grain dari pohon yang sudah
dikanonikkan (`sql_analysis.kanonikkan`), jadi vonisnya sama di semua dialek.
"""
from __future__ import annotations

import re

from sqlglot import exp

from app.services.sql_analysis import kanonikkan

_TANGGAL_LITERAL = re.compile(r"(\d{4}-\d{2}-\d{2})(?:[ T]00:00:00(?:\.0+)?)?")


def literal_tanggal(teks) -> str | None:
    """'YYYY-MM-DD' atau tengah malamnya ('YYYY-MM-DD 00:00:00', ClickHouse/T-SQL) -> 'YYYY-MM-DD'.

    Jam selain tengah malam bukan batas hari penuh, jadi dikembalikan None.
    """
    m = _TANGGAL_LITERAL.fullmatch(str(teks or "").strip())
    return m.group(1) if m else None

_KONVERSI_TANGGAL = frozenset({"todate", "todate32", "todatetime", "todatetime64"})


def buka_literal(node):
    """Lepas CAST/kurung dan konversi tanggal ClickHouse di atas literal teks.

    `toDateTime64('2023-01-01 00:00:00', 3)` dibaca sqlglot sebagai fungsi anonim, padahal artinya sama dengan
    literal tanggalnya. Hanya bentuk berargumen pertama literal teks yang dibuka; `toDate(kolom)` tetap utuh.
    """
    while True:
        if isinstance(node, (exp.Cast, exp.Paren)):
            node = node.this
            continue
        if (isinstance(node, exp.Anonymous) and str(node.this).lower() in _KONVERSI_TANGGAL
                and node.expressions and isinstance(node.expressions[0], exp.Literal)
                and node.expressions[0].is_string):
            return node.expressions[0]
        return node


_SINONIM_UNIT = {
    "years": "year", "yy": "year", "yyyy": "year", "y": "year",
    "quarters": "quarter", "qq": "quarter", "q": "quarter",
    "months": "month", "mon": "month", "mm": "month", "m": "month",
    "weeks": "week", "wk": "week", "ww": "week", "isoweek": "week",
    "days": "day", "dd": "day", "d": "day",
}
GRAIN = ("year", "quarter", "month", "week", "day")


def _unit(node) -> str | None:
    if node is None:
        return None
    teks = node.name if isinstance(node, (exp.Var, exp.Literal, exp.Identifier, exp.Column)) else node.sql()
    teks = str(teks or "").strip("'\"").lower()
    teks = _SINONIM_UNIT.get(teks, teks)
    return teks if teks in GRAIN else None


def bentuk_kalender(node: exp.Expression) -> set[tuple[str, str]]:
    """Pasangan (jenis, unit) di ekspresi: jenis 'ekstrak' (bagian tanggal, mis. nomor bulan) atau 'potong'
    (tanggal dipotong ke awal unit, mis. awal bulan; tetap membedakan tahun)."""
    if node is None:
        return set()
    hasil = set()
    for n in kanonikkan(node.copy()).walk():
        if isinstance(n, exp.Extract):
            jenis, unit = "ekstrak", _unit(n.this)
        elif isinstance(n, (exp.TimestampTrunc, exp.DateTrunc, exp.DatetimeTrunc, exp.TimeTrunc)):
            jenis, unit = "potong", _unit(n.args.get("unit"))
        else:
            continue
        if unit:
            hasil.add((jenis, unit))
    return hasil


def grain_ekspresi(node: exp.Expression) -> set[str]:
    """Grain kalender yang dibentuk ekspresi: EXTRACT(<unit>) dan potong tanggal (<unit>)."""
    return {unit for _jenis, unit in bentuk_kalender(node)}


def punya_grain(node: exp.Expression, grain: str) -> bool:
    return grain in grain_ekspresi(node)


def _tanpa_cast(node):
    while isinstance(node, (exp.Cast, exp.Paren, exp.TryCast, exp.TsOrDsToDate, exp.TsOrDsToTimestamp)):
        node = node.this
    return node


def sama_dengan_tahun(predikat: exp.Expression, tahun: str) -> bool:
    """True bila predikat berbentuk `<tahun dari tanggal> = <tahun>` di dialek mana pun.

    Mengenali EXTRACT(YEAR ...), YEAR(), toYear(), DATEPART(year, ...) dan potong ke tahun yang dibandingkan
    dengan '<tahun>-01-01'.
    """
    if predikat is None:
        return False
    node = _tanpa_cast(kanonikkan(predikat.copy()))
    if not isinstance(node, exp.EQ):
        return False
    for kiri, kanan in ((node.this, node.expression), (node.expression, node.this)):
        kiri, kanan = _tanpa_cast(kiri), _tanpa_cast(kanan)
        if not isinstance(kanan, exp.Literal):
            continue
        nilai = str(kanan.this).strip()
        if isinstance(kiri, exp.Extract) and _unit(kiri.this) == "year" and nilai == str(tahun):
            return True
        if (isinstance(kiri, (exp.TimestampTrunc, exp.DateTrunc)) and _unit(kiri.args.get("unit")) == "year"
                and nilai.split(" ")[0] == f"{tahun}-01-01"):
            return True
    return False


def bentuk_kalender_kolom(node: exp.Expression) -> set[tuple[str, str, str, str]]:
    """Seperti `bentuk_kalender`, ditambah sumbernya: (jenis, unit, alias_tabel, kolom), huruf kecil.

    Hanya fungsi kalender yang argumennya langsung sebuah kolom (setelah membuang CAST) yang dilaporkan.
    """
    if node is None:
        return set()
    hasil = set()
    for n in kanonikkan(node.copy()).walk():
        if isinstance(n, exp.Extract):
            jenis, unit, arg = "ekstrak", _unit(n.this), n.expression
        elif isinstance(n, (exp.TimestampTrunc, exp.DateTrunc, exp.DatetimeTrunc, exp.TimeTrunc)):
            jenis, unit, arg = "potong", _unit(n.args.get("unit")), n.this
        else:
            continue
        arg = _tanpa_cast(arg)
        if unit and isinstance(arg, exp.Column):
            hasil.add((jenis, unit, (arg.table or "").lower(), (arg.name or "").lower()))
    return hasil


def batas_tanggal(predikat: exp.Expression) -> tuple[str, str, str, str] | None:
    """`kolom <op> '<tanggal>'` -> (op, alias_tabel, kolom, 'YYYY-MM-DD'); op salah satu gte/gt/lt/lte.

    Literal boleh berupa string biasa, CAST/`::date`, atau toDate()/toDateTime() ClickHouse.
    """
    if predikat is None:
        return None
    node = _tanpa_cast(kanonikkan(predikat.copy()))
    ops = {exp.GTE: "gte", exp.GT: "gt", exp.LT: "lt", exp.LTE: "lte"}
    balik = {"gte": "lte", "gt": "lt", "lt": "gt", "lte": "gte"}
    op = ops.get(type(node))
    if op is None:
        return None
    kiri, kanan = _tanpa_cast(node.this), _tanpa_cast(node.expression)
    if isinstance(kanan, exp.Column) and isinstance(kiri, exp.Literal):
        kiri, kanan, op = kanan, kiri, balik[op]
    if not (isinstance(kiri, exp.Column) and isinstance(kanan, exp.Literal) and kanan.is_string):
        return None
    tanggal = str(kanan.this).strip().split(" ")[0].split("T")[0]
    return op, (kiri.table or "").lower(), (kiri.name or "").lower(), tanggal


def kondisi_agregat_bersyarat(node) -> list:
    """Syarat agregat bersyarat ClickHouse: countIf(syarat), sumIf(x, syarat) setara SUM(CASE WHEN syarat ...)."""
    kondisi = [a.this for a in node.find_all(exp.CountIf)]
    return kondisi + [a.expressions[-1] for a in node.find_all(exp.CombinedAggFunc)
                      if str(a.this).lower().endswith("if") and len(a.expressions) >= 2]
