"""Satukan kolom sensitif ke kategori tabelnya (migrasi 038).

Sebelumnya kolom sensitif hidup di pohon sendiri (`kol`, `kol/bank`, ...). Admin
melihat dua daftar untuk satu pekerjaan, dan satu role bisa punya kategori kolom
tanpa punya kategori tabelnya — pemberian yang tidak membuka data apa pun.

Aturan baru (keputusan pemilik, 2026-11-19): kolom ikut kategori tabelnya.
Mencentang kategori tabel berarti membuka tabel itu beserta kolomnya, jadi tidak
ada lagi kategori kolom terpisah dan tidak ada lagi "kolom menunggu topik".

Setiap kolom dipindah ke kategori yang memuat tabelnya. Pemetaan ini tunggal:
1.878 tabel pemilik kolom masing-masing berada di tepat satu kategori topik.

Bawaan: simulasi. `--terapkan` menulis, `--kembalikan` memulihkan dari tabel
cadangan `*_bak_038`.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

import asyncpg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import settings  # noqa: E402

KOLOM = ("SELECT ko.id, ko.objek_tabel, k.kode FROM kategori_objek ko "
         "JOIN kategori k ON k.id = ko.kategori_id "
         "WHERE k.kode LIKE 'kol%' AND ko.objek_tipe = 'kolom' "
         "ORDER BY k.kode, ko.objek_tabel")


def opsi_koneksi() -> dict:
    # Kata kunci, bukan DSN: password ber-@ / % / : tetap tersambung.
    from app.core.database import opsi_koneksi_core
    return opsi_koneksi_core()


async def rencana(conn):
    """(tujuan_per_objek, tanpa_tujuan, sebaran) tanpa menulis apa pun."""
    baris = await conn.fetch(
        """SELECT ko.id, ko.objek_tabel, k.kode,
                  (SELECT t.kategori_id FROM kategori_objek t
                     JOIN kategori kt ON kt.id = t.kategori_id
                    WHERE t.objek_tipe IN ('tabel','view')
                      AND t.db_connection_id = ko.db_connection_id
                      AND t.objek_tabel = ko.objek_tabel
                      AND kt.kode NOT LIKE 'kol%'
                    LIMIT 1) AS tujuan
             FROM kategori_objek ko JOIN kategori k ON k.id = ko.kategori_id
            WHERE k.kode LIKE 'kol%' AND ko.objek_tipe = 'kolom'""")
    pindah = [r for r in baris if r["tujuan"] is not None]
    tanpa = [r for r in baris if r["tujuan"] is None]
    sebaran: dict[int, int] = {}
    for r in pindah:
        sebaran[r["tujuan"]] = sebaran.get(r["tujuan"], 0) + 1
    return pindah, tanpa, sebaran


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--terapkan", action="store_true")
    parser.add_argument("--kembalikan", action="store_true")
    arg = parser.parse_args()
    conn = await asyncpg.connect(**opsi_koneksi())
    try:
        if arg.kembalikan:
            ada = await conn.fetchval("SELECT to_regclass('kategori_objek_bak_038')")
            if not ada:
                print("Tidak ada tabel cadangan kategori_objek_bak_038.")
                return
            async with conn.transaction():
                await conn.execute(
                    "UPDATE kategori_objek ko SET kategori_id = b.kategori_id "
                    "FROM kategori_objek_bak_038 b WHERE ko.id = b.id")
                await conn.execute(
                    "INSERT INTO kategori (id, kode, nama, deskripsi, parent_id, urutan, is_active) "
                    "SELECT id, kode, nama, deskripsi, parent_id, urutan, is_active "
                    "FROM kategori_bak_038 ON CONFLICT (id) DO NOTHING")
                await conn.execute(
                    "INSERT INTO role_kategori (role, company_code, branch_code, kategori_id, efek, created_by) "
                    "SELECT role, company_code, branch_code, kategori_id, efek, created_by "
                    "FROM role_kategori_bak_038 ON CONFLICT DO NOTHING")
                for tabel in ("kategori", "kategori_objek", "role_kategori"):
                    await conn.execute(
                        f"SELECT setval(pg_get_serial_sequence('{tabel}', 'id'), "
                        f"COALESCE((SELECT max(id) FROM {tabel}), 1))")
            print("Dipulihkan dari cadangan 038.")
            return

        pindah, tanpa, sebaran = await rencana(conn)
        kode_asal = await conn.fetch(
            "SELECT kode FROM kategori WHERE kode LIKE 'kol%' ORDER BY kode")
        izin_kolom = await conn.fetchval(
            "SELECT count(*) FROM role_kategori rk JOIN kategori k ON k.id = rk.kategori_id "
            "WHERE k.kode LIKE 'kol%'")
        print(f"objek kolom: {len(pindah) + len(tanpa)} | bisa dipindah: {len(pindah)} | "
              f"tanpa kategori tabel: {len(tanpa)}")
        print(f"kategori kol yang akan dihapus: {len(kode_asal)} | "
              f"baris hak role yang menyasar kolom: {izin_kolom}")
        print(f"kategori tujuan: {len(sebaran)}")
        for r in tanpa[:5]:
            print("  tanpa tujuan:", r["kode"], r["objek_tabel"])
        if not arg.terapkan:
            print("Simulasi selesai. Jalankan dengan --terapkan untuk menulis.")
            return
        if tanpa:
            print("Dibatalkan: masih ada kolom tanpa kategori tabel.")
            return

        async with conn.transaction():
            for nama, sql in (
                    ("kategori_objek_bak_038", "SELECT * FROM kategori_objek"),
                    ("kategori_bak_038",
                     "SELECT * FROM kategori WHERE kode LIKE 'kol%'"),
                    ("role_kategori_bak_038",
                     "SELECT rk.* FROM role_kategori rk JOIN kategori k ON k.id = rk.kategori_id "
                     "WHERE k.kode LIKE 'kol%'")):
                await conn.execute(f"DROP TABLE IF EXISTS {nama}")
                await conn.execute(f"CREATE TABLE {nama} AS {sql}")
            pindah_n = await conn.execute(
                """WITH target AS (
                       SELECT ko.id AS objek_id,
                              (SELECT t.kategori_id FROM kategori_objek t
                                 JOIN kategori kt ON kt.id = t.kategori_id
                                WHERE t.objek_tipe IN ('tabel','view')
                                  AND t.db_connection_id = ko.db_connection_id
                                  AND t.objek_tabel = ko.objek_tabel
                                  AND kt.kode NOT LIKE 'kol%'
                                LIMIT 1) AS baru
                         FROM kategori_objek ko JOIN kategori k ON k.id = ko.kategori_id
                        WHERE k.kode LIKE 'kol%' AND ko.objek_tipe = 'kolom')
                   UPDATE kategori_objek ko SET kategori_id = target.baru
                     FROM target WHERE ko.id = target.objek_id AND target.baru IS NOT NULL""")
            await conn.execute(
                "DELETE FROM role_kategori WHERE kategori_id IN "
                "(SELECT id FROM kategori WHERE kode LIKE 'kol%')")
            await conn.execute(
                "DELETE FROM kategori WHERE kode LIKE 'kol/%'")
            await conn.execute("DELETE FROM kategori WHERE kode = 'kol'")
            print("Selesai:", pindah_n)
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())