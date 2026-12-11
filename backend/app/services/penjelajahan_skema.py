"""Balasan untuk SQL penjelajahan skema (information_schema/pg_catalog) yang ditolak verifier.

Verifier keamanan tetap menolak SQL ini dan tidak ada yang dieksekusi. Yang berubah hanya umpan balik ke model:
asap #1322 dan #1330 (deepseek-v4.1-flash) menghabiskan dua sampai tiga putaran mencari daftar kolom atau tabel
lewat `information_schema`, karena pesan tolakan tidak memuat jawabannya. Isinya diambil dari skema efektif role
yang sama dengan yang dipakai verifier (dan yang sudah ada di prompt), tanpa tabel_dilarang KB.
"""
from __future__ import annotations

import re

_KATALOG_SISTEM = re.compile(r"\b(?:information_schema|pg_catalog|sys\.(?:columns|tables|objects)|"
                             r"system\.(?:columns|tables)|sqlite_master)\b", re.I)
_LITERAL = re.compile(r"'((?:[^']|'')*)'")
MAKS_TABEL = 12
MAKS_KOLOM = 80


def balasan(sql: str, schema_config: dict | None, kb_forbidden=None) -> str | None:
    """Teks tambahan untuk pesan tolakan, atau None bila SQL bukan penjelajahan skema."""
    if not isinstance(sql, str) or not _KATALOG_SISTEM.search(sql):
        return None
    dilarang = {str(t).lower() for t in (kb_forbidden or [])}
    tabel = {nama: info for nama, info in ((schema_config or {}).get("tables") or {}).items()
             if nama.lower().split(".")[-1] not in dilarang and nama.lower() not in dilarang}
    pendek = {nama.lower().split(".")[-1]: nama for nama in tabel}
    literal = [s.replace("''", "'").lower() for s in _LITERAL.findall(sql)]
    tepat = [pendek[s] for s in literal if s in pendek]
    pola = [s.strip("%") for s in literal if "%" in s and s.strip("%")]
    teks = (" Skema tabel yang diizinkan sudah tercantum di prompt (bagian SKEMA TABEL KUNCI); katalog sistem "
            "tidak perlu dan tidak boleh dijelajah. Tulis SQL dari kolom berikut, atau pakai tanya_katalog untuk "
            "angka dari dataset katalog.")
    if tepat:
        for nama in dict.fromkeys(tepat):
            kolom = [c.get("name") for c in tabel[nama].get("columns") or [] if c.get("name")]
            lebih = f" (+{len(kolom) - MAKS_KOLOM} kolom lain)" if len(kolom) > MAKS_KOLOM else ""
            teks += f"\nKolom {nama}: {', '.join(kolom[:MAKS_KOLOM])}{lebih}."
        return teks
    cocok = [nama for nama in tabel if any(p in nama.lower() for p in pola)] if pola else []
    if cocok:
        # Nama terpendek dulu: tabel transaksi inti (srvt_faktur) sebelum puluhan view turunan (cari_*faktur*).
        urut = sorted(cocok, key=lambda n: (len(n), n))
        return teks + f"\nTabel diizinkan yang cocok: {', '.join(urut[:MAKS_TABEL])}."
    if literal and not pola:
        return teks + "\nTabel yang ditanyakan tidak ada di skema yang diizinkan untuk role ini."
    return teks + f"\nTabel diizinkan: {', '.join(sorted(tabel)[:MAKS_TABEL * 3])}."
