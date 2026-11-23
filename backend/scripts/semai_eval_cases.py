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
