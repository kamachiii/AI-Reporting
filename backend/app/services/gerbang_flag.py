"""Gerbang makna: "yang <flag>" berarti saring, bukan kelompokkan per flag.

Eval TST_01 kasus 44 (run #1109): "Berapa jumlah tipe kendaraan yang aktif?" dijawab
`SELECT aktif, COUNT(*) FROM untm_tipe GROUP BY aktif`, yaitu rincian per status, bukan jumlah yang aktif.
Aturannya sempit: hanya bila kata setelah "yang" sama persis dengan nama kolom yang dikelompokkan di SELECT
terluar, kolom itu tidak disaring di WHERE, dan pertanyaan tidak menyebut kebalikannya ("tidak aktif",
"nonaktif"), yang justru meminta perbandingan per status.
"""
from __future__ import annotations

import re

from sqlglot import exp

_YANG = re.compile(r"\byang\s+(?:masih\s+|sedang\s+|sudah\s+)?([a-z_]+)\b", re.I)


def flag_dikelompokkan_error(sql: str, question: str | None) -> str | None:
    kata = {m.group(1).casefold() for m in _YANG.finditer(question or "")}
    if not kata:
        return None
    from app.services.database_source import current_dialect
    from app.services.sql_analysis import parse_analysis
    try:
        tree = parse_analysis(sql, read=current_dialect())
    except Exception:  # gerbang makna lain melaporkan SQL yang tidak bisa diurai
        return None
    for select in _select_terluar(tree):
        group = select.args.get("group")
        if not group:
            continue
        disaring = {c.name.casefold() for c in (select.args.get("where") or exp.Where()).find_all(exp.Column)}
        for g in group.expressions:
            for kolom in g.find_all(exp.Column):
                nama = kolom.name.casefold()
                if nama in kata and nama not in disaring and not re.search(
                        rf"\b(?:tidak|tak|bukan|non)[\s-]?{re.escape(nama)}\b", question or "", re.I):
                    return (f"Pertanyaan meminta yang {nama} saja: saring dengan WHERE pada kolom {kolom.name}, "
                            f"bukan mengelompokkan hasil per {kolom.name}.")
    return None



def _select_terluar(tree: exp.Expression) -> list[exp.Select]:
    # Salinan kecil `result_shape_guard._outer_select_branches`; modul ini tidak mengimpor gerbang besar itu
    # supaya tidak menambah siklus impor (agen -> gerbang_flag).
    if isinstance(tree, exp.Select):
        return [tree]
    if isinstance(tree, exp.SetOperation):
        return _select_terluar(tree.this) + _select_terluar(tree.expression)
    if isinstance(tree, (exp.Subquery, exp.Paren)):
        return _select_terluar(tree.this)
    return []
