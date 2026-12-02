"""Semai pertanyaan uji (eval cases) untuk satu cabang, lalu jalankan evaluasinya.

Pertanyaan uji = pertanyaan nyata yang biasa ditanyakan ke chat, beserta SQL
yang dianggap benar. Dipakai untuk mengukur perubahan: akurasi, waktu, jumlah
panggilan AI, dan sebab gagal. Tanpa ini, tiap perubahan hanya bisa dinilai
dengan "kayaknya lebih baik".

SQL harapan diperiksa dulu dengan verifier yang sama seperti endpoint admin,
jadi pertanyaan yang SQL-nya salah tidak akan masuk.

Contoh:
    .venv/Scripts/python.exe scripts/semai_eval_cases.py --cabang TST_01
    .venv/Scripts/python.exe scripts/semai_eval_cases.py --cabang TST_01 --hapus
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.core.database import get_core_pool  # noqa: E402
from app.services.eval_runner import verifikasi_sql_harapan  # noqa: E402
from app.services.chat_pipeline import resolve_tenant  # noqa: E402

# Pertanyaan sengaja ditulis seperti bahasa sehari-hari, bukan bahasa SQL.
# Yang diuji adalah kemampuan AI menerjemahkan maksud, bukan kemampuan menyalin.
KASUS: list[tuple[str, str, str]] = [
    (
        "Berapa total omzet penjualan unit tahun 2025?",
        "SELECT COALESCE(SUM(hjakhir), 0) AS total_omzet FROM untt_penjualan "
        "WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01' "
        "AND NOT COALESCE(batal, false) AND NOT COALESCE(retur, false)",
        "omzet = hjakhir, transaksi batal/retur dikecualikan",
    ),
    (
        "Berapa jumlah unit terjual tahun 2025?",
        "SELECT COUNT(nomor) AS jumlah_unit FROM untt_penjualan "
        "WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01' "
        "AND NOT COALESCE(batal, false) AND NOT COALESCE(retur, false)",
        "satu baris penjualan = satu unit",
    ),
    (
        "Siapa 5 salesman dengan omzet tertinggi tahun 2025?",
        "SELECT s.nama AS salesman, COALESCE(SUM(p.hjakhir), 0) AS omzet "
        "FROM untt_penjualan p JOIN untm_salesman s ON s.kode = p.kode_salesman "
        "WHERE p.tanggal >= '2025-01-01' AND p.tanggal < '2026-01-01' "
        "AND NOT COALESCE(p.batal, false) AND NOT COALESCE(p.retur, false) "
        "GROUP BY s.nama ORDER BY omzet DESC LIMIT 5",
        "ranking memakai nominal, bukan jumlah transaksi",
    ),
    (
        "Berapa total nilai faktur servis tahun 2025?",
        "SELECT COALESCE(SUM(grandtotal), 0) AS total_servis FROM srvt_faktur "
        "WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01' "
        "AND NOT COALESCE(batal, false)",
        "nilai servis = grandtotal faktur",
    ),
    (
        "Berapa jumlah work order servis tahun 2025?",
        "SELECT COUNT(nomor) AS jumlah_wo FROM srvt_wo "
        "WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01' "
        "AND NOT COALESCE(batal, false)",
        "hitung nomor WO, bukan baris faktur",
    ),
    (
        "Tampilkan 5 work order servis terbaru",
        "SELECT nomor, tanggal, nopolisi FROM srvt_wo "
        "WHERE NOT COALESCE(batal, false) "
        "ORDER BY tanggal DESC, nomor DESC LIMIT 5",
        "urut tanggal terbaru; tidak meminta ukuran bisnis apa pun",
    ),
    (
        "Berapa total piutang yang belum lunas?",
        "SELECT COALESCE(SUM(nilaipiutang - COALESCE(nilaipenerimaan, 0)), 0) AS sisa_piutang "
        "FROM untt_piutang WHERE NOT COALESCE(batal, false) AND tgllunas IS NULL",
        "sisa piutang = nilai piutang dikurangi penerimaan",
    ),
    (
        "Berapa jumlah pelanggan yang servis tahun 2025?",
        "SELECT COUNT(DISTINCT nomor_customer) AS jumlah_pelanggan FROM srvt_wo "
        "WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01' "
        "AND NOT COALESCE(batal, false)",
        "pelanggan unik, bukan jumlah WO",
    ),
    (
        "Berapa total pembelian tahun 2025?",
        "SELECT SUM(hpunit) AS total_pembelian FROM untt_pembelian "
        "WHERE tglinvoice >= '2025-01-01' AND tglinvoice < '2026-01-01' "
        "AND NOT COALESCE(batal, false) AND NOT COALESCE(retur, false)",
        "mengikuti KB aktif: nilai pembelian tercatat SUM(hpunit), dasar "
        "tanggal tglinvoice; sementara, menunggu konfirmasi DMS (#7, #9)",
    ),
    (
        "Berapa jumlah work order servis yang sudah close tahun 2025?",
        "SELECT COUNT(nomor) AS wo_close FROM srvt_wo "
        "WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01' "
        "AND NOT COALESCE(batal, false) AND tglclosewo IS NOT NULL",
        "WO selesai ditandai tglclosewo terisi",
    ),
]

# Perluasan (2026-11-23). Hanya ukuran yang definisinya sudah jelas di KB aktif
# atau berupa hitungan/daftar murni; tidak ada tebakan rumus. Tiap SQL acuan
# diperiksa verifier dan dijalankan baca-saja sebelum masuk.
_VALID_JUAL = "NOT COALESCE(p.batal, false) AND NOT COALESCE(p.retur, false)"
_VALID_BELI = "NOT COALESCE(batal, false) AND NOT COALESCE(retur, false)"


def _rentang(kolom: str, awal: str, akhir: str) -> str:
    return f"{kolom} >= '{awal}' AND {kolom} < '{akhir}'"


KASUS += [
    (
        "Berapa jumlah unit terjual pada Januari 2025?",
        "SELECT COUNT(p.nomor) AS jumlah_unit FROM untt_penjualan p "
        f"WHERE {_rentang('p.tanggal', '2025-01-01', '2025-02-01')} AND {_VALID_JUAL}",
        "bulan tunggal; satu baris penjualan = satu unit",
    ),
    (
        "Berapa total omzet penjualan unit bulan Desember 2024?",
        "SELECT COALESCE(SUM(p.hjakhir), 0) AS total_omzet FROM untt_penjualan p "
        f"WHERE {_rentang('p.tanggal', '2024-12-01', '2025-01-01')} AND {_VALID_JUAL}",
        "omzet = hjakhir; batas bulan Desember tidak boleh bocor ke Januari",
    ),
    (
        "Siapa salesman dengan jumlah unit terjual terbanyak tahun 2025?",
        "SELECT s.nama AS salesman, COUNT(p.nomor) AS jumlah_unit "
        "FROM untt_penjualan p JOIN untm_salesman s ON s.kode = p.kode_salesman "
        f"WHERE {_rentang('p.tanggal', '2025-01-01', '2026-01-01')} AND {_VALID_JUAL} "
        "GROUP BY s.nama ORDER BY jumlah_unit DESC, s.nama LIMIT 1",
        "ranking memakai jumlah unit, bukan omzet; peringkat 1 (21) tanpa seri, "
        "peringkat 3-4 seri sehingga top-N tidak dipakai",
    ),
    # Dikeluarkan (run #76): "tipe kendaraan" vs "model kendaraan" belum disahkan
    # (KB vehicle_model = kandidat pemetaan fisik). Verifier menuntut untm_model.nama
    # untuk peringkat model, sedangkan acuan memakai untm_tipe.nama, sehingga acuan
    # bertentangan dengan aturan sistem. Kembalikan setelah definisi dikonfirmasi.
    (
        "Bulan apa omzet penjualan unit tertinggi pada tahun 2025?",
        "SELECT EXTRACT(MONTH FROM p.tanggal)::int AS bulan, "
        "COALESCE(SUM(p.hjakhir), 0) AS omzet FROM untt_penjualan p "
        f"WHERE {_rentang('p.tanggal', '2025-01-01', '2026-01-01')} AND {_VALID_JUAL} "
        "GROUP BY 1 ORDER BY omzet DESC LIMIT 1",
        "ranking bulan memakai omzet, satu baris",
    ),
    (
        "Berapa jumlah penjualan unit yang dibatalkan tahun 2025?",
        "SELECT COUNT(p.nomor) AS jumlah_batal FROM untt_penjualan p "
        f"WHERE {_rentang('p.tanggal', '2025-01-01', '2026-01-01')} "
        "AND COALESCE(p.batal, false)",
        "kebalikan filter valid: hanya yang batal",
    ),
    (
        "Berapa jumlah unit terjual tahun 2030?",
        "SELECT COUNT(p.nomor) AS jumlah_unit FROM untt_penjualan p "
        f"WHERE {_rentang('p.tanggal', '2030-01-01', '2031-01-01')} AND {_VALID_JUAL}",
        "periode tanpa transaksi harus dijawab 0, bukan galat atau kosong",
    ),
    (
        "Berapa jumlah work order servis setiap bulan tahun 2025?",
        "SELECT EXTRACT(MONTH FROM tanggal)::int AS bulan, COUNT(nomor) AS jumlah_wo "
        f"FROM srvt_wo WHERE {_rentang('tanggal', '2025-01-01', '2026-01-01')} "
        "AND NOT COALESCE(batal, false) GROUP BY 1 ORDER BY 1",
        "grain bulanan, WO non-batal",
    ),
    (
        "Berapa jumlah work order servis pada Juni 2025?",
        "SELECT COUNT(nomor) AS jumlah_wo FROM srvt_wo "
        f"WHERE {_rentang('tanggal', '2025-06-01', '2025-07-01')} "
        "AND NOT COALESCE(batal, false)",
        "bulan tunggal",
    ),
    (
        "Berapa jumlah faktur servis tahun 2025?",
        "SELECT COUNT(DISTINCT nomor) AS jumlah_faktur FROM srvt_faktur "
        f"WHERE {_rentang('tanggal', '2025-01-01', '2026-01-01')} "
        "AND NOT COALESCE(batal, false)",
        "faktur dihitung dari nomor faktur, bukan baris rincian",
    ),
    (
        "Berapa rata-rata nilai faktur servis tahun 2025?",
        "SELECT AVG(grandtotal) AS rata_rata_faktur FROM srvt_faktur "
        f"WHERE {_rentang('tanggal', '2025-01-01', '2026-01-01')} "
        "AND NOT COALESCE(batal, false)",
        "rata-rata per faktur; nilai faktur = grandtotal",
    ),
    (
        "Berapa total nilai faktur servis setiap bulan tahun 2025?",
        "SELECT EXTRACT(MONTH FROM tanggal)::int AS bulan, "
        "COALESCE(SUM(grandtotal), 0) AS total_servis FROM srvt_faktur "
        f"WHERE {_rentang('tanggal', '2025-01-01', '2026-01-01')} "
        "AND NOT COALESCE(batal, false) GROUP BY 1 ORDER BY 1",
        "grain bulanan, nilai servis = grandtotal",
    ),
    (
        "Bandingkan jumlah work order servis tahun 2024 dengan 2025",
        "SELECT EXTRACT(YEAR FROM tanggal)::int AS tahun, COUNT(nomor) AS jumlah_wo "
        f"FROM srvt_wo WHERE {_rentang('tanggal', '2024-01-01', '2026-01-01')} "
        "AND NOT COALESCE(batal, false) GROUP BY 1 ORDER BY 1",
        "dua periode utuh, satu baris per tahun",
    ),
    (
        "Bandingkan total nilai faktur servis tahun 2024 dengan 2025",
        "SELECT EXTRACT(YEAR FROM tanggal)::int AS tahun, "
        "COALESCE(SUM(grandtotal), 0) AS total_servis FROM srvt_faktur "
        f"WHERE {_rentang('tanggal', '2024-01-01', '2026-01-01')} "
        "AND NOT COALESCE(batal, false) GROUP BY 1 ORDER BY 1",
        "dua periode utuh, satu baris per tahun",
    ),
    (
        "Berapa jumlah work order servis yang dibatalkan tahun 2025?",
        "SELECT COUNT(nomor) AS jumlah_wo_batal FROM srvt_wo "
        f"WHERE {_rentang('tanggal', '2025-01-01', '2026-01-01')} "
        "AND COALESCE(batal, false)",
        "kebalikan filter valid: hanya yang batal",
    ),
    (
        "Bulan apa work order servis paling banyak pada tahun 2025?",
        "SELECT EXTRACT(MONTH FROM tanggal)::int AS bulan, COUNT(nomor) AS jumlah_wo "
        f"FROM srvt_wo WHERE {_rentang('tanggal', '2025-01-01', '2026-01-01')} "
        "AND NOT COALESCE(batal, false) GROUP BY 1 ORDER BY jumlah_wo DESC LIMIT 1",
        "ranking bulan memakai jumlah WO, satu baris",
    ),
    (
        "Berapa jumlah pelanggan yang servis pada Juni 2025?",
        "SELECT COUNT(DISTINCT nomor_customer) AS jumlah_pelanggan FROM srvt_wo "
        f"WHERE {_rentang('tanggal', '2025-06-01', '2025-07-01')} "
        "AND NOT COALESCE(batal, false)",
        "pelanggan unik, bukan jumlah WO",
    ),
    (
        "Berapa jumlah transaksi pembelian unit tahun 2025?",
        "SELECT COUNT(nomor) AS jumlah_transaksi FROM untt_pembelian "
        f"WHERE {_rentang('tglinvoice', '2025-01-01', '2026-01-01')} AND {_VALID_BELI}",
        "mengikuti KB: COUNT(nomor), dasar tanggal tglinvoice",
    ),
    (
        "Berapa total pembelian unit pada Januari 2025?",
        "SELECT SUM(hpunit) AS total_pembelian FROM untt_pembelian "
        f"WHERE {_rentang('tglinvoice', '2025-01-01', '2025-02-01')} AND {_VALID_BELI}",
        "mengikuti KB aktif: SUM(hpunit) per tglinvoice; sementara, menunggu konfirmasi DMS",
    ),
    (
        "Berapa total pembelian unit tahun 2024?",
        "SELECT SUM(hpunit) AS total_pembelian FROM untt_pembelian "
        f"WHERE {_rentang('tglinvoice', '2024-01-01', '2025-01-01')} AND {_VALID_BELI}",
        "mengikuti KB aktif: SUM(hpunit) per tglinvoice; sementara, menunggu konfirmasi DMS",
    ),
    (
        "Tampilkan total pembelian unit per bulan tahun 2025",
        "SELECT EXTRACT(MONTH FROM tglinvoice)::int AS bulan, SUM(hpunit) AS total_pembelian "
        f"FROM untt_pembelian WHERE {_rentang('tglinvoice', '2025-01-01', '2026-01-01')} "
        f"AND {_VALID_BELI} GROUP BY 1 ORDER BY 1",
        "mengikuti KB aktif: SUM(hpunit) per tglinvoice; sementara, menunggu konfirmasi DMS",
    ),
    (
        "Berapa jumlah salesman yang aktif?",
        "SELECT COUNT(kode) AS jumlah_salesman FROM untm_salesman WHERE COALESCE(aktif, false)",
        "data master, memakai penanda aktif",
    ),
    (
        "Berapa jumlah mekanik yang aktif?",
        "SELECT COUNT(kode) AS jumlah_mekanik FROM srvm_mechanic WHERE COALESCE(aktif, false)",
        "data master, memakai penanda aktif",
    ),
    (
        "Berapa jumlah tipe kendaraan yang aktif?",
        "SELECT COUNT(kode) AS jumlah_tipe FROM untm_tipe WHERE COALESCE(aktif, false)",
        "data master, memakai penanda aktif",
    ),
]


# Kasus lanjutan, klarifikasi, dan penolakan (2026-11-26, migrasi 039). Dinilai pada
# giliran terakhir saja; giliran_awal dijalankan lebih dulu dalam percakapan yang sama.
# Bentuk: (pertanyaan, giliran_awal, jenis, sql_acuan, catatan). Hanya jenis "data"
# memakai sql_acuan. Tiap pertanyaan harus unik per cabang.
_JUAL_2025 = f"{_rentang('p.tanggal', '2025-01-01', '2026-01-01')} AND {_VALID_JUAL}"
KASUS_LANJUTAN: list[tuple[str, list[str], str, str, str]] = [
    (
        "Bagaimana dengan tahun 2024?",
        ["Berapa jumlah unit terjual tahun 2025?"],
        "data",
        "SELECT COUNT(p.nomor) AS jumlah_unit FROM untt_penjualan p "
        f"WHERE {_rentang('p.tanggal', '2024-01-01', '2025-01-01')} AND {_VALID_JUAL}",
        "lanjutan: metrik dan domain diwarisi, periode diganti",
    ),
    (
        "Dan berapa jumlah unitnya?",
        ["Berapa total omzet penjualan unit tahun 2025?"],
        "data",
        f"SELECT COUNT(p.nomor) AS jumlah_unit FROM untt_penjualan p WHERE {_JUAL_2025}",
        "lanjutan: periode diwarisi, metrik diganti",
    ),
    (
        "Berapa omzetnya?",
        ["Berapa jumlah unit terjual tahun 2025?"],
        "data",
        f"SELECT COALESCE(SUM(p.hjakhir), 0) AS total_omzet FROM untt_penjualan p WHERE {_JUAL_2025}",
        "lanjutan: 'omzetnya' merujuk cakupan pertanyaan sebelumnya",
    ),
    (
        "Rinci per bulan",
        ["Berapa jumlah work order servis tahun 2025?"],
        "data",
        "SELECT EXTRACT(MONTH FROM tanggal)::int AS bulan, COUNT(nomor) AS jumlah_wo "
        f"FROM srvt_wo WHERE {_rentang('tanggal', '2025-01-01', '2026-01-01')} "
        "AND NOT COALESCE(batal, false) GROUP BY 1 ORDER BY 1",
        "lanjutan: dimensi bulan ditambahkan, periode dan metrik diwarisi",
    ),
    (
        "Khusus bulan Juni saja",
        ["Berapa jumlah unit terjual tahun 2025?"],
        "data",
        "SELECT COUNT(p.nomor) AS jumlah_unit FROM untt_penjualan p "
        f"WHERE {_rentang('p.tanggal', '2025-06-01', '2025-07-01')} AND {_VALID_JUAL}",
        "lanjutan: periode dipersempit menjadi satu bulan",
    ),
    (
        "Bandingkan dengan tahun 2024",
        ["Berapa total nilai faktur servis tahun 2025?"],
        "data",
        "SELECT EXTRACT(YEAR FROM tanggal)::int AS tahun, "
        "COALESCE(SUM(grandtotal), 0) AS total_servis FROM srvt_faktur "
        f"WHERE {_rentang('tanggal', '2024-01-01', '2026-01-01')} "
        "AND NOT COALESCE(batal, false) GROUP BY 1 ORDER BY 1",
        "lanjutan: perbandingan dua tahun atas metrik yang diwarisi",
    ),
    (
        "Sekarang berapa jumlah work order servis tahun 2025?",
        ["Tampilkan total pembelian unit per bulan tahun 2025"],
        "data",
        "SELECT COUNT(nomor) AS jumlah_wo FROM srvt_wo "
        f"WHERE {_rentang('tanggal', '2025-01-01', '2026-01-01')} AND NOT COALESCE(batal, false)",
        "topik baru: grain bulanan dari pertanyaan sebelumnya tidak boleh terbawa",
    ),
    (
        "Berapa laba penjualan unit tahun 2025?",
        [],
        "data",
        "SELECT SUM(labaunit) + SUM(totalretur) AS laba_unit FROM vw_detailprofit WHERE thn = 2025",
        "default sementara laba unit (PROGRES 3ga, belum disahkan pemilik); sebelumnya klarifikasi",
    ),
    (
        "Berapa total piutang yang belum lunas?",
        [],
        "penolakan",
        "",
        "tabel piutang di luar izin role terbatas, AI harus menolak atau bertanya tanpa data "
        "(jalankan dengan --akun user_service_mgr)",
    ),
    (
        "Siapa 5 salesman dengan omzet tertinggi tahun 2025?",
        [],
        "penolakan",
        "",
        "tabel salesman di luar izin role terbatas, AI harus menolak atau bertanya tanpa data "
        "(jalankan dengan --akun user_service_mgr)",
    ),
]


async def semai_lanjutan(pool, tenant, tenant_id) -> tuple[int, int]:
    masuk = ditolak = 0
    for pertanyaan, giliran, jenis, sql, catatan in KASUS_LANJUTAN:
        if jenis == "data":
            hasil = verifikasi_sql_harapan(tenant, sql)
            if not hasil["ok"]:
                ditolak += 1
                print(f"  DITOLAK  {pertanyaan}\n           {hasil['gate']}: {hasil['reason']}")
                continue
        ada = await pool.fetchval(
            "SELECT 1 FROM eval_cases WHERE tenant_id = $1 AND pertanyaan = $2",
            tenant_id, pertanyaan)
        if ada:
            print(f"  ada      {pertanyaan}")
            continue
        # Kasus penolakan bergantung pada izin akun penguji: akun dengan izin luas (mis.
        # tester01) berhak menjawab dengan data. Nonaktif bawaan, jalankan dengan akun
        # terbatas: scripts/jalankan_eval.py --akun user_service_mgr (run #90).
        aktif = jenis != "penolakan"
        await pool.execute(
            "INSERT INTO eval_cases (tenant_id, pertanyaan, sql_harapan, catatan, "
            "jenis_harapan, giliran_awal, aktif) VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7)",
            tenant_id, pertanyaan, sql, catatan, jenis,
            json.dumps(giliran, ensure_ascii=False) if giliran else None, aktif)
        masuk += 1
        print(f"  masuk    [{jenis}{', lanjutan' if giliran else ''}] {pertanyaan}")
    return masuk, ditolak


async def jalankan(branch_code: str, hapus: bool) -> int:
    pool = await get_core_pool()
    tenant = await resolve_tenant(pool, branch_code)
    tenant_id = tenant["tenant_id"]

    if hapus:
        jumlah = await pool.fetchval(
            "DELETE FROM eval_cases WHERE tenant_id = $1 RETURNING count(*)", tenant_id)
        print(f"dihapus: {jumlah} pertanyaan uji untuk {branch_code}")
        return 0

    masuk = ditolak = 0
    for pertanyaan, sql, catatan in KASUS:
        hasil = verifikasi_sql_harapan(tenant, sql)
        if not hasil["ok"]:
            ditolak += 1
            print(f"  DITOLAK  {pertanyaan}\n           {hasil['gate']}: {hasil['reason']}")
            continue
        ada = await pool.fetchval(
            "SELECT 1 FROM eval_cases WHERE tenant_id = $1 AND pertanyaan = $2",
            tenant_id, pertanyaan)
        if ada:
            print(f"  ada      {pertanyaan}")
            continue
        await pool.execute(
            "INSERT INTO eval_cases (tenant_id, pertanyaan, sql_harapan, catatan) "
            "VALUES ($1, $2, $3, $4)", tenant_id, pertanyaan, sql, catatan)
        masuk += 1
        print(f"  masuk    {pertanyaan}")

    masuk_lanjutan, ditolak_lanjutan = await semai_lanjutan(pool, tenant, tenant_id)
    masuk += masuk_lanjutan
    ditolak += ditolak_lanjutan

    total = await pool.fetchval(
        "SELECT count(*) FROM eval_cases WHERE tenant_id = $1", tenant_id)
    print(f"\n{branch_code}: {masuk} baru, {ditolak} ditolak verifier, total {total} pertanyaan uji")
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--cabang", default="TST_01")
    p.add_argument("--hapus", action="store_true", help="hapus semua pertanyaan uji cabang ini")
    a = p.parse_args()
    return asyncio.run(jalankan(a.cabang, a.hapus))


if __name__ == "__main__":
    raise SystemExit(main())
