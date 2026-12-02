"""Ringkasan beberapa putaran eval: rentang lulus, per kategori, dan kasus yang goyah.

Satu putaran golden set bervariasi beberapa kasus antar jalankan (PROGRES 3fu: 31-36 dari 38).
Selisih satu-dua kasus antar perubahan tidak dapat dibaca tanpa mengulang. Modul ini murni:
menerima `detail` tiap putaran dari `eval_runner.jalankan_eval` dan tidak menyentuh database.
"""
from __future__ import annotations

LULUS = frozenset({"persis", "semantik"})
TANPA_KATEGORI = "tanpa_kategori"


def _lulus(kasus: dict) -> bool:
    return kasus.get("status") in LULUS


def ringkas_ulangan(putaran: list[list[dict]]) -> dict:
    """Gabungkan detail beberapa putaran.

    Hasil:
      putaran: jumlah putaran
      total: rentang tingkat lulus antar putaran (min, maks, rata-rata, per putaran)
      kategori: per kategori, rentang yang sama
      kasus: per id kasus, berapa kali lulus dari berapa kali dijalankan
      goyah: id kasus yang kadang lulus kadang gagal
    """
    per_putaran: list[float] = []
    kategori: dict[str, list[float]] = {}
    kasus: dict[int, dict] = {}
    for detail in putaran:
        if not detail:
            continue
        per_putaran.append(sum(_lulus(k) for k in detail) / len(detail))
        per_kat: dict[str, list[bool]] = {}
        for k in detail:
            nama = k.get("kategori") or TANPA_KATEGORI
            per_kat.setdefault(nama, []).append(_lulus(k))
            catat = kasus.setdefault(k["id"], {"id": k["id"], "pertanyaan": k.get("pertanyaan"),
                                               "kategori": nama, "lulus": 0, "jalan": 0, "alasan_gagal": []})
            catat["jalan"] += 1
            if _lulus(k):
                catat["lulus"] += 1
            elif k.get("alasan"):
                catat["alasan_gagal"].append(str(k["alasan"])[:160])
        for nama, nilai in per_kat.items():
            kategori.setdefault(nama, []).append(sum(nilai) / len(nilai))
    return {
        "putaran": len(per_putaran),
        "total": _rentang(per_putaran),
        "kategori": {nama: _rentang(nilai) for nama, nilai in sorted(kategori.items())},
        "kasus": sorted(kasus.values(), key=lambda c: c["id"]),
        "goyah": [c["id"] for c in sorted(kasus.values(), key=lambda c: c["id"])
                  if 0 < c["lulus"] < c["jalan"]],
    }


def _rentang(nilai: list[float]) -> dict:
    if not nilai:
        return {"min": None, "maks": None, "rata": None, "per_putaran": []}
    return {"min": round(min(nilai), 4), "maks": round(max(nilai), 4),
            "rata": round(sum(nilai) / len(nilai), 4), "per_putaran": [round(n, 4) for n in nilai]}
