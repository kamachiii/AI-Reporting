"""Impor katalog kategori + pemetaan objek keluarga Otobitz.

Sumber data: berkas JSON pemetaan (hasil panen skema 3 database + aturan
first-match). Berkas ini tidak dilacak git (memuat struktur skema sumber): taruh
di data/kategori/pemetaan-otobitz.json (diabaikan git) atau tunjuk lewat
`--file` / env `PEMETAAN_KATEGORI_FILE`. Sifat impor IDEMPOTENT:
  - kategori dicocokkan lewat `kode` (yang sudah ada tidak diubah),
  - objek/kolom memakai ON CONFLICT sehingga impor ulang tidak menggandakan.

Mode aman: TANPA `--terapkan` skrip hanya menghitung (dry-run).
Contoh:
  backend/.venv/Scripts/python.exe scripts/import_kategori.py
  backend/.venv/Scripts/python.exe scripts/import_kategori.py --terapkan
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from app.core.database import get_core_pool  # noqa: E402
from app.services import kategori_akses as svc  # noqa: E402

DATA = Path(os.environ.get("PEMETAAN_KATEGORI_FILE")
            or BASE / "data" / "kategori" / "pemetaan-otobitz.json")
CHUNK = 1500


def muat_data(path: Path) -> dict:
    with path.open(encoding="utf-8") as berkas:
        return json.load(berkas)


async def pastikan_kategori(pool, daftar: list[dict], terapkan: bool,
                            user_id: int | None) -> dict[str, int]:
    peta = {row["kode"]: row["id"] for row in await svc.muat_pohon(pool)}
    dibuat = 0
    direncanakan: set[str] = set()
    for node in daftar:
        kode = node["kode"]
        if kode in peta or kode in direncanakan:
            continue
        induk = node.get("parent")
        induk_id = peta.get(induk) if induk else None
        if induk and induk_id is None and induk not in direncanakan:
            raise SystemExit(f"Induk '{induk}' untuk '{kode}' belum ada.")
        if terapkan:
            row = await svc.buat_kategori(
                pool, kode=kode, nama=node["nama"],
                deskripsi="Impor pemetaan Otobitz", parent_id=induk_id,
                urutan=0, user_id=user_id)
            peta[kode] = row["id"]
        else:
            peta.setdefault(kode, -1)
        direncanakan.add(kode)
        dibuat += 1
    return peta, dibuat


async def sumber_id(pool, sumber: dict) -> int:
    baris = await pool.fetchrow(
        "SELECT id FROM db_connections WHERE is_active = TRUE "
        "AND db_engine = $1 AND db_name = $2 ORDER BY id LIMIT 1",
        sumber["db_engine"], sumber["db_name"])
    if not baris:
        raise SystemExit(
            f"Koneksi {sumber['db_engine']}/{sumber['db_name']} tidak ditemukan.")
    return baris["id"]


async def impor_sumber(pool, sumber: dict, peta: dict[str, int],
                       terapkan: bool, user_id: int | None) -> dict:
    db_id = await sumber_id(pool, sumber)
    kelompok_objek: dict[str, list[dict]] = defaultdict(list)
    for o in sumber["objek"]:
        kelompok_objek[o["kategori"]].append(
            {"tipe": o["tipe"], "tabel": o["tabel"], "kolom": None})
    kelompok_kolom: dict[str, list[dict]] = defaultdict(list)
    for k in sumber["kolom"]:
        kelompok_kolom[k["kategori"]].append(
            {"tipe": "kolom", "tabel": k["tabel"], "kolom": k["kolom"]})

    ringkas = {"kunci": sumber["kunci"], "db_connection_id": db_id,
               "objek": len(sumber["objek"]), "kolom": len(sumber["kolom"]),
               "diminta": 0, "masuk": 0}
    for _label, kelompok in (("objek", kelompok_objek),
                             ("kolom", kelompok_kolom)):
        for kode, daftar in sorted(kelompok.items()):
            kategori_id = peta.get(kode)
            if kategori_id is None:
                raise SystemExit(f"Kategori '{kode}' tidak dikenal.")
            if not terapkan:
                ringkas["diminta"] += len(daftar)
                continue
            for awal in range(0, len(daftar), CHUNK):
                potongan = daftar[awal:awal + CHUNK]
                hasil = await svc.tetapkan_objek(
                    pool, db_connection_id=db_id, kategori_id=kategori_id,
                    objek_list=potongan, user_id=user_id, ganti=False)
                ringkas["diminta"] += hasil["diminta"]
                ringkas["masuk"] += hasil["dipetakan"]
    return ringkas


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, default=DATA)
    parser.add_argument("--terapkan", action="store_true",
                        help="tulis ke database (tanpa ini hanya dry-run)")
    parser.add_argument("--user-id", type=int, default=None,
                        help="id admin sistem untuk kolom created_by")
    args = parser.parse_args()

    if not args.file.is_file():
        raise SystemExit(f"Berkas pemetaan tidak ditemukan: {args.file}. Tunjuk lewat --file atau env "
                         "PEMETAAN_KATEGORI_FILE (berkas ini tidak dilacak git).")
    data = muat_data(args.file)
    pool = await get_core_pool()
    peta, dibuat = await pastikan_kategori(
        pool, data["kategori"], args.terapkan, args.user_id)
    print(f"kategori: {len(data['kategori'])} total, {dibuat} "
          f"{'dibuat' if args.terapkan else 'akan dibuat'}")
    for sumber in data["sumber"]:
        ringkas = await impor_sumber(pool, sumber, peta, args.terapkan,
                                     args.user_id)
        print(f"{ringkas['kunci']:6s} sumber={ringkas['db_connection_id']:>3} "
              f"objek={ringkas['objek']:>5} kolom={ringkas['kolom']:>5} "
              f"diminta={ringkas['diminta']:>5} masuk={ringkas['masuk']:>5}")
        if args.terapkan:
            cek = await svc.ringkasan_sumber(pool, ringkas["db_connection_id"])
            print(f"       sisa belum dipetakan: {cek['belum_dipetakan']}")
    if not args.terapkan:
        print("DRY-RUN: tidak ada perubahan. Tambahkan --terapkan untuk menulis.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
