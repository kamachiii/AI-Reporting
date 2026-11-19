"""Turunkan pemetaan kategori untuk sumber yang belum dipetakan.

Sumber acuan: koneksi yang sudah punya pemetaan lengkap (17, 43, 44).
Sumber target: koneksi aktif yang masih 0 terpetakan (20, 23, 24).

Aturan:
  1. Nama tabel dicocokkan tanpa peduli huruf besar/kecil terhadap acuan.
     Bila beberapa acuan berbeda, dipilih kategori yang paling sering muncul.
  2. Kolom dicocokkan per (tabel, kolom) terhadap acuan; bila tidak ada,
     kolom mengikuti kategori tabelnya (keputusan "kolom ikut tabelnya").
  3. Tabel/kolom yang tidak dikenali masuk kategori `sys/teknis` — kategori
     yang tidak diberikan ke role mana pun, jadi tetap tertutup.

Bawaan hanya menghitung (dry-run). Tambahkan --terapkan untuk menulis.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from app.core.database import get_core_pool  # noqa: E402
from app.services import kategori_akses as svc  # noqa: E402
from app.services.kategori_pohon import katalog_tabel_sumber, ringkasan_sumber  # noqa: E402

ACUAN = (17, 43, 44)
TARGET = (20, 23, 24)
FALLBACK_KODE = "sys/teknis"
CHUNK = 1500


async def peta_acuan(pool) -> tuple[dict[str, int], dict[tuple[str, str], int]]:
    """Peta nama tabel -> kategori_id dan (tabel, kolom) -> kategori_id."""
    baris = await pool.fetch(
        "SELECT lower(objek_tabel) AS tabel, lower(coalesce(objek_kolom, '')) AS kolom, "
        "       objek_tipe, kategori_id FROM kategori_objek WHERE db_connection_id = ANY($1::int[])",
        list(ACUAN))
    suara_tabel: dict[str, Counter] = defaultdict(Counter)
    peta_kolom: dict[tuple[str, str], int] = {}
    for row in baris:
        if row["objek_tipe"] in ("tabel", "view"):
            suara_tabel[row["tabel"]][row["kategori_id"]] += 1
        elif row["objek_tipe"] == "kolom" and row["kolom"]:
            peta_kolom.setdefault((row["tabel"], row["kolom"]), row["kategori_id"])
    peta_tabel = {tabel: suara.most_common(1)[0][0] for tabel, suara in suara_tabel.items()}
    return peta_tabel, peta_kolom


async def rencana_sumber(pool, db_id: int, peta_tabel, peta_kolom, fallback: int):
    katalog = await katalog_tabel_sumber(pool, db_id)
    kelompok: dict[int, list[dict]] = defaultdict(list)
    stat = Counter()
    contoh_asing: list[str] = []
    for nama_lower, info in katalog.items():
        kategori = peta_tabel.get(nama_lower)
        if kategori is None:
            kategori = fallback
            stat["tabel_asing"] += 1
            if len(contoh_asing) < 12:
                contoh_asing.append(info["nama"])
        else:
            stat["tabel_cocok"] += 1
        kelompok[kategori].append({"tipe": info["tipe"], "tabel": info["nama"], "kolom": None})
        for kolom in info["kolom"]:
            kategori_kolom = peta_kolom.get((nama_lower, kolom.lower()), kategori)
            if (nama_lower, kolom.lower()) in peta_kolom:
                stat["kolom_cocok"] += 1
            else:
                stat["kolom_ikut_tabel"] += 1
            kelompok[kategori_kolom].append(
                {"tipe": "kolom", "tabel": info["nama"], "kolom": kolom})
    return katalog, kelompok, stat, contoh_asing


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--terapkan", action="store_true", help="tulis ke database")
    parser.add_argument("--user-id", type=int, default=None)
    parser.add_argument("--sumber", type=int, nargs="*", default=list(TARGET))
    args = parser.parse_args()

    pool = await get_core_pool()
    peta_tabel, peta_kolom = await peta_acuan(pool)
    fallback = await pool.fetchval("SELECT id FROM kategori WHERE kode = $1", FALLBACK_KODE)
    if fallback is None:
        raise SystemExit(f"Kategori fallback {FALLBACK_KODE} tidak ada.")
    print(f"acuan: {len(peta_tabel)} tabel, {len(peta_kolom)} kolom; fallback={FALLBACK_KODE}#{fallback}")

    for db_id in args.sumber:
        katalog, kelompok, stat, asing = await rencana_sumber(
            pool, db_id, peta_tabel, peta_kolom, fallback)
        jumlah_objek = sum(len(v) for v in kelompok.values())
        print(f"\n=== sumber {db_id}: {len(katalog)} tabel, {jumlah_objek} objek "
              f"(cocok {stat['tabel_cocok']} tabel, {stat['tabel_asing']} asing; "
              f"kolom cocok {stat['kolom_cocok']}, ikut tabel {stat['kolom_ikut_tabel']})")
        if asing:
            print(f"    contoh tabel asing: {', '.join(asing)}")
        if not args.terapkan:
            for kategori, daftar in sorted(kelompok.items(), key=lambda x: -len(x[1]))[:5]:
                print(f"    kategori#{kategori}: {len(daftar)} objek")
            continue
        masuk = 0
        for kategori, daftar in kelompok.items():
            for awal in range(0, len(daftar), CHUNK):
                hasil = await svc.tetapkan_objek(
                    pool, db_connection_id=db_id, kategori_id=kategori,
                    objek_list=daftar[awal:awal + CHUNK], user_id=args.user_id, ganti=False)
                masuk += hasil["dipetakan"]
        ringkas = await ringkasan_sumber(pool, db_id)
        print(f"    dipetakan {masuk}; sisa belum dipetakan: {ringkas['belum_dipetakan']}")
    if not args.terapkan:
        print("\nDRY-RUN: tidak ada perubahan. Tambahkan --terapkan untuk menulis.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))