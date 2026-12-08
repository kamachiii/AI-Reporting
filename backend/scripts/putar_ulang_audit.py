"""Putar ulang SQL audit cabang ke gerbang saat ini, tanpa model (Fase 1, uji penerimaan).

Dua bagian:
  1. Kasus penerimaan: SQL tetap dengan putusan yang diharapkan (lolos/ditolak) pada skema asli cabang.
     Kasus yang meleset membuat skrip keluar dengan kode 1.
  2. Audit: setiap SQL kandidat dari `audit_logs` cabang diputar ulang lewat verifier keamanan dan gerbang makna;
     putusan sekarang dibandingkan dengan putusan saat audit direkam.

Semua akses baca-saja: core DB untuk audit/skema, database tenant hanya bila `--jalankan` (angka kasus penerimaan).

    .venv/Scripts/python.exe scripts/putar_ulang_audit.py --cabang LCL_CH_02 --akun adminOp --jalankan
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from korpus_gerbang import kandidat_dari_audit  # noqa: E402

VALID_JUAL = "batal = false AND Retur = false"
TAHUN_2023 = "tanggal >= toDate('2023-01-01') AND tanggal < toDate('2024-01-01')"

# (nama, pertanyaan, sql, harapan_lolos). Nama fisik ClickHouse apa adanya (huruf campuran).
KASUS_LCL_CH_02 = [
    ("penjualan 2023 tanpa filter batal/retur (SQL audit #19407)", "Penjualan tahun 2023",
     "SELECT toYear(tanggal) AS tahun, count() AS jumlah_transaksi, COALESCE(sum(hjakhir), 0) AS total_nilai "
     "FROM UntT_Penjualan WHERE tanggal >= '2023-01-01 00:00:00' AND tanggal < '2024-01-01 00:00:00' "
     "GROUP BY tahun ORDER BY tahun", False),
    ("penjualan 2023 transaksi valid", "Penjualan tahun 2023",
     "SELECT toYear(tanggal) AS tahun, count() AS jumlah_transaksi, COALESCE(sum(hjakhir), 0) AS total_nilai "
     f"FROM UntT_Penjualan WHERE tanggal >= '2023-01-01 00:00:00' AND tanggal < '2024-01-01 00:00:00' "
     f"AND {VALID_JUAL} GROUP BY tahun ORDER BY tahun", True),
    ("penjualan bulanan 2023 valid (toStartOfMonth)", "Penjualan per bulan tahun 2023",
     "SELECT toStartOfMonth(tanggal) AS bulan, count() AS jumlah_transaksi, COALESCE(sum(hjakhir), 0) AS total "
     f"FROM UntT_Penjualan WHERE {TAHUN_2023} AND {VALID_JUAL} GROUP BY bulan ORDER BY bulan", True),
    # toYYYYMM di luar profil fungsi ClickHouse verifier keamanan: ditolak di sana, bukan di gerbang makna.
    ("penjualan bulanan 2023 (toYYYYMM, di luar profil keamanan)", "Penjualan per bulan tahun 2023",
     "SELECT toYYYYMM(tanggal) AS bulan, count() AS jumlah_transaksi, COALESCE(sum(hjakhir), 0) AS total "
     f"FROM UntT_Penjualan WHERE {TAHUN_2023} AND {VALID_JUAL} GROUP BY bulan ORDER BY bulan", False),
    ("penjualan bulanan 2023 tanpa filter", "Penjualan per bulan tahun 2023",
     "SELECT toStartOfMonth(tanggal) AS bulan, count() AS jumlah_transaksi, COALESCE(sum(hjakhir), 0) AS total "
     f"FROM UntT_Penjualan WHERE {TAHUN_2023} GROUP BY bulan ORDER BY bulan", False),
    ("penjualan bulanan 2023 tanpa grain bulan", "Penjualan per bulan tahun 2023",
     "SELECT count() AS jumlah_transaksi, COALESCE(sum(hjakhir), 0) AS total "
     f"FROM UntT_Penjualan WHERE {TAHUN_2023} AND {VALID_JUAL}", False),
    ("pembelian semua tahun tanpa batal (SQL audit #19411)", "Pembelian tahun 2023",
     "SELECT toYear(tglinvoice) AS tahun, count() AS jumlah_pembelian FROM UntT_Pembelian "
     "GROUP BY tahun ORDER BY tahun", False),
    # Definisi pembelian valid mengecualikan batal dan Retur; tanpa Retur ditolak walau datanya kebetulan sama.
    ("pembelian 2023 tanpa filter Retur", "Pembelian tahun 2023",
     "SELECT toYear(tglinvoice) AS tahun, count() AS jumlah_pembelian FROM UntT_Pembelian "
     "WHERE tglinvoice >= '2023-01-01 00:00:00' AND tglinvoice < '2024-01-01 00:00:00' AND batal = false "
     "GROUP BY tahun", False),
    ("pembelian 2023 valid", "Pembelian tahun 2023",
     "SELECT toYear(tglinvoice) AS tahun, count() AS jumlah_pembelian FROM UntT_Pembelian "
     "WHERE tglinvoice >= '2023-01-01 00:00:00' AND tglinvoice < '2024-01-01 00:00:00' "
     "AND batal = false AND Retur = false GROUP BY tahun", True),
    # Frasa relatif ditulis sebagai rentang literal dari zona data tenant (Fase 1.4).
    ("penjualan bulanan tahun berjalan dengan rentang literal", "Penjualan per bulan tahun 2026",
     "SELECT toStartOfMonth(tanggal) AS bulan, count() AS jumlah_transaksi FROM UntT_Penjualan "
     f"WHERE tanggal >= toDate('2026-01-01') AND tanggal < toDate('2027-01-01') AND {VALID_JUAL} "
     "GROUP BY bulan ORDER BY bulan", True),
]

KASUS = {"LCL_CH_02": KASUS_LCL_CH_02}


def putusan(sql: str, pertanyaan: str, konteks, schema: dict, kb_forbidden, kebijakan) -> tuple[bool, str]:
    from app.services.agen.vanna_agen import periksa_makna_sql
    from app.services.sql_guard import verify_sql
    v = verify_sql(sql, schema, kb_forbidden=kb_forbidden)
    if not v["ok"]:
        return False, f"keamanan/{v.get('gate')}: {str(v.get('reason'))[:110]}"
    try:
        r = periksa_makna_sql(v["detail"]["final_sql"], pertanyaan, konteks, {"tables": schema.get("tables") or {}},
                              kebijakan_status=kebijakan)
    except Exception as e:  # gerbang yang meledak = tolak (fail-closed), dilaporkan
        return False, f"galat gerbang: {type(e).__name__}: {e}"
    return (r is None), ("" if r is None else str(r.get("reason") or "")[:140])


async def main(cabang: str, akun: str, jalankan: bool) -> int:
    from app.core.database import get_core_pool
    from app.services.chat_pipeline import resolve_tenant
    from app.services.database_source import _tenant, current_dialect, source_from_tenant, source_scope
    from app.services.eval_runner import _eksekusi_bandingkan, ambil_pengguna_eval
    from app.services.sql_guard import verify_sql
    from app.services.tenant_pool import get_tenant_pool_manager
    from app.services.vanna_engine import _sc_berperan

    pool = await get_core_pool()
    user_id = await pool.fetchval("SELECT id FROM users WHERE username = $1", akun)
    if user_id is None:
        print(f"akun '{akun}' tidak ditemukan")
        return 1
    pengguna = await ambil_pengguna_eval(pool, user_id, cabang)
    tenant = await resolve_tenant(pool, cabang)
    token = _tenant.set(tenant)
    try:
        with source_scope(source_from_tenant(tenant)):
            schema, kb_forbidden, *_ = await _sc_berperan(pool, tenant, pengguna)
            kebijakan = None
            try:
                from app.services.agen.vanna_agen import _kebijakan_status_katalog
                from app.services.katalog_runtime import muat_katalog_runtime
                katalog = await muat_katalog_runtime(pool, tenant.get("db_connection_id"),
                                                     schema.get("tables") or {}, current_dialect())
                kebijakan = _kebijakan_status_katalog(katalog)
            except Exception as e:  # katalog opsional; gerbang cadangan tetap diuji
                print(f"kebijakan katalog tidak dimuat: {type(e).__name__}")
            print(f"cabang {cabang}, engine {schema.get('db_engine')}, {len(schema.get('tables') or {})} tabel, "
                  f"kebijakan katalog: {'ada' if kebijakan else 'tidak ada'}")

            tpool = await get_tenant_pool_manager().get_pool(tenant) if jalankan else None
            meleset = 0
            print("\n1. Kasus penerimaan")
            for nama, tanya, sql, harap in KASUS.get(cabang, []):
                ok, alasan = putusan(sql, tanya, None, schema, kb_forbidden, kebijakan)
                tanda = "OK " if ok == harap else "MELESET"
                meleset += ok != harap
                print(f"  [{tanda}] {nama}: {'lolos' if ok else 'ditolak'} (harapan {'lolos' if harap else 'ditolak'})")
                if alasan:
                    print(f"          alasan: {alasan}")
                if tpool is not None and "GROUP BY tahun" in sql:
                    v = verify_sql(sql, schema, kb_forbidden=kb_forbidden)
                    if v["ok"]:
                        conn = await tpool.acquire()
                        try:
                            _k, baris = await _eksekusi_bandingkan(conn, v["detail"]["final_sql"])
                        finally:
                            await tpool.release(conn)
                        print(f"          data: {[tuple(b) if not isinstance(b, dict) else tuple(b.values()) for b in baris][:4]}")

            baris_audit = await pool.fetch(
                "SELECT id, prompt_text, ai_json_filter FROM audit_logs WHERE branch_code = $1 "
                "AND ai_json_filter ? 'sql_attempts' ORDER BY id", cabang)
            items = kandidat_dari_audit([dict(b) for b in baris_audit])
            print(f"\n2. Audit: {len(items)} SQL kandidat dari {len(baris_audit)} baris audit")
            ubah = Counter()
            for it in items:
                ok, alasan = putusan(it["sql"], it["pertanyaan"], it.get("request_context"), schema,
                                     kb_forbidden, kebijakan)
                arah = "sama" if ok == it["ok_asli"] else ("kini lolos" if ok else "kini ditolak")
                ubah[arah] += 1
                print(f"  #{it['audit_id']} dulu {'lolos' if it['ok_asli'] else 'ditolak(' + it['gate_asli'] + ')'}"
                      f" -> kini {'lolos' if ok else 'ditolak'} [{arah}] {it['pertanyaan'][:50]!r}")
                print(f"      sql: {' '.join(it['sql'].split())[:150]}")
                if alasan:
                    print(f"      alasan: {alasan}")
            print(f"\nringkas audit: {dict(ubah)}; kasus penerimaan meleset: {meleset}")
            return 1 if meleset else 0
    finally:
        _tenant.reset(token)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cabang", default="LCL_CH_02")
    p.add_argument("--akun", default="adminOp")
    p.add_argument("--jalankan", action="store_true", help="jalankan SQL kasus tahunan baca-saja untuk angka")
    a = p.parse_args()
    raise SystemExit(asyncio.run(main(a.cabang, a.akun, a.jalankan)))
