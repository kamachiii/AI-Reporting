"""F2.3' — Query Verifier: orkestrator gerbang #1–#5 (docs v2 §2).

Menggabungkan verifikasi offline (`sql_guard.verify_sql`, gerbang #1–#4)
dengan EXPLAIN pre-flight (gerbang #5) terhadap koneksi tenant.

Kontrak untuk pemanggil (F2.4 Executor + audit):
- `verify_query` TIDAK PERNAH mengeksekusi query user — hanya verifikasi.
- Verdict ok=True -> `detail["final_sql"]` SIAP DIEKSEKUSI (LIMIT 500 sudah
  dipaksa) dan `detail["explain"]` berisi estimasi planner. Pemanggil tetap
  WAJIB menjalankan gerbang #6 saat eksekusi: transaksi READ ONLY +
  statement_timeout 10 dtk + cap baris hasil + user DB read-only.
- Verdict ok=False -> `gate` + `reason` WAJIB dicatat ke audit log (keputusan
  verifier per gerbang, docs v2 §2). `reason` juga dipakai sebagai umpan
  balik self-repair Tier 2 (maks 2x, docs v2 §1).
- Gerbang #5 default-deny: EXPLAIN gagal (SQL sah secara parse tapi salah
  semantik terhadap DB, mis. tipe tak cocok / kolom tak cocok lebar) = TOLAK.

`tenant_conn_factory` adalah async callable tanpa argumen yang mengembalikan
koneksi tenant (asyncpg-compatible, minimal punya `fetch(...)`). Factory
di-inject agar mudah diuji; verifier TIDAK menutup/mengembalikan koneksi —
pemilik factory (pool) yang mengelola siklus hidupnya.
"""
import json
import logging
import time
import math
from app.services.query_failure import failure,from_postgres

from app.services.sql_guard import MAX_EXPORT_LIMIT, verify_sql

logger = logging.getLogger(__name__)

# Budget gerbang #5 — estimasi planner PostgreSQL. Konstanta awal; dievaluasi
# ulang setelah eval Tier 2 jalan (F2.5), jangan diubah diam-diam.
EXPLAIN_MAX_COST = 100_000.0
EXPLAIN_MAX_ROWS = 500_000

_GATE_EXPLAIN = "explain"


def _tolak_explain(reason: str, *, code='preflight_unavailable', identity=None, **detail) -> dict:
    return {"ok": False, "gate": _GATE_EXPLAIN, "reason": reason, "detail": detail,
            'failure':identity or failure(code,'preflight','postgresql',sql_executed=False,
                admin_detail={'reason':reason,**detail})}


async def verify_query(sql: str, schema_config: dict, tenant_conn_factory,
                       kb_forbidden=None, budget: dict | None = None,
                       max_rows: int = 500) -> dict:
    """Jalankan gerbang #1–#4 (offline) lalu #5 (EXPLAIN pre-flight).

    Args:
        sql: teks query dari user/planner.
        schema_config: bentuk `tenants.schema_config_json` (lihat
            schema_introspector.introspect_schema).
        tenant_conn_factory: async callable () -> koneksi tenant yang punya
            `fetch(sql)`. Di-inject supaya test tidak butuh DB nyata.
        kb_forbidden: `tabel_dilarang` dari knowledge base tenant (opsional).
        budget: override budget kompleksitas (opsional).
        max_rows: batas hasil. Default tetap 500; ekspor POC memakai batas
            khusus yang tetap memiliki hard cap 100.001 termasuk sentinel.

    Returns:
        Verdict dict {ok, gate, reason, detail} — bentuk sama dengan
        `sql_guard.verify_sql`; ok=True menambah `detail["explain"]`
        = {"total_cost", "plan_rows"}.
    """
    if type(max_rows) is not int or not 1 <= max_rows <= MAX_EXPORT_LIMIT:
        return {"ok": False, "gate": "bentuk",
                "reason": f"Batas baris verifier harus 1..{MAX_EXPORT_LIMIT}", "detail": {}}

    # --- Gerbang #1–#4: offline, tidak menyentuh DB ---
    mulai_offline = time.perf_counter()
    verdict = verify_sql(sql, schema_config, kb_forbidden=kb_forbidden,
                         budget=budget, max_rows=max_rows)
    offline_ms = round((time.perf_counter() - mulai_offline) * 1000, 1)
    if not verdict["ok"]:
        verdict.setdefault("detail", {})["timing_ms"] = {
            "offline": offline_ms, "connection_acquire": 0.0, "explain": 0.0,
        }
        return verdict
    final_sql = verdict["detail"]["final_sql"]

    # --- Gerbang #5: EXPLAIN pre-flight pada koneksi tenant ---
    mulai_acquire = time.perf_counter()
    try:
        conn = await tenant_conn_factory()
    except Exception as error:
        return _tolak_explain('Koneksi pemeriksaan awal tidak tersedia.',
            identity=from_postgres(error,stage='preflight',sql_executed=False),
            timing_ms={'offline':offline_ms,'connection_acquire':round((time.perf_counter()-mulai_acquire)*1000,1),'explain':0.0})
    acquire_ms = round((time.perf_counter() - mulai_acquire) * 1000, 1)
    mulai_explain = time.perf_counter()
    try:
        rows = await conn.fetch(f"EXPLAIN (FORMAT JSON) {final_sql}")
    except Exception as e:  # fail-closed: kegagalan apa pun = tolak
        explain_ms = round((time.perf_counter() - mulai_explain) * 1000, 1)
        logger.info("verifier: EXPLAIN gagal: %s sqlstate=%s",type(e).__name__,getattr(e,'sqlstate',None))
        ditolak = _tolak_explain(
            f"EXPLAIN gagal: {type(e).__name__}",
            identity=from_postgres(e,stage='preflight',sql_executed=False),final_sql=final_sql)
        ditolak["detail"]["timing_ms"] = {
            "offline": offline_ms, "connection_acquire": acquire_ms,
            "explain": explain_ms,
        }
        return ditolak
    explain_ms = round((time.perf_counter() - mulai_explain) * 1000, 1)

    try:
        cost, rows_est = _baca_explain(rows)
    except Exception as e:
        logger.info("verifier: output EXPLAIN tak terbaca: %s", e)
        ditolak = _tolak_explain(f"output EXPLAIN tidak terbaca: {e}",
                                 final_sql=final_sql)
        ditolak["detail"]["timing_ms"] = {
            "offline": offline_ms, "connection_acquire": acquire_ms,
            "explain": explain_ms,
        }
        return ditolak

    if cost > EXPLAIN_MAX_COST:
        ditolak = _tolak_explain(
            f"estimasi cost {cost:.0f} melebihi budget {EXPLAIN_MAX_COST:.0f}",
            code='query_cost_exceeded',final_sql=final_sql, explain={"total_cost": cost, "plan_rows": rows_est},limit=EXPLAIN_MAX_COST)
        ditolak["detail"]["timing_ms"] = {
            "offline": offline_ms, "connection_acquire": acquire_ms,
            "explain": explain_ms,
        }
        return ditolak
    if rows_est > EXPLAIN_MAX_ROWS:
        ditolak = _tolak_explain(
            f"estimasi baris {rows_est} melebihi budget {EXPLAIN_MAX_ROWS}",
            code='query_rows_estimate_exceeded',final_sql=final_sql, explain={"total_cost": cost, "plan_rows": rows_est},limit=EXPLAIN_MAX_ROWS)
        ditolak["detail"]["timing_ms"] = {
            "offline": offline_ms, "connection_acquire": acquire_ms,
            "explain": explain_ms,
        }
        return ditolak

    logger.debug("verifier: lolos gerbang #5 (cost=%.0f rows=%d)", cost, rows_est)
    verdict["detail"]["explain"] = {"total_cost": cost, "plan_rows": rows_est}
    verdict["detail"]["timing_ms"] = {
        "offline": offline_ms, "connection_acquire": acquire_ms,
        "explain": explain_ms,
    }
    return verdict


def _baca_explain(rows) -> tuple[float, int]:
    """Baca (Total Cost, Plan Rows) dari hasil EXPLAIN (FORMAT JSON).

    asyncpg umumnya mengembalikan 1 baris berisi string JSON (bisa juga sudah
    berupa list/dict bila codec json aktif). Bentuk: [{"Plan": {...}}, ...].
    """
    payload = rows[0][0]
    if isinstance(payload, (str, bytes)):
        payload = json.loads(payload)
    plan = payload[0]["Plan"]
    cost,rows_est=float(plan["Total Cost"]),int(plan["Plan Rows"])
    if not math.isfinite(cost) or cost<0 or rows_est<0:raise ValueError('Estimasi EXPLAIN tidak valid')
    return cost,rows_est
