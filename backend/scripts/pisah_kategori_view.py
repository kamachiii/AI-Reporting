"""Pecah kategori `view/*` menjadi sub-kategori per domain dan subjek.

Latar: `view/cari` berisi 259 tabel dan `view/layar` 671, sehingga satu role
yang butuh satu layar ikut mendapat ratusan tabel. Skrip ini membuat
sub-kategori (mis. `view/cari/keuangan/piutang`) lalu memindahkan objeknya.

Bawaan: simulasi. Tambahkan `--terapkan` untuk menulis, dan
`--kembalikan` untuk memulihkan dari tabel cadangan `kategori_objek_bak_036`.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from collections import Counter
from pathlib import Path

import asyncpg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.services.kategori_view_domain import jalur_baru  # noqa: E402

NAMA = {
    "service": "Servis", "unit": "Unit", "keuangan": "Keuangan", "stok": "Stok",
    "sdm": "SDM", "sistem": "Sistem", "umum": "Umum", "lain": "Lainnya",
    "piutang": "Piutang", "hutang": "Hutang", "pajak": "Pajak", "jurnal": "Jurnal",
    "kas-bank": "Kas & Bank", "pembayaran": "Pembayaran", "part": "Part",
    "bahan": "Bahan", "wo": "Work Order", "asuransi-klaim": "Asuransi & Klaim",
    "booking": "Booking", "master": "Master", "pembayaran-faktur": "Pembayaran & Faktur",
    "spk": "SPK", "kredit-leasing": "Kredit & Leasing", "penjualan": "Penjualan",
    "master-unit": "Master Unit", "pembelian": "Pembelian", "penerimaan": "Penerimaan",
    "transfer": "Transfer", "opname": "Opname",
}


def opsi_koneksi() -> dict:
    # Kata kunci, bukan DSN: password ber-@ / % / : tetap tersambung.
    from app.core.database import opsi_koneksi_core
    return opsi_koneksi_core()


def nama_kategori(kode: str) -> str:
    segmen = kode.split("/")[-1]
    return NAMA.get(segmen, segmen.replace("-", " ").title())


async def rencana(conn) -> tuple[dict[str, int], Counter]:
    rows = await conn.fetch(
        """SELECT k.kode, ko.objek_tabel FROM kategori_objek ko
           JOIN kategori k ON k.id = ko.kategori_id
           WHERE k.kode LIKE 'view/%' AND ko.objek_tipe IN ('tabel','view')""")
    tujuan: dict[str, int] = {}
    hitung: Counter = Counter()
    for r in rows:
        jalur = jalur_baru(r["kode"], r["objek_tabel"])
        hitung[jalur] += 1
    for jalur in hitung:
        bagian = jalur.split("/")
        for i in range(3, len(bagian) + 1):
            tujuan["/".join(bagian[:i])] = 0
    return tujuan, hitung


async def pastikan_kategori(conn, kode: str) -> int:
    ada = await conn.fetchval("SELECT id FROM kategori WHERE kode = $1", kode)
    if ada:
        return ada
    induk = kode.rsplit("/", 1)[0] if kode.count("/") else None
    induk_id = await pastikan_kategori(conn, induk) if induk else None
    return await conn.fetchval(
        """INSERT INTO kategori (kode, nama, deskripsi, parent_id, urutan, is_active)
           VALUES ($1, $2, 'Pemecahan kategori view per domain', $3, 0, TRUE)
           RETURNING id""", kode, nama_kategori(kode), induk_id)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--terapkan", action="store_true")
    parser.add_argument("--kembalikan", action="store_true")
    arg = parser.parse_args()
    conn = await asyncpg.connect(**opsi_koneksi())
    try:
        if arg.kembalikan:
            ada = await conn.fetchval("SELECT to_regclass('kategori_objek_bak_036')")
            if not ada:
                print("Tidak ada tabel cadangan kategori_objek_bak_036.")
                return
            async with conn.transaction():
                await conn.execute("UPDATE kategori_objek ko SET kategori_id = b.kategori_id "
                                   "FROM kategori_objek_bak_036 b WHERE ko.id = b.id")
                await conn.execute("DELETE FROM kategori WHERE kode LIKE 'view/%/%'")
            print("Dipulihkan dari cadangan; kategori view/*/* dihapus.")
            return
        tujuan, hitung = await rencana(conn)
        print(f"total objek: {sum(hitung.values())} | daun baru: {len(hitung)} | "
              f"kategori baru: {len(tujuan)}")
        for jalur, jumlah in sorted(hitung.items(), key=lambda x: -x[1])[:12]:
            print(f"  {jalur:36} {jumlah:5}")
        if not arg.terapkan:
            print("Simulasi selesai. Jalankan dengan --terapkan untuk menulis.")
            return
        async with conn.transaction():
            await conn.execute("DROP TABLE IF EXISTS kategori_objek_bak_036")
            await conn.execute("CREATE TABLE kategori_objek_bak_036 AS "
                               "SELECT * FROM kategori_objek")
            id_baru = {j: await pastikan_kategori(conn, j) for j in tujuan}
            pindah = 0
            for r in await conn.fetch(
                    """SELECT ko.id, ko.objek_tabel, k.kode FROM kategori_objek ko
                       JOIN kategori k ON k.id = ko.kategori_id
                       WHERE k.kode LIKE 'view/%' AND ko.objek_tipe IN ('tabel','view')"""):
                jalur = jalur_baru(r["kode"], r["objek_tabel"])
                await conn.execute("UPDATE kategori_objek SET kategori_id = $1 WHERE id = $2",
                                   id_baru[jalur], r["id"])
                pindah += 1
        print(f"Selesai: {pindah} objek dipindah ke {len(id_baru)} daun baru.")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())