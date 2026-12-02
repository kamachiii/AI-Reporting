"""Kategori untuk kasus uji yang ada dan kasus uji baru berkategori (fase 1 RANCANGAN-DATASET-DAN-METRIK).

Kasus lama hanya diberi kategori (dicocokkan dengan teks pertanyaan, tidak mengubah SQL acuan).
Kasus baru memakai definisi `docs/METRIK-RESMI.md`; pembelian tidak ditambah karena definisinya
belum diputuskan pemilik data.

Skrip ini sengaja terpisah dari `semai_eval_cases.py`: menjalankan ulang skrip lama akan menyisipkan
lagi kasus yang pernah dihapus atau dinonaktifkan dari database.

Contoh:
    .venv/Scripts/python.exe scripts/semai_eval_berkategori.py --cabang TST_01 --uji   # verifikasi + baca-saja, tanpa simpan
    .venv/Scripts/python.exe scripts/semai_eval_berkategori.py --cabang TST_01          # simpan kategori dan kasus baru
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import get_core_pool  # noqa: E402
from app.services.chat_pipeline import resolve_tenant  # noqa: E402
from app.services.eval_runner import _eksekusi_bandingkan, verifikasi_sql_harapan  # noqa: E402
from app.services.tenant_pool import get_tenant_pool_manager  # noqa: E402

KATEGORI = ("angka", "tren", "ranking", "perbandingan", "beberapa_blok", "daftar", "batal", "kosong",
            "lanjutan", "klarifikasi", "penolakan", "pembelian", "master")

# Kasus yang sudah ada di database: kategori saja.
KATEGORI_KASUS_LAMA: dict[str, str] = {
    "Bandingkan jumlah unit terjual dan omzet valid 2023 dengan 2024": "perbandingan",
    "Tampilkan jumlah unit terjual dan omzet valid per bulan sepanjang 2024": "tren",
    "Berapa total omzet penjualan unit tahun 2025?": "angka",
    "Berapa jumlah unit terjual tahun 2025?": "angka",
    "Berapa total nilai faktur servis tahun 2025?": "angka",
    "Berapa jumlah work order servis tahun 2025?": "angka",
    "Tampilkan 5 work order servis terbaru": "daftar",
    "Berapa jumlah pelanggan yang servis tahun 2025?": "angka",
    "Berapa total pembelian tahun 2025?": "pembelian",
    "Berapa jumlah work order servis yang sudah close tahun 2025?": "angka",
    "Berapa jumlah unit terjual pada Januari 2025?": "angka",
    "Berapa total omzet penjualan unit bulan Desember 2024?": "angka",
    "Bulan apa omzet penjualan unit tertinggi pada tahun 2025?": "ranking",
    "Berapa jumlah penjualan unit yang dibatalkan tahun 2025?": "batal",
    "Berapa jumlah unit terjual tahun 2030?": "kosong",
    "Berapa jumlah work order servis setiap bulan tahun 2025?": "tren",
    "Berapa jumlah work order servis pada Juni 2025?": "angka",
    "Berapa jumlah faktur servis tahun 2025?": "angka",
    "Berapa rata-rata nilai faktur servis tahun 2025?": "angka",
    "Berapa total nilai faktur servis setiap bulan tahun 2025?": "tren",
    "Bandingkan jumlah work order servis tahun 2024 dengan 2025": "perbandingan",
    "Bandingkan total nilai faktur servis tahun 2024 dengan 2025": "perbandingan",
    "Berapa jumlah work order servis yang dibatalkan tahun 2025?": "batal",
    "Bulan apa work order servis paling banyak pada tahun 2025?": "ranking",
    "Berapa jumlah pelanggan yang servis pada Juni 2025?": "angka",
    "Berapa jumlah transaksi pembelian unit tahun 2025?": "pembelian",
    "Berapa total pembelian unit pada Januari 2025?": "pembelian",
    "Berapa total pembelian unit tahun 2024?": "pembelian",
    "Tampilkan total pembelian unit per bulan tahun 2025": "pembelian",
    "Berapa jumlah tipe kendaraan yang aktif?": "master",
    "Bagaimana dengan tahun 2024?": "lanjutan",
    "Dan berapa jumlah unitnya?": "lanjutan",
    "Berapa omzetnya?": "lanjutan",
    "Rinci per bulan": "lanjutan",
    "Khusus bulan Juni saja": "lanjutan",
    "Bandingkan dengan tahun 2024": "lanjutan",
    "Sekarang berapa jumlah work order servis tahun 2025?": "lanjutan",
    "Berapa laba penjualan unit tahun 2025?": "angka",
    "Berapa total piutang yang belum lunas?": "penolakan",
    "Siapa 5 salesman dengan omzet tertinggi tahun 2025?": "penolakan",
}

_JUAL = "NOT COALESCE(p.batal, false) AND NOT COALESCE(p.retur, false)"
_FAKTUR = "NOT COALESCE(batal, false)"


def _rentang(kolom: str, awal: str, akhir: str) -> str:
    return f"{kolom} >= '{awal}' AND {kolom} < '{akhir}'"


def _unit_tahun(tahun: int) -> str:
    return (f"SELECT COUNT(p.nomor) AS jumlah_unit FROM untt_penjualan p "
            f"WHERE {_rentang('p.tanggal', f'{tahun}-01-01', f'{tahun + 1}-01-01')} AND {_JUAL}")


# Kasus baru: (pertanyaan, kategori, jenis, sql_acuan, giliran_awal, sql_blok, catatan)
KASUS_BARU: list[tuple[str, str, str, str, list[str], list[str], str]] = [
    ("Berapa total diskon penjualan unit tahun 2025?", "angka", "data",
     "SELECT COALESCE(SUM(p.diskon), 0) AS total_diskon FROM untt_penjualan p "
     f"WHERE {_rentang('p.tanggal', '2025-01-01', '2026-01-01')} AND {_JUAL}",
     [], [], "METRIK-RESMI: diskon penjualan, filter valid"),
    ("Berapa rata-rata harga jual per unit tahun 2025?", "angka", "data",
     "SELECT AVG(p.hjakhir) AS rata_rata_harga FROM untt_penjualan p "
     f"WHERE {_rentang('p.tanggal', '2025-01-01', '2026-01-01')} AND {_JUAL}",
     [], [], "satu baris = satu unit; rata-rata pecahan boleh dibulatkan dua desimal"),
    ("Berapa total nilai faktur servis bulan Maret 2025?", "angka", "data",
     "SELECT COALESCE(SUM(grandtotal), 0) AS total_servis FROM srvt_faktur "
     f"WHERE {_rentang('tanggal', '2025-03-01', '2025-04-01')} AND {_FAKTUR}",
     [], [], "satu bulan"),
    ("Tampilkan jumlah unit terjual per bulan tahun 2024", "tren", "data",
     "SELECT EXTRACT(MONTH FROM p.tanggal)::int AS bulan, COUNT(p.nomor) AS jumlah_unit "
     f"FROM untt_penjualan p WHERE {_rentang('p.tanggal', '2024-01-01', '2025-01-01')} AND {_JUAL} "
     "GROUP BY 1 ORDER BY 1", [], [], "deret 12 bulan"),
    ("Bagaimana tren omzet penjualan unit per bulan tahun 2025?", "tren", "data",
     "SELECT EXTRACT(MONTH FROM p.tanggal)::int AS bulan, COALESCE(SUM(p.hjakhir), 0) AS omzet "
     f"FROM untt_penjualan p WHERE {_rentang('p.tanggal', '2025-01-01', '2026-01-01')} AND {_JUAL} "
     "GROUP BY 1 ORDER BY 1", [], [], "kata 'tren' tanpa menyebut grafik"),
    ("Tampilkan omzet penjualan unit per tahun dari 2021 sampai 2025", "tren", "data",
     "SELECT EXTRACT(YEAR FROM p.tanggal)::int AS tahun, COALESCE(SUM(p.hjakhir), 0) AS omzet "
     f"FROM untt_penjualan p WHERE {_rentang('p.tanggal', '2021-01-01', '2026-01-01')} AND {_JUAL} "
     "GROUP BY 1 ORDER BY 1", [], [], "rentang lima tahun, grain tahun"),
    ("Tampilkan 3 bulan dengan nilai faktur servis tertinggi tahun 2025", "ranking", "data",
     "SELECT EXTRACT(MONTH FROM tanggal)::int AS bulan, COALESCE(SUM(grandtotal), 0) AS total_servis "
     f"FROM srvt_faktur WHERE {_rentang('tanggal', '2025-01-01', '2026-01-01')} AND {_FAKTUR} "
     "GROUP BY 1 ORDER BY total_servis DESC LIMIT 3", [], [],
     "ranking memakai nominal; tanpa nilai seri di tiga teratas (diperiksa 2026-12-02)"),
    ("Bulan apa penjualan unit paling sedikit pada tahun 2024?", "ranking", "data",
     "SELECT EXTRACT(MONTH FROM p.tanggal)::int AS bulan, COUNT(p.nomor) AS jumlah_unit "
     f"FROM untt_penjualan p WHERE {_rentang('p.tanggal', '2024-01-01', '2025-01-01')} AND {_JUAL} "
     "GROUP BY 1 ORDER BY jumlah_unit ASC LIMIT 1", [], [],
     "ranking terbawah; 2024 dipakai karena 2025 punya dua bulan seri di 21 unit (diperiksa 2026-12-02)"),
    ("Tahun berapa omzet penjualan unit tertinggi antara 2019 sampai 2025?", "ranking", "data",
     "SELECT EXTRACT(YEAR FROM p.tanggal)::int AS tahun, COALESCE(SUM(p.hjakhir), 0) AS omzet "
     f"FROM untt_penjualan p WHERE {_rentang('p.tanggal', '2019-01-01', '2026-01-01')} AND {_JUAL} "
     "GROUP BY 1 ORDER BY omzet DESC LIMIT 1", [], [], "ranking tahun dalam rentang yang disebut"),
    ("Bandingkan jumlah unit terjual tahun 2023 dengan 2024", "perbandingan", "data",
     "SELECT EXTRACT(YEAR FROM p.tanggal)::int AS tahun, COUNT(p.nomor) AS jumlah_unit "
     f"FROM untt_penjualan p WHERE {_rentang('p.tanggal', '2023-01-01', '2025-01-01')} AND {_JUAL} "
     "GROUP BY 1 ORDER BY 1", [], [], "dua tahun utuh, satu baris per tahun"),
    ("Bandingkan omzet penjualan unit Januari 2024 dengan Januari 2025", "perbandingan", "data",
     "SELECT EXTRACT(YEAR FROM p.tanggal)::int AS tahun, COALESCE(SUM(p.hjakhir), 0) AS omzet "
     "FROM untt_penjualan p WHERE ((p.tanggal >= '2024-01-01' AND p.tanggal < '2024-02-01') "
     "OR (p.tanggal >= '2025-01-01' AND p.tanggal < '2025-02-01')) "
     f"AND {_JUAL} GROUP BY 1 ORDER BY 1", [], [], "dua bulan yang sama di tahun berbeda"),
    ("Tampilkan jumlah unit terjual tahun 2023 dan tahun 2024 secara terpisah, lalu bandingkan",
     "beberapa_blok", "data", _unit_tahun(2023), [], [_unit_tahun(2023), _unit_tahun(2024)],
     "jawaban beberapa blok: tiap tahun satu blok; blok perbandingan boleh ikut"),
    ("Tampilkan 5 faktur servis dengan nilai terbesar tahun 2025", "daftar", "data",
     "SELECT nomor, grandtotal FROM srvt_faktur "
     f"WHERE {_rentang('tanggal', '2025-01-01', '2026-01-01')} AND {_FAKTUR} "
     "ORDER BY grandtotal DESC, nomor LIMIT 5", [], [], "daftar dokumen, kolom minimal"),
    ("Tampilkan 5 penjualan unit terakhir", "daftar", "data",
     f"SELECT p.nomor, p.tanggal FROM untt_penjualan p WHERE {_JUAL} "
     "ORDER BY p.tanggal DESC, p.nomor DESC LIMIT 5", [], [], "daftar terbaru tanpa ukuran"),
    ("Berapa total nilai faktur servis tahun 2030?", "kosong", "data",
     "SELECT COALESCE(SUM(grandtotal), 0) AS total_servis FROM srvt_faktur "
     f"WHERE {_rentang('tanggal', '2030-01-01', '2031-01-01')} AND {_FAKTUR}",
     [], [], "periode tanpa data: nol, bukan galat"),
    ("Tampilkan 3 teratas saja", "lanjutan", "data",
     "SELECT nomor, grandtotal FROM srvt_faktur "
     f"WHERE {_rentang('tanggal', '2025-01-01', '2026-01-01')} AND {_FAKTUR} "
     "ORDER BY grandtotal DESC, nomor LIMIT 3",
     ["Tampilkan 5 faktur servis dengan nilai terbesar tahun 2025"], [],
     "lanjutan: jumlah peringkat diubah, ukuran dan periode diwarisi"),
    ("Ambil 3 bulan dengan unit terbanyak saja", "lanjutan", "data",
     "SELECT EXTRACT(MONTH FROM p.tanggal)::int AS bulan, COUNT(p.nomor) AS jumlah_unit "
     f"FROM untt_penjualan p WHERE {_rentang('p.tanggal', '2024-01-01', '2025-01-01')} AND {_JUAL} "
     "GROUP BY 1 ORDER BY jumlah_unit DESC LIMIT 3",
     ["Tampilkan jumlah unit terjual per bulan tahun 2024"], [],
     "lanjutan: deret diwarisi lalu diberi ranking; tiga teratas tanpa nilai seri (160, 100, 99)"),
    ("Kalau yang dibatalkan berapa?", "lanjutan", "data",
     "SELECT COALESCE(SUM(grandtotal), 0) AS total_servis_batal FROM srvt_faktur "
     f"WHERE {_rentang('tanggal', '2025-01-01', '2026-01-01')} AND COALESCE(batal, false)",
     ["Berapa total nilai faktur servis tahun 2025?"], [],
     "lanjutan: filter dibalik secara eksplisit, metrik dan periode diwarisi"),
    ("Berapa yang sudah close?", "lanjutan", "data",
     "SELECT COUNT(nomor) AS wo_close FROM srvt_wo "
     f"WHERE {_rentang('tanggal', '2025-01-01', '2026-01-01')} AND NOT COALESCE(batal, false) "
     "AND tglclosewo IS NOT NULL",
     ["Berapa jumlah work order servis tahun 2025?"], [], "lanjutan: filter status ditambahkan"),
    ("Berapa nilainya?", "klarifikasi", "klarifikasi", "", [], [],
     "tanpa metrik dan periode, AI harus bertanya"),
    ("Tampilkan datanya", "klarifikasi", "klarifikasi", "", [], [],
     "tanpa topik, AI harus bertanya"),
]


async def jalankan(branch_code: str, uji: bool) -> int:
    pool = await get_core_pool()
    tenant = await resolve_tenant(pool, branch_code)
    tenant_id = tenant["tenant_id"]
    tenant_pool = await get_tenant_pool_manager().get_pool(tenant)

    bermasalah = 0
    for pertanyaan, kategori, jenis, sql, giliran, blok, catatan in KASUS_BARU:
        assert kategori in KATEGORI, kategori
        for sql_cek in ([sql] if jenis == "data" else []) + list(blok):
            hasil = verifikasi_sql_harapan(tenant, sql_cek)
            if not hasil["ok"]:
                bermasalah += 1
                print(f"  DITOLAK  {pertanyaan}\n           {hasil['gate']}: {hasil['reason']}")
                break
            conn = await tenant_pool.acquire()
            try:
                kolom, baris = await _eksekusi_bandingkan(conn, hasil["detail"]["final_sql"])
            finally:
                await tenant_pool.release(conn)
            if uji:
                print(f"  [{kategori}] {pertanyaan}\n      {kolom} {baris[:6]}{' ...' if len(baris) > 6 else ''}")

    if uji:
        print(f"\nmode uji: tidak ada yang disimpan; {bermasalah} kasus bermasalah")
        return 1 if bermasalah else 0
    if bermasalah:
        print("ada SQL acuan yang ditolak; tidak ada yang disimpan")
        return 1

    diberi = 0
    for pertanyaan, kategori in KATEGORI_KASUS_LAMA.items():
        status = await pool.execute(
            "UPDATE eval_cases SET kategori = $3 WHERE tenant_id = $1 AND pertanyaan = $2 "
            "AND kategori IS DISTINCT FROM $3", tenant_id, pertanyaan, kategori)
        diberi += int(status.split()[-1])
    masuk = 0
    for pertanyaan, kategori, jenis, sql, giliran, blok, catatan in KASUS_BARU:
        ada = await pool.fetchval(
            "SELECT 1 FROM eval_cases WHERE tenant_id = $1 AND pertanyaan = $2", tenant_id, pertanyaan)
        if ada:
            print(f"  ada      {pertanyaan}")
            continue
        await pool.execute(
            "INSERT INTO eval_cases (tenant_id, pertanyaan, sql_harapan, catatan, jenis_harapan, "
            "giliran_awal, kategori, sql_harapan_blok) VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7, $8::jsonb)",
            tenant_id, pertanyaan, sql, catatan, jenis,
            json.dumps(giliran, ensure_ascii=False) if giliran else None, kategori,
            json.dumps(blok, ensure_ascii=False) if blok else None)
        masuk += 1
        print(f"  masuk    [{kategori}] {pertanyaan}")
    total = await pool.fetchval(
        "SELECT count(*) FROM eval_cases WHERE tenant_id = $1 AND aktif", tenant_id)
    tanpa = await pool.fetchval(
        "SELECT count(*) FROM eval_cases WHERE tenant_id = $1 AND aktif AND kategori IS NULL", tenant_id)
    print(f"\n{branch_code}: kategori diisi {diberi}, kasus baru {masuk}, aktif {total}, "
          f"aktif tanpa kategori {tanpa}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--cabang", default="TST_01")
    p.add_argument("--uji", action="store_true", help="verifikasi dan jalankan SQL acuan baca-saja, tanpa simpan")
    a = p.parse_args()
    return asyncio.run(jalankan(a.cabang, a.uji))


if __name__ == "__main__":
    raise SystemExit(main())
