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
    """Daftar (id run, status) untuk baris yang detail-nya berupa daftar kasus."""
    hasil = []
    for r in baris:
        detail = r["detail"]
        if isinstance(detail, str):
            detail = json.loads(detail)
        if not isinstance(detail, list) or not detail:
            continue
        hasil.append((r["id"], nilai_kesehatan_run(detail)["status"]))
    return hasil


async def jalankan(sejak: date, terapkan: bool) -> int:
    pool = await get_core_pool()
    baris = await pool.fetch(
        "SELECT id, detail FROM eval_runs WHERE kesehatan IS NULL AND engine = 'vanna' "
        "AND created_at >= $1 ORDER BY id", sejak)
    pembaruan = hitung_pembaruan([dict(r) for r in baris])
    for run_id, status in pembaruan:
        print(f"#{run_id}: {status}")
    print(f"{len(pembaruan)} run {'diisi' if terapkan else 'akan diisi (dry-run)'}")
    if terapkan:
        for run_id, status in pembaruan:
            await pool.execute(
                "UPDATE eval_runs SET kesehatan = $1 WHERE id = $2 AND kesehatan IS NULL",
                status, run_id)
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--sejak", required=True, help="tanggal awal (YYYY-MM-DD) run yang diisi")
    p.add_argument("--terapkan", action="store_true", help="tulis ke database (bawaan: hanya lihat)")
    a = p.parse_args()
    return asyncio.run(jalankan(date.fromisoformat(a.sejak), a.terapkan))


if __name__ == "__main__":
    raise SystemExit(main())
