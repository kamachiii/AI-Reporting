"""F2.4 — Query Executor: gerbang #6 eksekusi terkurung (docs v2 §2).

Pintu masuk tunggal F3 untuk menjalankan SQL ke tenant DB:

1. `verify_and_execute(pool, sql, schema_config, ...)` — jalankan
   `query_verifier.verify_query` (gerbang #1–#5) DULU; verdict gagal = JANGAN
   eksekusi (return `{verdict, result: None}` tanpa exception supaya pemanggil
   bisa mengaudit `gate`+`reason`). Verdict lolos -> eksekusi via
   `execute_tenant_query` (gerbang #6).

2. `execute_tenant_query(pool, final_sql, params, row_cap)` — eksekusi
   terkurung di atas pool tenant:
   - transaksi READ ONLY (`BEGIN READ ONLY` — postgres menolak penulisan
     apa pun meski SQL lolos verifier),
   - `SET LOCAL statement_timeout = '10s'` (batalkan query lambat; konstanta
     literal — SET tidak bisa parameterized, nilainya bukan input user),
   - cap baris via CURSOR (`fetch(row_cap + 1)`) — query berhenti dibaca
     setelah cap, tidak menunggu seluruh hasil,
   - konversi tipe aman-JSON (lihat `_konversi_nilai`).

## Keputusan penting: SQL berparameter ($1..$n) vs verifier

Profil verifier v1 belum mendaftar node `Parameter` sqlglot, sehingga SQL
dengan placeholder $n TIDAK bisa diverifikasi langsung (kontrak F2.2:
`ganti_placeholder_null` HANYA untuk verifikasi offline). Konsekuensinya di
`verify_and_execute`:

- Gerbang offline (#1–#4) memakai AST salinan dengan bind diganti NULL.
- EXPLAIN (#5) memakai SQL dengan bind asli serta nilai asli melalui driver.
- TANPA params  -> yang dieksekusi adalah `verdict.detail["final_sql"]`
  (render sqlglot dari SQL yang baru saja terverifikasi — jaminan kuat SQL
  eksekusi == SQL verifikasi).
- DENGAN params -> yang dieksekusi adalah SQL asli (berparameter). Sebelum
  eksekusi, struktur SQL asli DIBUKTIKAN identik dengan `final_sql`:
  parse SQL asli, ganti setiap `exp.Parameter` -> `exp.Null`, lalu bandingkan
  render sqlglot-nya dengan `final_sql`. Tidak cocok -> `ExecutorError`
  (fail-closed, tidak pernah dieksekusi). Karena nilai filter selalu lewat
  params (composer tidak pernah menaruh literal di SQL), substitusi NULL
  tidak menyembunyikan apa pun kecuali nilai itu sendiri.

Catatan EXPLAIN (#5): pemeriksaan struktur offline memakai NULL, tetapi
preflight mengembalikan placeholder yang struktur dan cap-nya terbukti sama.
Nilai asli dikirim sebagai parameter driver, tidak diinterpolasi ke SQL.
Rencana tidak lagi berasal dari predikat konstan NULL yang dapat membuang scan.

Konversi tipe: Decimal/bilangan besar mengikuti result_numbers.json_number
untuk mempertahankan presisi; nilai yang tidak aman direpresentasikan sebagai teks,
date/datetime -> ISO string, time/timedelta/UUID/bytes -> string, sisanya
diteruskan apa adanya (None/bool/int/float/str). Konversi rekursif untuk
list/dict (tipe array/composite asyncpg).
"""
from app.services.database_source import current_dialect, schema_dialect
from app.services.database_adapters import set_query_timeout, timeout_ms, AdapterConnection
import logging
import time
import uuid
from datetime import date, datetime, time as dtime, timedelta
from decimal import Decimal
from app.services.result_numbers import json_number

from app.services.sql_parameters import ExecutorError, _petakan_sql_eksekusi, requires_bind_values

from app.core.config import settings
from app.services.query_verifier import verify_query

logger = logging.getLogger(__name__)

# Gerbang #6 — konstanta terkurung (docs v2 §2 baris #6) — disetel via ENV
STATEMENT_TIMEOUT = settings.statement_timeout
DEFAULT_ROW_CAP = settings.query_row_cap




def _konversi_nilai(v):
    """Konversi satu nilai hasil asyncpg menjadi aman-JSON (rekursif).

    asyncpg mengembalikan tipe Python kaya (Decimal, date, UUID, ...) yang
    tidak bisa di-serialize FastAPI JSONResponse langsung. Aturan:
    - Decimal/bilangan besar -> representasi eksak melalui json_number
    - date/datetime -> ISO-8601 string; time/timedelta/UUID -> string
    - bytes -> UTF-8 bila mungkin, kalau tidak hex string
    - list/tuple/set (array/composite) -> konversi per elemen
    - dict (composite row) -> konversi per nilai
    - None/bool/int/float/str diteruskan apa adanya
    - tipe lain -> string repr (jangan pernah gagalkan query hanya karena
      tipe presentasional tak terduga)
    """
    if v is None or isinstance(v, (bool, int, float, str, Decimal)):
        return json_number(v)
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, dtime):
        return v.isoformat()
    if isinstance(v, timedelta):
        return str(v)
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, (bytes, bytearray, memoryview)):
        data = bytes(v)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return data.hex()
    if isinstance(v, (list, tuple, set, frozenset)):
        return [_konversi_nilai(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _konversi_nilai(x) for k, x in v.items()}
    return str(v)


async def execute_tenant_query(pool, final_sql: str, params=None,
                               row_cap: int = DEFAULT_ROW_CAP) -> dict:
    """Gerbang #6 — eksekusi terkurung satu query SELECT ke pool tenant.

    Args:
        pool: pool tenant dari TenantPoolManager (atau fake pool di test).
        final_sql: SQL yang SUDAH lolos verifier (jangan dipakai tanpa
            verifikasi — pintu masuk yang benar adalah `verify_and_execute`).
        params: nilai untuk placeholder $1..$n (urut), boleh None/kosong.
        row_cap: batas baris hasil; lebih -> `truncated=True` dan sisanya
            tidak dibaca (cursor berhenti di row_cap + 1).

    Returns:
        {"columns": list[str], "rows": list[list], "row_count": int,
         "duration_ms": int, "truncated": bool}

    Raises:
        asyncpg.exceptions.QueryCanceledError: statement timeout tercapai
            (dimapkan router ke HTTP 504).
        ExecutorError: invarian terlanggar (SQL berparameter tanpa params).
    """
    if params is None:
        params = []
    if not params and requires_bind_values(final_sql):
        # SQL berparameter tanpa nilai = pasti salah jalur (mis. entri memory
        # tanpa plan_json). Lebih baik gagal jelas daripada mengeksekusi teks
        # NULL-substitusi yang semantiknya berbeda (WHERE x = NULL).
        raise ExecutorError("SQL berparameter dieksekusi tanpa params — tolak")

    conn = None
    mulai = time.monotonic()
    sql_started=False
    identity=None
    operation_stage='connection'
    try:
        conn = await pool.acquire()
        operation_stage='execution'
        async with conn.transaction(readonly=True):
            # SET LOCAL hanya berlaku untuk transaksi ini; nilai konstanta
            # internal (bukan input user) — tidak bisa diparameterkan.
            await set_query_timeout(conn, STATEMENT_TIMEOUT)
            if isinstance(conn,AdapterConnection):
                sql_started=True
                records=await conn.query(final_sql,params,max_rows=row_cap+1)
                kolom=conn._columns
                baris=[list(r.values()) for r in records]
            else:
                operation_stage='result_metadata'
                stmt = await conn.prepare(final_sql)
                kolom = [attr.name for attr in stmt.get_attributes()]
                operation_stage='execution'
                sql_started=True
                cursor = await conn.cursor(final_sql, *params)
                baris = await cursor.fetch(row_cap + 1)
    except Exception as error:
        from app.services.query_failure import from_tenant_exception
        identity=from_tenant_exception(error,stage=operation_stage,sql_executed=sql_started,
            cleanup_completed=False if conn is not None else None)
        error.failure_info=identity
        raise
    finally:
        if conn is not None:
            try:
                await pool.release(conn)
            except Exception as cleanup_error:
                from app.services.query_failure import failure,public_failure
                cleanup_error.failure_info=failure('cleanup_failed','cleanup','tenant_pool',
                    sql_executed=sql_started,cleanup_completed=False,
                    admin_detail={'exception_type':type(cleanup_error).__name__,
                        **({'operation_failure':public_failure(identity)} if identity is not None else {})})
                raise
            if identity is not None and identity.get('code')!='cleanup_failed':identity['cleanup_completed']=True

    durasi_ms = int((time.monotonic() - mulai) * 1000)
    truncated = len(baris) > row_cap
    if truncated:
        baris = baris[:row_cap]
    return {
        "columns": list(kolom),
        "rows": [[_konversi_nilai(v) for v in r] for r in baris],
        "row_count": len(baris),
        "duration_ms": durasi_ms,
        "truncated": truncated,
    }




@schema_dialect
async def verify_and_execute(pool, sql: str, schema_config: dict, *,
                             params=None, kb_forbidden=None,
                             tenant_conn_factory=None,
                             row_cap: int = DEFAULT_ROW_CAP,
                             budget: dict | None = None) -> dict:
    """Pintu masuk tunggal F3: verifier (gerbang #1–#5) lalu executor (#6).

    Args:
        pool: pool tenant (dipakai untuk EXPLAIN pre-flight bila
            `tenant_conn_factory` tidak diberikan, dan untuk eksekusi).
        sql: SQL terverifikasi dari pemanggil aplikasi (boleh berparameter native).
        schema_config: bentuk `tenants.schema_config_json`.
        params: nilai placeholder (urut $1..$n); wajib konsisten dengan sql.
        kb_forbidden: `tabel_dilarang` dari knowledge base tenant.
        tenant_conn_factory: override factory koneksi untuk gerbang #5
            (injectable, dipakai test; verifier tidak menutup koneksi —
            kontrak query_verifier).
        row_cap: cap baris gerbang #6 (default 500, sejajar MAX_LIMIT guard).
        budget: override budget kompleksitas verifier (opsional).

    Returns:
        {"verdict": verdict, "result": hasil execute_tenant_query | None}
        — verdict gagal -> result None, TIDAK exception (pemanggil yang
        mengaudit gate+reason lalu memetakan ke HTTP 422).

    Raises:
        ExecutorError: invarian terlanggar (fail-closed).
        asyncpg.exceptions.*: kegagalan eksekusi runtime (mis. QueryCanceled
            pada timeout — dipetakan router ke 504).
    """
    verification_options = dict(kb_forbidden=kb_forbidden, budget=budget)
    if params:
        verification_options['params'] = params

    if tenant_conn_factory is not None:
        verdict = await verify_query(sql, schema_config, tenant_conn_factory,
                                     **verification_options)
    else:
        # Satu koneksi dari pool untuk EXPLAIN; dilepas lagi (verifier tidak
        # mengelola siklus hidup koneksi — kontrak di docstring-nya).
        conn = await pool.acquire()
        try:
            async def _factory():
                return conn
            verdict = await verify_query(sql, schema_config, _factory,
                                         **verification_options)
        finally:
            await pool.release(conn)

    if not verdict["ok"]:
        logger.info("executor: verifier menolak (gate %s): %s",
                    verdict.get("gate"), verdict.get("reason"))
        return {"verdict": verdict, "result": None}

    final_sql = verdict["detail"]["final_sql"]
    sql_eksekusi = _petakan_sql_eksekusi(sql, final_sql, params)
    result = await execute_tenant_query(pool, sql_eksekusi, params=params,
                                        row_cap=row_cap)
    return {"verdict": verdict, "result": result}
