"""Isi status kesehatan untuk run eval lama yang belum dinilai (kolom kesehatan NULL).

Bawaan hanya MELIHAT (dry-run). Tambahkan --terapkan untuk menulis ke database. Hanya run
engine vanna sejak tanggal --sejak yang disentuh, karena format alasan kegagalan run yang jauh
lebih lama bisa berbeda dan membuat penilaian menyesatkan. Hanya baris NULL yang diisi, jadi
aman diulang dan tidak menimpa penilaian yang sudah ada.

PERINGATAN: penilai mengenali pesan kegagalan layanan AI, kuota, dan generasi seperti pada run
sejak 2026-11-27. Run sebelumnya (mis. #78-#93) memuat kegagalan setup lain (database tenant mati,
salah akun, kuota habis dengan teks berbeda) yang tidak dikenali dan akan dinilai "sah" secara
keliru. Jangan mengisi run sebelum tanggal itu.

Contoh:
    .venv/Scripts/python.exe scripts/isi_kesehatan_run.py --sejak 2026-11-27
    .venv/Scripts/python.exe scripts/isi_kesehatan_run.py --sejak 2026-11-27 --terapkan

--hitung-ulang ikut menilai ulang run yang sudah bernilai, dan hanya menulis yang statusnya
berubah. Pakai setelah ambang penilai diubah (mis. ambang run kecil, PROGRES 3fs).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import get_core_pool  # noqa: E402
from app.services.eval_runner import nilai_kesehatan_run  # noqa: E402


def hitung_pembaruan(baris: list[dict]) -> list[tuple[int, str]]:
    """Daftar (id run, status baru) untuk baris yang detail-nya berupa daftar kasus.

    Baris yang statusnya sudah sama dengan penilaian baru dilewati, jadi aman dipakai pada baris
    yang sudah bernilai (--hitung-ulang). Baris tanpa kunci `kesehatan` dianggap belum bernilai.
    """
    hasil = []
    for r in baris:
        detail = r["detail"]
        if isinstance(detail, str):
            detail = json.loads(detail)
        if not isinstance(detail, list) or not detail:
            continue
        status = nilai_kesehatan_run(detail)["status"]
        if r.get("kesehatan") != status:
            hasil.append((r["id"], status))
    return hasil


async def jalankan(sejak: date, terapkan: bool, hitung_ulang: bool = False) -> int:
    pool = await get_core_pool()
    kondisi = "" if hitung_ulang else "kesehatan IS NULL AND "
    baris = await pool.fetch(
        "SELECT id, kesehatan, detail FROM eval_runs WHERE " + kondisi +
        "engine = 'vanna' AND created_at >= $1 ORDER BY id", sejak)
    pembaruan = hitung_pembaruan([dict(r) for r in baris])
    lama = {r["id"]: r["kesehatan"] for r in baris}
    for run_id, status in pembaruan:
        print(f"#{run_id}: {lama.get(run_id)} -> {status}")
    kata = "diubah" if hitung_ulang else "diisi"
    print(f"{len(pembaruan)} run {kata if terapkan else 'akan ' + kata + ' (dry-run)'}")
    if terapkan:
        for run_id, status in pembaruan:
            # Pada isian pertama hanya baris NULL; pada hitung ulang cukup mencocokkan id.
            await pool.execute(
                "UPDATE eval_runs SET kesehatan = $1 WHERE id = $2" +
                ("" if hitung_ulang else " AND kesehatan IS NULL"), status, run_id)
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--sejak", required=True, help="tanggal awal (YYYY-MM-DD) run yang diisi")
    p.add_argument("--terapkan", action="store_true", help="tulis ke database (bawaan: hanya lihat)")
    p.add_argument("--hitung-ulang", action="store_true",
                   help="nilai ulang juga run yang sudah bernilai; hanya status yang berubah ditulis")
    a = p.parse_args()
    return asyncio.run(jalankan(date.fromisoformat(a.sejak), a.terapkan, a.hitung_ulang))


if __name__ == "__main__":
    raise SystemExit(main())
