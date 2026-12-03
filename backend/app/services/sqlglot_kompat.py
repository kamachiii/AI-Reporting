"""Titik tunggal API sqlglot yang berubah antar-major (review 3.2, sqlglot 26 -> 30).

Semua pemanggil lineage membungkusnya dengan try/except, jadi perubahan API semacam ini gagal diam-diam (metadata
kolom hilang, bukti ringkasan ditolak). Impor lewat modul ini supaya kontraknya diuji di satu tempat
(`tests/test_sqlglot_kompat.py`).

- Sejak sqlglot 30, `lineage()` mewajibkan argumen `schema`. Pemanggil platform melacak lineage tanpa skema, jadi
  pembungkus meneruskan `schema=None` bila tidak diberikan.
- Tanpa skema, sqlglot 30 menolak GROUP BY/ORDER BY/HAVING yang merujuk alias proyeksi ("Cannot resolve 'tahun' due
  to missing source schemas") karena tidak bisa memastikan rujukan itu alias atau kolom sumber. sqlglot 26 memperlakukan
  rujukan tak berkualifikasi yang sama dengan alias sebagai alias. Pembungkus mengulang lineage pada salinan SQL dengan
  rujukan alias itu diganti ekspresinya, sama dengan perilaku lama. Ekspresi proyeksi tidak berubah.
- sqlglot 30 mem-parse `a IS NOT NULL`, `a NOT LIKE`, dan `a NOT ILIKE` sebagai node positif dengan `negate=True`,
  sedangkan sqlglot 26 (dan seluruh gerbang platform) memakai `Not(Is(...))`/`Not(Like(...))`. Tanpa normalisasi,
  pemeriksa yang membaca `exp.Like` sebagai filter positif akan menerima `NOT LIKE` (mis. filter tasklist). Parser
  sqlglot dibungkus sekali (`pasang_normalisasi_parser`) supaya setiap jalur parse menghasilkan bentuk lama, dan
  generator mencetak SQL yang sama dengan sebelumnya (`NOT x IS NULL`).
- sqlglot 30 mempertahankan quote identifier sumber di nama node lineage (`models."nama"`), sedangkan sqlglot 26
  hanya memberi quote bila perlu (`models.nama`, tetapi `m."Nama"`). Nama node dinormalkan ke bentuk lama.
"""
from __future__ import annotations

import re

import sqlglot
from sqlglot import exp
from sqlglot.errors import OptimizeError
from sqlglot.lineage import lineage as _lineage
from sqlglot.parser import Parser

_BAGIAN_QUOTE_TAK_PERLU = re.compile(r'"([a-z_][a-z0-9_]*)"')
_KLAUSA_RUJUKAN_ALIAS = ("group", "order", "having")


def _nama_tanpa_quote_berlebih(nama: str) -> str:
    return _BAGIAN_QUOTE_TAK_PERLU.sub(r"\1", nama)


def perluas_rujukan_alias(pohon: exp.Expression) -> exp.Expression:
    """Salinan pohon dengan kolom tak berkualifikasi di GROUP BY/ORDER BY/HAVING yang sama dengan alias proyeksi
    SELECT-nya sendiri diganti ekspresi alias itu."""
    salinan = pohon.copy()
    for select in list(salinan.find_all(exp.Select)):
        alias = {s.alias: s.this for s in select.selects if isinstance(s, exp.Alias) and s.alias}
        if not alias:
            continue
        for kunci in _KLAUSA_RUJUKAN_ALIAS:
            klausa = select.args.get(kunci)
            if klausa is None:
                continue
            for kolom in list(klausa.find_all(exp.Column)):
                if kolom.table or kolom.name not in alias or kolom.find_ancestor(exp.Select) is not select:
                    continue
                kolom.replace(alias[kolom.name].copy())
    return salinan


def sumber_sebagai_with(pohon: exp.Expression, sumber: dict) -> exp.Expression:
    """Salinan pohon dengan `sources` lineage dipasang sebagai CTE di depan WITH miliknya sendiri.

    Dengan argumen `sources`, sqlglot 30 tidak lagi mengkualifikasi kolom di badan sumber, jadi daun lineage menjadi
    `Placeholder` (`hpunit`) alih-alih tabel fisik (`untt_pembelian.hpunit`) seperti sqlglot 26. Lineage pada pohon
    WITH lengkap tetap mencapai tabel fisik. Sumber yang namanya sudah didefinisikan WITH pohon itu tidak ditambah.
    """
    salinan = pohon.copy()
    with_lama = salinan.args.get("with_")
    sudah = {cte.alias_or_name for cte in (with_lama.expressions if with_lama else [])}
    tambahan = [exp.CTE(this=(badan.copy() if isinstance(badan, exp.Expression) else sqlglot.parse_one(badan)),
                        alias=exp.TableAlias(this=exp.to_identifier(nama)))
                for nama, badan in sumber.items() if nama not in sudah]
    if not tambahan:
        return salinan
    salinan.set("with_", exp.With(expressions=tambahan + (with_lama.expressions if with_lama else []),
                                  recursive=with_lama.args.get("recursive") if with_lama else None))
    return salinan


def lineage(column, sql, schema=None, **kwargs):
    sumber = kwargs.pop("sources", None)
    if sumber and isinstance(sql, exp.Query):
        sql = sumber_sebagai_with(sql, sumber)
    elif sumber:
        kwargs["sources"] = sumber
    try:
        akar = _lineage(column, sql, schema, **kwargs)
    except OptimizeError as galat:
        if schema or "missing source schemas" not in str(galat):
            raise
        pohon = sql if isinstance(sql, exp.Expression) else sqlglot.parse_one(sql, read=kwargs.get("dialect"))
        akar = _lineage(column, perluas_rujukan_alias(pohon), schema, **kwargs)
    for node in akar.walk():
        if '"' in node.name:
            # Node lineage adalah dataclass beku yang baru dibuat oleh panggilan ini dan belum dipakai di mana pun.
            object.__setattr__(node, "name", _nama_tanpa_quote_berlebih(node.name))
    return akar


def fungsi_peringkat(node) -> str | None:
    """'row_number', 'rank', atau 'dense_rank' untuk fungsi peringkat tanpa argumen; None selain itu.

    sqlglot 26 mem-parse RANK()/DENSE_RANK() sebagai `exp.Anonymous`, sqlglot 30 sebagai `exp.Rank`/`exp.DenseRank`.
    Keduanya dikenali supaya bukti peringkat tidak bergantung pada versi parser.
    """
    if isinstance(node, exp.RowNumber):
        return "row_number"
    if isinstance(node, exp.Anonymous) and node.name.upper() in {"RANK", "DENSE_RANK"}:
        return None if node.expressions else node.name.lower()
    kelas = {"Rank": "rank", "DenseRank": "dense_rank"}.get(type(node).__name__)
    if kelas and not node.expressions:
        return kelas
    return None


_KELAS_NEGASI = (exp.Is, exp.Like, exp.ILike)


def normalkan_negasi(pohon):
    """Ubah predikat ber-`negate` (bentuk sqlglot 30) menjadi `Not(predikat)` (bentuk sqlglot 26)."""
    if not isinstance(pohon, exp.Expression):
        return pohon
    for node in list(pohon.find_all(*_KELAS_NEGASI)):
        if not node.args.get("negate") or node is pohon:
            continue
        positif = node.copy()
        positif.set("negate", None)
        node.replace(exp.Not(this=positif))
    if isinstance(pohon, _KELAS_NEGASI) and pohon.args.get("negate"):
        pohon.set("negate", None)
        return exp.Not(this=pohon)
    return pohon


def pasang_normalisasi_parser() -> None:
    if getattr(Parser, "_dms_normalisasi_negasi", False):
        return
    parse_asli, parse_into_asli = Parser.parse, Parser.parse_into

    def parse(self, raw_tokens, sql=None):
        return [normalkan_negasi(e) for e in parse_asli(self, raw_tokens, sql)]

    def parse_into(self, expression_types, raw_tokens, sql=None):
        return [normalkan_negasi(e) for e in parse_into_asli(self, expression_types, raw_tokens, sql)]

    Parser.parse, Parser.parse_into = parse, parse_into
    Parser._dms_normalisasi_negasi = True


pasang_normalisasi_parser()
