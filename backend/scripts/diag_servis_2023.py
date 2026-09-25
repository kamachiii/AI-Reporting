"""DIAGNOSA (read-only) — kenapa tab Jasa Servis Bengkel timeout.

Tidak mengubah apa pun: hanya SELECT, EXPLAIN (ANALYZE) dan pg_indexes.
statement_timeout=0 HANYA pada sesi diagnosa ini, tidak menyentuh production
(ENV STATEMENT_TIMEOUT / setting DB tetap 10s/15s).

Jalankan dari backend/:
    .venv\\Scripts\\python.exe scripts\\diag_servis_2023.py
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import get_core_pool  # noqa: E402
from app.services.tenant_pool import get_tenant_pool_manager  # noqa: E402

BRANCH = "TST_02"  # tenant yang timeout di audit_logs 4293/4294

# ---------------------------------------------------------------- SQL audit
# Persis seperti di audit_logs id=4294 (yang kedua kali timeout).
SQL_AUDIT_4294 = """
SELECT
    COUNT(DISTINCT w.nomor) AS unit_entry_servis_20000km,
    COUNT(DISTINCT f.nomor) AS jumlah_faktur_servis_20000km,
    COALESCE(SUM(f.grandtotal), 0) AS omzet_servis_20000km,
    (
        SELECT COUNT(DISTINCT p.nomor)
        FROM untt_penjualan p
        WHERE p.tanggal >= DATE '2024-01-01'
          AND p.tanggal < DATE '2025-01-01'
          AND p.batal = false
          AND p.retur = false
    ) AS unit_penjualan_2024,
    (
        SELECT COALESCE(SUM(p.hjakhir), 0)
        FROM untt_penjualan p
        WHERE p.tanggal >= DATE '2024-01-01'
          AND p.tanggal < DATE '2025-01-01'
          AND p.batal = false
    ) AS omzet_penjualan_2024
FROM srvt_wo w
JOIN (
    SELECT DISTINCT d.nomor_wo
    FROM srvt_wodetail d
    WHERE (
        d.nama_tasklist ILIKE '% 20.000%'
        OR d.nama_tasklist ILIKE '20.000%'
        OR d.nama_tasklist ILIKE '% 20K%'
        OR d.nama_tasklist ILIKE '20K%'
        OR d.nama_tasklist ILIKE '%(20K)%'
        OR d.nama_tasklist ILIKE '% 20000%'
        OR d.nama_tasklist ILIKE '20000%'
    )
    AND d.nama_tasklist NOT ILIKE '%120K%'
    AND d.nama_tasklist NOT ILIKE '%220K%'
    AND d.nama_tasklist NOT ILIKE '%120.000%'
    AND d.nama_tasklist NOT ILIKE '%220.000%'
) d20 ON d20.nomor_wo = w.nomor
JOIN srvt_faktur f ON f.nomor_wo = w.nomor
WHERE w.batal = false
  AND NOT COALESCE(f.batal, false)
  AND f.tanggal >= DATE '2024-01-01'
  AND f.tanggal < DATE '2026-01-01'
"""

# Pembanding: query Penjualan 2023 yang SUKSES (audit 518, TST_02, 6.2 s).
SQL_PENJUALAN = """
SELECT
    COUNT(DISTINCT p.nomor) AS unit_penjualan_2023,
    COALESCE(SUM(p.hjakhir), 0) AS omzet_penjualan_2023
FROM untt_penjualan p
WHERE p.tanggal >= DATE '2023-01-01'
  AND p.tanggal < DATE '2024-01-01'
  AND p.batal = false
  AND p.retur = false
"""

# Isolasi komponen: hanya sub-CTE filter tasklist (tanpa join faktur/wo).
SQL_ONLY_TASKLIST = """
SELECT COUNT(*) FROM (
    SELECT DISTINCT d.nomor_wo
    FROM srvt_wodetail d
    WHERE (
        d.nama_tasklist ILIKE '% 20.000%'
        OR d.nama_tasklist ILIKE '20.000%'
        OR d.nama_tasklist ILIKE '% 20K%'
        OR d.nama_tasklist ILIKE '20K%'
        OR d.nama_tasklist ILIKE '%(20K)%'
        OR d.nama_tasklist ILIKE '% 20000%'
        OR d.nama_tasklist ILIKE '20000%'
    )
    AND d.nama_tasklist NOT ILIKE '%120K%'
    AND d.nama_tasklist NOT ILIKE '%220K%'
    AND d.nama_tasklist NOT ILIKE '%120.000%'
    AND d.nama_tasklist NOT ILIKE '%220.000%'
) x
"""

SQL_ONLY_TASKLIST_NO_FILTER = "SELECT COUNT(*) FROM srvt_wodetail"

SQL_ONLY_TASKLIST_ONE_PATTERN = (
    "SELECT COUNT(*) FROM srvt_wodetail WHERE nama_tasklist ILIKE '% 20.000%'"
)


def tampil(judul, teks):
    print("\n" + "=" * 78)
    print(judul)
    print("=" * 78)
    print(teks)


async def ambil_conn(core):
    row = await core.fetchrow(
        """
        SELECT t.branch_code, d.id, d.db_host, d.db_port, d.db_name,
               d.db_username, d.db_password, d.is_active
        FROM tenants t JOIN db_connections d ON d.id = t.db_connection_id
        WHERE t.branch_code = $1
        """, BRANCH)
    if row is None:
        raise SystemExit(f"tenant {BRANCH} tidak ditemukan")
    return row


async def main():
    core = await get_core_pool()
    row = await ambil_conn(core)
    print(f"Tenant  : {row['branch_code']}")
    print(f"DB      : {row['db_name']} @ {row['db_host']}:{row['db_port']}")

    mgr = get_tenant_pool_manager()
    pool = await mgr.get_pool(row)
    conn = await pool.acquire()

    async def waktu(label, sql, *, analyze=False):
        prefix = "EXPLAIN (ANALYZE, BUFFERS, TIMING) " if analyze else ""
        try:
            if analyze:
                import time
                t0 = time.perf_counter()
                res = await conn.fetch(prefix + sql)
                dur = round((time.perf_counter() - t0) * 1000)
                teks = "\n".join(r[0] for r in res) + f"\n\n[wall total] {dur} ms"
                return teks, dur
            import time
            t0 = time.perf_counter()
            val = await conn.fetchval(sql)
            dur = round((time.perf_counter() - t0) * 1000)
            return f"hasil: {val}   (wall {dur} ms)", dur
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e}", None

    try:
        # ---- 0. versi + setting sesi (read-only) -------------------------
        await conn.execute("SET statement_timeout = 0")  # SESI DIAGNOSA SAJA
        await conn.execute("SET default_transaction_read_only = on")
        ro = await conn.fetchval("SHOW default_transaction_read_only")
        st = await conn.fetchval("SHOW statement_timeout")
        ver = await conn.fetchval("SHOW server_version")
        tampil("0. SESI DIAGNOSA", f"server_version        : {ver}\n"
                                   f"statement_timeout     : {st}\n"
                                   f"read_only (sesi ini)  : {ro}")

        # ---- 1. ukuran tabel --------------------------------------------
        ukuran = await conn.fetch("""
            SELECT c.relname, c.reltuples::bigint AS est_rows,
                   pg_size_pretty(pg_total_relation_size(c.oid)) AS total_size
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public'
              AND c.relname IN ('srvt_wodetail','srvt_wo','srvt_faktur','untt_penjualan')
            ORDER BY pg_total_relation_size(c.oid) DESC
        """)
        tampil("1. UKURAN TABEL",
               "\n".join(f"{r['relname']:<20} est_rows={r['est_rows']:>10,}  {r['total_size']}"
                         for r in ukuran))

        # ---- 2. index yang ada ------------------------------------------
        idx = await conn.fetch("""
            SELECT tablename, indexname, indexdef
            FROM pg_indexes
            WHERE tablename IN ('srvt_wodetail','srvt_wo','srvt_faktur','untt_penjualan')
            ORDER BY tablename, indexname
        """)
        tampil("2. INDEX YANG ADA",
               "\n".join(f"[{r['tablename']}] {r['indexname']}\n    {r['indexdef']}"
                         for r in idx) or "(TIDAK ADA INDEX)")

        # ---- 3. distribusi nilai + panjang filter ------------------------
        dist = await conn.fetch("""
            SELECT
              (SELECT COUNT(*) FROM srvt_wodetail) AS total_baris,
              (SELECT COUNT(*) FROM srvt_wodetail WHERE nama_tasklist IS NULL) AS tasklist_null,
              (SELECT COUNT(DISTINCT nama_tasklist) FROM srvt_wodetail) AS tasklist_unik,
              (SELECT COUNT(*) FROM srvt_wodetail d
                 WHERE d.nama_tasklist ILIKE '% 20.000%' OR d.nama_tasklist ILIKE '20.000%'
                    OR d.nama_tasklist ILIKE '% 20K%'    OR d.nama_tasklist ILIKE '20K%'
                    OR d.nama_tasklist ILIKE '%(20K)%'   OR d.nama_tasklist ILIKE '% 20000%'
                    OR d.nama_tasklist ILIKE '20000%') AS cocok_20k_kotor,
              (SELECT COUNT(*) FROM srvt_wodetail d
                 WHERE (d.nama_tasklist ILIKE '% 20.000%' OR d.nama_tasklist ILIKE '20.000%'
                    OR d.nama_tasklist ILIKE '% 20K%'    OR d.nama_tasklist ILIKE '20K%'
                    OR d.nama_tasklist ILIKE '%(20K)%'   OR d.nama_tasklist ILIKE '% 20000%'
                    OR d.nama_tasklist ILIKE '20000%')
                   AND d.nama_tasklist NOT ILIKE '%120K%' AND d.nama_tasklist NOT ILIKE '%220K%'
                   AND d.nama_tasklist NOT ILIKE '%120.000%' AND d.nama_tasklist NOT ILIKE '%220.000%'
              ) AS cocok_20k_bersih
        """)
        r = dist[0]
        tampil("3. DISTRIBUSI srvt_wodetail",
               "\n".join(f"{k:<22} {v:>12,}" for k, v in dict(r).items()))

        # contoh nilai nyata
        contoh = await conn.fetch("""
            SELECT nama_tasklist, COUNT(*) AS n FROM srvt_wodetail
            WHERE nama_tasklist ILIKE '%20.000%' OR nama_tasklist ILIKE '%20K%'
            GROUP BY 1 ORDER BY n DESC LIMIT 10
        """)
        tampil("3b. CONTOH nama_tasklist cocok '%20.000%' / '%20K%'",
               "\n".join(f"{c['n']:>7,}  {c['nama_tasklist']!r}" for c in contoh))

        # ---- 4. timing tiap komponen (tanpa ANALYZE dulu, murni wall clock)
        tampil("4. ACTUAL DURATION KOMPONEN",
               "(statement_timeout sesi ini = 0, hanya untuk diagnosa)")
        komponen = [
            ("4a. COUNT(*) polos srvt_wodetail", SQL_ONLY_TASKLIST_NO_FILTER),
            ("4b. 1 pola ILIKE '% 20.000%'", SQL_ONLY_TASKLIST_ONE_PATTERN),
            ("4c. 7 pola ILIKE + 4 NOT ILIKE (tasklist saja)", SQL_ONLY_TASKLIST),
            ("4d. Penjualan 2023 (pembanding SUKSES)", SQL_PENJUALAN),
            ("4e. SQL AUDIT 4294 (yang TIMEOUT)", SQL_AUDIT_4294),
        ]
        ringkas = []
        for label, sql in komponen:
            teks, dur = await waktu(label, sql)
            ringkas.append((label, dur))
            tampil(label, f"wall_clock = {dur} ms\n{teks}")

        tampil("4f. RINGKASAN DURATION",
               "\n".join(f"{l:<48} {d if d is None else format(d, ',')} ms"
                         for l, d in ringkas))

        # ---- 5. EXPLAIN (bukan ANALYZE) untuk bentuk plan ----------------
        for label, sql in [("5a. PLAN SQL AUDIT 4294", SQL_AUDIT_4294),
                           ("5b. PLAN Penjualan 2023", SQL_PENJUALAN)]:
            try:
                res = await conn.fetch("EXPLAIN " + sql)
                tampil(label, "\n".join(x[0] for x in res))
            except Exception as e:
                tampil(label, f"ERROR: {e}")

    finally:
        await pool.release(conn)
        await mgr.close_all()
        await core.close()


if __name__ == "__main__":
    asyncio.run(main())
