"""DIAGNOSA lanjutan (read-only) — tipe kolom join, ekstensi, index hilang."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import get_core_pool  # noqa: E402
from app.services.tenant_pool import get_tenant_pool_manager  # noqa: E402

BRANCH = "TST_02"


async def main():
    core = await get_core_pool()
    row = await core.fetchrow(
        """SELECT d.id, d.db_host, d.db_port, d.db_name, d.db_username, d.db_password
           FROM tenants t JOIN db_connections d ON d.id=t.db_connection_id
           WHERE t.branch_code=$1""", BRANCH)
    mgr = get_tenant_pool_manager()
    pool = await mgr.get_pool(row)
    conn = await pool.acquire()

    async def q(judul, sql):
        try:
            rows = await conn.fetch(sql)
            print("\n" + "=" * 78)
            print(judul)
            print("=" * 78)
            if not rows:
                print("(kosong)")
            for r in rows:
                print(" | ".join(f"{k}={v}" for k, v in dict(r).items()))
        except Exception as e:
            print("\n" + "=" * 78)
            print(judul)
            print("=" * 78)
            print(f"ERROR: {type(e).__name__}: {e}")

    try:
        await conn.execute("SET statement_timeout = 0")
        await conn.execute("SET default_transaction_read_only = on")

        await q("A. TIPE KOLOM JOIN (sumber ::text cast)", """
            SELECT table_name, column_name, data_type, character_maximum_length, udt_name
            FROM information_schema.columns
            WHERE (table_name='srvt_wo'         AND column_name IN ('nomor','tanggal','batal'))
               OR (table_name='srvt_wodetail'   AND column_name IN ('nomor_wo','nama_tasklist','kode_tasklist'))
               OR (table_name='srvt_faktur'     AND column_name IN ('nomor','nomor_wo','tanggal','batal','grandtotal'))
               OR (table_name='untt_penjualan'  AND column_name IN ('nomor','tanggal','batal','retur','hjakhir'))
            ORDER BY table_name, column_name
        """)

        await q("B. EKSTENSI TERSEDIA (pg_trgm utk ILIKE '%...%')", """
            SELECT extname, extversion FROM pg_extension ORDER BY extname
        """)

        await q("C. EKSTENSI pg_trgm BISA DIBUAT? (tersedia di sistem)", """
            SELECT name, default_version, installed_version
            FROM pg_available_extensions WHERE name IN ('pg_trgm','btree_gin','btree_gist')
            ORDER BY name
        """)

        await q("D. INDEX LENGKAP 4 TABEL (semua, dari pg_index)", """
            SELECT c.relname AS tabel, i.relname AS index_name,
                   pg_get_indexdef(i.oid) AS def
            FROM pg_index x
            JOIN pg_class c ON c.oid=x.indrelid
            JOIN pg_class i ON i.oid=x.indexrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public'
              AND c.relname IN ('srvt_wodetail','srvt_wo','srvt_faktur','untt_penjualan')
            ORDER BY c.relname, i.relname
        """)

        await q("E. STATISTIK INDEX PEMAKAIAN (idx_scan)", """
            SELECT relname, indexrelname, idx_scan, idx_tup_read, idx_tup_fetch
            FROM pg_stat_user_indexes
            WHERE relname IN ('srvt_wodetail','srvt_wo','srvt_faktur','untt_penjualan')
            ORDER BY relname, indexrelname
        """)

        await q("F. UKURAN & BLOAT (n_dead_tup, last vacuum/analyze)", """
            SELECT relname, n_live_tup, n_dead_tup, last_vacuum, last_autovacuum,
                   last_analyze, last_autoanalyze, seq_scan, seq_tup_read
            FROM pg_stat_user_tables
            WHERE relname IN ('srvt_wodetail','srvt_wo','srvt_faktur','untt_penjualan')
            ORDER BY relname
        """)

        await q("G. SETTING TERKAIT (dari server tenant)", """
            SELECT name, setting, source FROM pg_settings
            WHERE name IN ('statement_timeout','default_transaction_read_only',
                           'max_parallel_workers_per_gather','max_parallel_workers',
                           'work_mem','shared_buffers','effective_cache_size',
                           'random_page_cost','seq_page_cost','enable_seqscan',
                           'max_connections','jit')
            ORDER BY name
        """)

        await q("H. BEBAN KONEKSI SERVER TENANT (bukan mengubah apa pun)", """
            SELECT count(*) AS total_koneksi,
                   count(*) FILTER (WHERE state='active') AS aktif,
                   count(*) FILTER (WHERE state='idle') AS idle,
                   count(*) FILTER (WHERE state='idle in transaction') AS idle_in_tx,
                   max(now()-backend_start) FILTER (WHERE state='active') AS aktif_terlama
            FROM pg_stat_activity WHERE datname = current_database()
        """)

        await q("I. QUERY AKTIF LAIN (kontensi)", """
            SELECT pid, state, wait_event_type, wait_event,
                   now()-query_start AS sudah_berjalan,
                   left(regexp_replace(query, '\\s+', ' ', 'g'), 90) AS q
            FROM pg_stat_activity
            WHERE datname=current_database() AND pid <> pg_backend_pid()
            ORDER BY query_start LIMIT 20
        """)

        await q("J. APAKAH HANYA 1 DARI 11 POLA YANG MENENTUKAN? (funnel selektivitas)", """
            SELECT
              COUNT(*) AS total,
              COUNT(*) FILTER (WHERE nama_tasklist ILIKE '% 20.000%') AS p1,
              COUNT(*) FILTER (WHERE nama_tasklist ILIKE '20.000%')   AS p2,
              COUNT(*) FILTER (WHERE nama_tasklist ILIKE '% 20K%')    AS p3,
              COUNT(*) FILTER (WHERE nama_tasklist ILIKE '20K%')      AS p4,
              COUNT(*) FILTER (WHERE nama_tasklist ILIKE '%(20K)%')   AS p5,
              COUNT(*) FILTER (WHERE nama_tasklist ILIKE '% 20000%')  AS p6,
              COUNT(*) FILTER (WHERE nama_tasklist ILIKE '20000%')    AS p7,
              COUNT(*) FILTER (WHERE nama_tasklist ILIKE '%120K%')    AS not1,
              COUNT(*) FILTER (WHERE nama_tasklist ILIKE '%220K%')    AS not2,
              COUNT(*) FILTER (WHERE nama_tasklist ILIKE '%120.000%') AS not3,
              COUNT(*) FILTER (WHERE nama_tasklist ILIKE '%220.000%') AS not4
            FROM srvt_wodetail
        """)

        await q("K. RENTANG TANGGAL srvt_wo vs srvt_faktur (kenapa filter pushdown beda)", """
            SELECT
              (SELECT min(tanggal)::text || ' .. ' || max(tanggal)::text FROM srvt_wo) AS rentang_wo,
              (SELECT min(tanggal)::text || ' .. ' || max(tanggal)::text FROM srvt_faktur) AS rentang_faktur,
              (SELECT count(*) FROM srvt_faktur WHERE tanggal >= '2024-01-01' AND tanggal < '2025-01-01') AS faktur_2024,
              (SELECT count(*) FROM srvt_wo WHERE tanggal >= '2024-01-01' AND tanggal < '2025-01-01') AS wo_2024
        """)

    finally:
        await pool.release(conn)
        await mgr.close_all()
        await core.close()


if __name__ == "__main__":
    asyncio.run(main())
