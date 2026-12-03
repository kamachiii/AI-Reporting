"""Uji siklus migrasi naik -> turun -> naik pada database SEKALI PAKAI.

Menjalankan setiap `*_rollback.sql` dari migrasi terbaru ke terlama, membuang catatannya dari `_migrations`,
lalu menerapkan ulang semua migrasi lewat runner init_db. Gagal bila ada rollback hilang/rusak atau migrasi
tidak dapat diterapkan ulang setelah rollback.

Hanya untuk database lokal/CI yang boleh dihancurkan: host wajib localhost dan nama database wajib diberikan
eksplisit lewat argumen (dicocokkan dengan CORE_DB_NAME) supaya tidak salah sasaran ke core pengembangan.

    CORE_DB_NAME=ci_uji python scripts/uji_siklus_migrasi.py ci_uji
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncpg  # noqa: E402

import init_db  # noqa: E402
from app.core.database import opsi_koneksi_core  # noqa: E402


def daftar_migrasi() -> list[str]:
    return sorted(f for f in os.listdir(init_db.MIGRATIONS_DIR)
                  if f.endswith(".sql") and not f.endswith("_rollback.sql"))


async def utama(target: str) -> int:
    opsi = opsi_koneksi_core()
    if opsi["host"] not in {"localhost", "127.0.0.1"} or opsi["database"] != target:
        print(f"[TOLAK] Hanya untuk database lokal sekali pakai yang disebut eksplisit (diminta {target!r}).")
        return 2
    conn = await asyncpg.connect(**opsi)
    try:
        diterapkan = {r["filename"] for r in await conn.fetch("SELECT filename FROM _migrations")}
        for nama in reversed(daftar_migrasi()):
            if nama not in diterapkan:
                continue
            rollback = os.path.join(init_db.MIGRATIONS_DIR, nama.replace(".sql", "_rollback.sql"))
            if not os.path.exists(rollback):
                print(f"[GAGAL] Rollback tidak ada untuk {nama}")
                return 1
            sql = init_db._read_sql_file(rollback).replace("\r", "")
            async with conn.transaction():
                for stmt in init_db.pecah_sql(sql):
                    await conn.execute(stmt)
                await conn.execute("DELETE FROM _migrations WHERE filename = $1", nama)
            print(f"[TURUN] {nama}")
        await init_db.run_migrations(conn)
        sisa = set(daftar_migrasi()) - {r["filename"] for r in await conn.fetch("SELECT filename FROM _migrations")}
        if sisa:
            print(f"[GAGAL] Migrasi tidak diterapkan ulang: {sorted(sisa)}")
            return 1
        print(f"[OK] Siklus naik-turun-naik untuk {len(daftar_migrasi())} migrasi.")
        return 0
    finally:
        await conn.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(asyncio.run(utama(sys.argv[1])))
