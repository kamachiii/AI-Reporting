"""Penulisan log audit: kepala `audit_logs` dan baris turunannya dalam satu transaksi (Fase B).

`sisip_log` menyisipkan kepala dengan `RETURNING id`, lalu menulis baris turunan di savepoint terpisah. Kegagalan
turunan hanya membatalkan savepoint: kepala tetap tersimpan dan id-nya dikembalikan, sebab kepala adalah catatan
yang tidak boleh hilang dan turunan bisa diisi ulang dari `ai_json_filter` oleh skrip backfill.

Semua fungsi menerima `ai_json` yang SUDAH didecode (lihat docstring `audit_struktur`).
"""
from __future__ import annotations

import json
import logging

import asyncpg

from app.services import audit_struktur
from app.services.audit_struktur import Kepala

logger = logging.getLogger(__name__)

_SISIP_TINDAKAN_ADMIN = (
    "INSERT INTO audit_tindakan_admin (audit_id, aksi, objek) VALUES ($1, $2, $3) "
    "ON CONFLICT (audit_id) DO NOTHING")

_TANDAI_LOG_UJI = (
    "UPDATE audit_logs SET ai_json_filter = COALESCE(ai_json_filter, '{}'::jsonb) || $1::jsonb, "
    "kategori = 'golden_set_eval', kelas = 'uji' "
    "WHERE id = $2 AND user_id = $3 AND branch_code = $4")


async def tulis_turunan(conn, audit_id: int, *, ai_json, prompt_text, kepala: Kepala) -> None:
    """Tulis baris turunan log `audit_id`. Log kelas `admin` mendapat satu baris `audit_tindakan_admin`."""
    if kepala.kelas == "admin":
        aksi, objek = audit_struktur.tindakan_admin(
            ai_json=ai_json, prompt_text=prompt_text, kategori=kepala.kategori)
        await conn.execute(_SISIP_TINDAKAN_ADMIN, audit_id, aksi, objek)


async def sisip_log(conn, insert_sql: str, values: tuple, *, ai_json, prompt_text, kepala: Kepala) -> int:
    """Sisipkan kepala (`insert_sql` TANPA `RETURNING`), lalu turunannya di savepoint; kembalikan id kepala.

    `conn` adalah koneksi asyncpg yang sudah berada di dalam transaksi (milik `sisip_log_di_kolam` atau pemanggil).
    """
    audit_id = await conn.fetchval(insert_sql + " RETURNING id", *values)
    try:
        async with conn.transaction():
            await tulis_turunan(conn, audit_id, ai_json=ai_json, prompt_text=prompt_text, kepala=kepala)
    except asyncpg.PostgresError as error:
        logger.warning("Turunan audit %s gagal ditulis, kepala tetap tersimpan (%s)", audit_id, type(error).__name__)
    return audit_id


async def sisip_log_di_kolam(pool, insert_sql: str, values: tuple, *, ai_json, prompt_text, kepala: Kepala) -> int:
    """Seperti `sisip_log`, dengan koneksi dan transaksi sendiri dari `pool` (asyncpg Pool)."""
    async with pool.acquire() as conn, conn.transaction():
        return await sisip_log(conn, insert_sql, values, ai_json=ai_json, prompt_text=prompt_text, kepala=kepala)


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
