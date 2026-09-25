"""DIAGNOSA lanjutan (read-only) — EXPLAIN ANALYZE presisi + isolasi biaya.

Read-only: SET default_transaction_read_only=on pada sesi diagnosa ini.
statement_timeout=0 HANYA di sesi ini.
"""
import asyncio
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import get_core_pool  # noqa: E402
from app.services.tenant_pool import get_tenant_pool_manager  # noqa: E402

BRANCH = "TST_02"

TASKLIST_FILTER = """
      (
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
"""

# V1 = bentuk yang TIMEOUT (audit 4294): filter tanggal HANYA di luar.
SQL_V1 = f"""
SELECT
    COUNT(DISTINCT w.nomor) AS unit_entry,
    COUNT(DISTINCT f.nomor) AS jumlah_faktur,
    COALESCE(SUM(f.grandtotal), 0) AS omzet
FROM srvt_wo w
JOIN (
    SELECT DISTINCT d.nomor_wo
    FROM srvt_wodetail d
    WHERE {TASKLIST_FILTER}
) d20 ON d20.nomor_wo = w.nomor
JOIN srvt_faktur f ON f.nomor_wo = w.nomor
WHERE w.batal = false
  AND NOT COALESCE(f.batal, false)
  AND f.tanggal >= DATE '2024-01-01'
  AND f.tanggal < DATE '2025-01-01'
"""

# V2 = bentuk yang SUKSES (audit 4295/4383): tanggal dipushdown ke dalam CTE.
SQL_V2 = f"""
WITH wo20 AS (
    SELECT DISTINCT w.nomor
    FROM srvt_wo w
    JOIN srvt_wodetail d ON d.nomor_wo = w.nomor
    WHERE w.batal = false
      AND w.tanggal >= DATE '2024-01-01'
      AND w.tanggal < DATE '2025-01-01'
      AND {TASKLIST_FILTER}
)
SELECT COUNT(w.nomor) FROM wo20 w
"""

# V0 = tanpa join: murni biaya filter ILIKE pada srvt_wodetail
SQL_V0_FILTER_ONLY = f"""
SELECT COUNT(DISTINCT d.nomor_wo)
FROM srvt_wodetail d
WHERE {TASKLIST_FILTER}
"""

# V0b = biaya join wo<->wodetail tanpa filter tasklist
SQL_V0B_JOIN_ONLY = """
SELECT COUNT(DISTINCT d.nomor_wo)
FROM srvt_wodetail d JOIN srvt_wo w ON w.nomor = d.nomor_wo
"""

# V1b = V1 tanpa subkueri penjualan (biaya join+filter saja)
SQL_V1B = f"""
SELECT COUNT(DISTINCT w.nomor) AS unit_entry,
       COUNT(DISTINCT f.nomor) AS jumlah_faktur,
       COALESCE(SUM(f.grandtotal), 0) AS omzet
FROM srvt_wo w
JOIN (SELECT DISTINCT d.nomor_wo FROM srvt_wodetail d WHERE {TASKLIST_FILTER}) d20
     ON d20.nomor_wo = w.nomor
JOIN srvt_faktur f ON f.nomor_wo = w.nomor
WHERE w.batal = false AND NOT COALESCE(f.batal, false)
  AND f.tanggal >= DATE '2024-01-01' AND f.tanggal < DATE '2025-01-01'
"""

SQL_BASELINE = """
SELECT COUNT(*) FILTER (WHERE NOT COALESCE(batal,false) AND NOT COALESCE(retur,false)),
       COALESCE(SUM(hjakhir) FILTER (WHERE NOT COALESCE(batal,false) AND NOT COALESCE(retur,false)),0)
FROM untt_penjualan
WHERE tanggal >= '2023-01-01' AND tanggal < '2024-01-01'
"""


def ringkas_plan(teks):
    """Ambil baris plan yang paling relevan (scan + actual time)."""
    out = []
    for baris in teks.splitlines():
        if re.search(r"(Seq Scan|Index Scan|Bitmap|Sort|Hash|Nested Loop|Aggregate|Unique|Gather)", baris):
            out.append(baris.rstrip())
    return "\n".join(out)


async def main():
    core = await get_core_pool()
    row = await core.fetchrow(
        """SELECT d.id, d.db_host, d.db_port, d.db_name, d.db_username, d.db_password
           FROM tenants t JOIN db_connections d ON d.id=t.db_connection_id
           WHERE t.branch_code=$1""", BRANCH)
    mgr = get_tenant_pool_manager()
    pool = await mgr.get_pool(row)
    conn = await pool.acquire()

    async def jalankan(label, sql, analyze=True):
        prefix = "EXPLAIN (ANALYZE, BUFFERS) " if analyze else ""
        t0 = time.perf_counter()
        try:
            res = await conn.fetch(prefix + sql)
            dur = round((time.perf_counter() - t0) * 1000)
            teks = "\n".join(r[0] for r in res)
        except Exception as e:
            dur = round((time.perf_counter() - t0) * 1000)
            teks = f"ERROR: {type(e).__name__}: {e}"
        print("\n" + "=" * 80)
        print(f"{label}    [wall {dur} ms]")
        print("=" * 80)
        print(teks)
        print("\n--- baris kunci ---")
        print(ringkas_plan(teks))
        return dur

    try:
        await conn.execute("SET statement_timeout = 0")
        await conn.execute("SET default_transaction_read_only = on")

        hasil = {}
        hasil["V0 filter-only (1 tabel)"] = await jalankan(
            "V0. HANYA filter ILIKE tasklist, tanpa join", SQL_V0_FILTER_ONLY)
        hasil["V0b join-only (tanpa filter)"] = await jalankan(
            "V0b. HANYA join wo<->wodetail, tanpa filter tasklist", SQL_V0B_JOIN_ONLY)
        hasil["V1b V1 tanpa subkueri"] = await jalankan(
            "V1b. V1 TANPA kedua subkueri penjualan", SQL_V1B)
        hasil["V1 TIMEOUT (audit 4294)"] = await jalankan(
            "V1. BENTUK YANG TIMEOUT (audit 4294)", SQL_V1)
        hasil["V2 SUKSES (audit 4295)"] = await jalankan(
            "V2. BENTUK YANG SUKSES (audit 4295)", SQL_V2)
        hasil["Baseline penjualan 2023"] = await jalankan(
            "BASELINE. Penjualan 2023 (pembanding)", SQL_BASELINE)

        print("\n" + "=" * 80)
        print("RINGKASAN")
        print("=" * 80)
        for k, v in hasil.items():
            print(f"{k:<34} {v:>9,} ms")

    finally:
        await pool.release(conn)
        await mgr.close_all()
        await core.close()


if __name__ == "__main__":
    asyncio.run(main())
