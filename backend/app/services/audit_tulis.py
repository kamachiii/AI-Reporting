"""Penulisan log audit: kepala `audit_logs` dan baris turunannya dalam satu transaksi (Fase B).

`sisip_log` menyisipkan kepala dengan `RETURNING id`, lalu menulis baris turunan di savepoint terpisah. Kegagalan
turunan hanya membatalkan savepoint: kepala tetap tersimpan dan id-nya dikembalikan, sebab kepala adalah catatan
yang tidak boleh hilang dan turunan bisa diisi ulang dari `ai_json_filter` oleh skrip backfill.

Baris anak (`audit_llm_panggilan`, `audit_sql_percobaan`) dibuat oleh pengurai murni `audit_struktur.baris_llm` /
`baris_sql` dan ditulis dengan satu `executemany` per tabel (`sisip_anak`). Skrip backfill memakai `SISIP_LLM`,
`SISIP_SQL`, `argumen_llm`, dan `argumen_sql` yang sama agar isi log lama sama persis dengan log baru.

Semua fungsi menerima `ai_json` yang SUDAH didecode (lihat docstring `audit_struktur`).
"""
from __future__ import annotations

import json
import logging
from decimal import Decimal

import asyncpg

from app.services import audit_struktur
from app.services.audit_struktur import BarisLlm, BarisSql, Kepala, kepala_dari_log

logger = logging.getLogger(__name__)

_SISIP_TINDAKAN_ADMIN = (
    "INSERT INTO audit_tindakan_admin (audit_id, aksi, objek) VALUES ($1, $2, $3) "
    "ON CONFLICT (audit_id) DO NOTHING")

SISIP_LLM = (
    "INSERT INTO audit_llm_panggilan (audit_id, tab, indeks, fase, hasil, provider_model, durasi_ms, token_prompt, "
    "token_completion, token_cached, token_total, elemen) "
    "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12::jsonb)")
SISIP_SQL = (
    "INSERT INTO audit_sql_percobaan (audit_id, tab, indeks, sql, final_sql, gate, hasil, alasan, meta, duplikat, "
    "tunggal, elemen) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12::jsonb)")

_TANDAI_LOG_UJI = (
    "UPDATE audit_logs SET ai_json_filter = COALESCE(ai_json_filter, '{}'::jsonb) || $1::jsonb, "
    "kategori = 'golden_set_eval', kelas = 'uji' "
    "WHERE id = $2 AND user_id = $3 AND branch_code = $4")


def _jsonb(elemen: dict) -> str:
    """Objek elemen apa adanya sebagai teks JSON; kolom jsonb di core DB tidak memakai codec, jadi `$n::jsonb`."""
    return json.dumps(elemen, ensure_ascii=False)


def argumen_llm(audit_id: int, b: BarisLlm) -> tuple:
    # NUMERIC: lewat teks desimal, bukan float biner (0.1 tidak menjadi 0.1000000000000000055...).
    durasi = None if b.durasi_ms is None else Decimal(str(b.durasi_ms))
    return (audit_id, b.tab, b.indeks, b.fase, b.hasil, b.provider_model, durasi, b.token_prompt,
            b.token_completion, b.token_cached, b.token_total, _jsonb(b.elemen))


def argumen_sql(audit_id: int, b: BarisSql) -> tuple:
    return (audit_id, b.tab, b.indeks, b.sql, b.final_sql, b.gate, b.hasil, b.alasan, b.meta, b.duplikat, b.tunggal,
            _jsonb(b.elemen))


async def sisip_anak(conn, audit_id: int, *, ai_json, generated_sql, status) -> None:
    """Sisipkan baris anak LLM dan SQL log `audit_id` (satu `executemany` per tabel; tabel tanpa baris dilewati)."""
    llm = audit_struktur.baris_llm(ai_json)
    if llm:
        await conn.executemany(SISIP_LLM, [argumen_llm(audit_id, b) for b in llm])
    sql = audit_struktur.baris_sql(ai_json=ai_json, generated_sql=generated_sql, status=status)
    if sql:
        await conn.executemany(SISIP_SQL, [argumen_sql(audit_id, b) for b in sql])


async def tulis_turunan(conn, audit_id: int, *, ai_json, prompt_text, kepala: Kepala, generated_sql, status) -> None:
    """Tulis baris turunan log `audit_id`: baris anak LLM/SQL, dan satu baris `audit_tindakan_admin` bila kelas admin.

    `generated_sql` dan `status` adalah nilai yang sama dengan yang ditulis ke kepala.
    """
    if kepala.kelas == "admin":
        aksi, objek = audit_struktur.tindakan_admin(
            ai_json=ai_json, prompt_text=prompt_text, kategori=kepala.kategori)
        await conn.execute(_SISIP_TINDAKAN_ADMIN, audit_id, aksi, objek)
    await sisip_anak(conn, audit_id, ai_json=ai_json, generated_sql=generated_sql, status=status)


async def sisip_log(conn, insert_sql: str, values: tuple, *, ai_json, prompt_text, kepala: Kepala,
                    generated_sql, status) -> int:
    """Sisipkan kepala (`insert_sql` TANPA `RETURNING`), lalu turunannya di savepoint; kembalikan id kepala.

    `conn` adalah koneksi asyncpg yang sudah berada di dalam transaksi (milik `sisip_log_di_kolam` atau pemanggil).
    """
    audit_id = await conn.fetchval(insert_sql + " RETURNING id", *values)
    try:
        async with conn.transaction():
            await tulis_turunan(conn, audit_id, ai_json=ai_json, prompt_text=prompt_text, kepala=kepala,
                                generated_sql=generated_sql, status=status)
    except asyncpg.PostgresError as error:
        logger.warning("Turunan audit %s gagal ditulis, kepala tetap tersimpan (%s)", audit_id, type(error).__name__)
    return audit_id


async def sisip_log_di_kolam(pool, insert_sql: str, values: tuple, *, ai_json, prompt_text, kepala: Kepala,
                             generated_sql, status) -> int:
    """Seperti `sisip_log`, dengan koneksi dan transaksi sendiri dari `pool` (asyncpg Pool)."""
    async with pool.acquire() as conn, conn.transaction():
        return await sisip_log(conn, insert_sql, values, ai_json=ai_json, prompt_text=prompt_text, kepala=kepala,
                               generated_sql=generated_sql, status=status)


async def tandai_log_uji(conn, *, audit_id: int, user_id: int, branch_code: str, case_id: int,
                         tester_user_id: int) -> None:
    """Tandai log `audit_id` sebagai log uji golden set: gabung JSON, `kategori` dan `kelas` diselaraskan.

    Satu UPDATE; `hasil` tidak berubah. `conn` cukup berupa objek dengan `.execute` (koneksi atau Pool asyncpg).
    """
    await conn.execute(
        _TANDAI_LOG_UJI,
        json.dumps({"category": "golden_set_eval",
                    "evaluation": {"case_id": case_id, "tester_user_id": tester_user_id}}, ensure_ascii=False),
        audit_id, user_id, branch_code)


async def tulis_audit(core_pool, *, user_id, branch_code, prompt_text,
                      ai_json_filter, generated_sql, execution_time_ms,
                      status, error_message, atomic_id: bool = False) -> int | None:
    """Audit keputusan pipeline — dipanggil pada sukses DAN kegagalan."""
    from app.services.database_source import current_tenant_row, source_metadata
    if current_tenant_row() is not None:
        ai_json_filter={**(ai_json_filter or {}),'database_source':source_metadata()}
    # Review 1.17: status muat katalog runtime (termasuk gagal muat) ikut setiap audit permintaan ini.
    from app.services.chat_deadline import request_state
    status_katalog = (request_state.get() or {}).get('katalog_runtime')
    if status_katalog and 'katalog_runtime' not in (ai_json_filter or {}):
        ai_json_filter={**(ai_json_filter or {}),'katalog_runtime':status_katalog}
    if generated_sql and isinstance(ai_json_filter, dict) and 'jalur_jawaban' not in ai_json_filter:
        from app.services.jawaban_katalog import jalur_jawaban
        ai_json_filter={**ai_json_filter,'jalur_jawaban':jalur_jawaban(generated_sql,ai_json_filter.get('stage_timing'))}
    json_filter = json.dumps(ai_json_filter, ensure_ascii=False) if ai_json_filter is not None else None
    # `ai_json_filter` di sini sudah berupa dict akhir (dengan jalur_jawaban dkk.), bukan teks JSON.
    kepala = kepala_dari_log(ai_json=ai_json_filter, status=status)
    insert_sql = (
        "INSERT INTO audit_logs (user_id, branch_code, prompt_text, "
        "ai_json_filter, generated_sql, execution_time_ms, status, "
        "error_message, kategori, kelas, provider, model, jalur_jawaban, hasil) "
        "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)")
    values = (
        user_id, branch_code, prompt_text,
        json_filter,
        generated_sql, execution_time_ms, status, error_message,
        kepala.kategori, kepala.kelas, kepala.provider, kepala.model, kepala.jalur_jawaban, kepala.hasil)
    turunan = dict(ai_json=ai_json_filter, prompt_text=prompt_text, kepala=kepala,
                   generated_sql=generated_sql, status=status)
    if hasattr(core_pool, "acquire"):
        # Pool asyncpg asli: kepala dan turunannya satu transaksi, id dari RETURNING (bukan dibaca ulang).
        audit_id = await sisip_log_di_kolam(core_pool, insert_sql, values, **turunan)
    elif hasattr(core_pool, "transaction") and hasattr(core_pool, "fetchval"):
        # Koneksi asyncpg milik pemanggil (mis. `catat_admin_wajib`): ikut transaksinya, turunan di savepoint.
        audit_id = await sisip_log(core_pool, insert_sql, values, **turunan)
    elif atomic_id:
        audit_id = await core_pool.fetchval(insert_sql + " RETURNING id", *values)
    elif status in ("error", "failed") and hasattr(core_pool, "fetchval"):
        try:
            audit_id = await core_pool.fetchval(insert_sql + " RETURNING id", *values)
            if audit_id == 0:
                # A legacy in-memory pool uses zero for unsupported fetchval queries.
                await core_pool.execute(insert_sql, *values)
                audit_id = None
        except AssertionError:
            # Minimal in-memory test pools may expose fetchval without supporting
            # INSERT ... RETURNING; keep their established execute contract.
            await core_pool.execute(insert_sql, *values)
            audit_id = None
    else:
        # Kolam tiruan minimal: kontrak `execute` lama, tanpa id dan tanpa turunan.
        await core_pool.execute(insert_sql, *values)
        audit_id = None

    if status in ("error", "failed") and audit_id is not None:
        try:
            from app.services.admin_error_incidents import record_admin_error_incident
            await record_admin_error_incident(
                core_pool, status=status, ai_json_filter=ai_json_filter,
                branch_code=branch_code, audit_id=audit_id)
        except Exception as error:
            logger.error("Insiden admin gagal disimpan (%s)", type(error).__name__)
    return audit_id
