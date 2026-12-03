"""Query golden set (`eval_cases`) dan riwayat run (`eval_runs`) untuk router `admin/eval` (review 4.3, TD-17).

Hanya pembacaan dan penulisan data. Validasi kasus, verifier SQL acuan, audit, dan pesan HTTP tetap di router.
Pool diterima dari router.
"""
from __future__ import annotations

import asyncpg

KOLOM_CASE = ("id, pertanyaan, sql_harapan, catatan, aktif, "
              "jenis_harapan, giliran_awal, created_at, updated_at")

# Kolom tambahan eval_runs dari migrasi 040 (kesehatan) dan 041 (penguji), dari yang terlengkap.
# Migrasi yang belum diterapkan tidak boleh membuat riwayat run gagal dimuat.
VARIAN_KOLOM_RUN = (", kesehatan, penguji, status, rencana_total, alasan_berhenti, diperbarui_at",
                    ", kesehatan, penguji", ", kesehatan", "")


async def daftar_kasus(pool, tenant_id: int):
    return await pool.fetch(
        f"SELECT {KOLOM_CASE} FROM eval_cases WHERE tenant_id = $1 "
        "ORDER BY id", tenant_id)


async def sisipkan_kasus(pool, tenant_id: int, pertanyaan: str, sql_harapan: str, catatan, jenis: str,
                         giliran_json: str | None, aktif: bool):
    return await pool.fetchrow(
        f"INSERT INTO eval_cases (tenant_id, pertanyaan, sql_harapan, catatan, "
        f"jenis_harapan, giliran_awal, aktif) "
        f"VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7) RETURNING {KOLOM_CASE}",
        tenant_id, pertanyaan, sql_harapan, catatan, jenis, giliran_json, aktif)


async def ambil_kasus(pool, case_id: int, tenant_id: int):
    return await pool.fetchrow(
        f"SELECT {KOLOM_CASE} FROM eval_cases WHERE id = $1 "
        "AND tenant_id = $2", case_id, tenant_id)


async def perbarui_kasus(pool, case_id: int, tenant_id: int, *, pertanyaan: str, sql_harapan: str, catatan,
                         aktif: bool, giliran_json: str | None, isi_berubah: bool):
    """`isi_berubah` menentukan apakah updated_at ikut maju (hanya bila arti kasus berubah)."""
    return await pool.fetchrow(
        f"UPDATE eval_cases SET pertanyaan = $2, sql_harapan = $3, "
        f"catatan = $4, aktif = $5, giliran_awal = $7::jsonb, "
        f"updated_at = CASE WHEN $8::boolean THEN CURRENT_TIMESTAMP ELSE updated_at END "
        f"WHERE id = $1 AND tenant_id = $6 RETURNING {KOLOM_CASE}",
        case_id, pertanyaan, sql_harapan, catatan, aktif,
        tenant_id, giliran_json, isi_berubah)


async def hapus_kasus(pool, case_id: int, tenant_id: int):
    # RETURNING supaya audit menyimpan pertanyaan yang dihapus: setelah baris hilang,
    # hanya ID yang tersisa dan tindakan yang tidak bisa dibatalkan ini tidak terlacak.
    return await pool.fetchrow(
        "DELETE FROM eval_cases WHERE id = $1 AND tenant_id = $2 "
        "RETURNING id, pertanyaan, jenis_harapan",
        case_id, tenant_id)


async def _ambil_dengan_varian(jalankan):
    """Jalankan query dengan kolom terlengkap yang ada; `jalankan(tambahan)` mengembalikan awaitable."""
    for indeks, tambahan in enumerate(VARIAN_KOLOM_RUN):
        try:
            return await jalankan(tambahan)
        except asyncpg.UndefinedColumnError:
            if indeks == len(VARIAN_KOLOM_RUN) - 1:
                raise


async def daftar_run(pool, tenant_id: int, limit: int):
    return await _ambil_dengan_varian(lambda tambahan: pool.fetch(
        "SELECT id, total, lulus, pelanggaran_verifier, pass_rate, "
        f"dijalankan_oleh, created_at, engine{tambahan} FROM eval_runs "
        "WHERE tenant_id = $1 "
        "ORDER BY created_at DESC, id DESC LIMIT $2",
        tenant_id, limit))


async def ambil_run(pool, run_id: int, tenant_id: int):
    return await _ambil_dengan_varian(lambda tambahan: pool.fetchrow(
        "SELECT id, total, lulus, pelanggaran_verifier, pass_rate, dijalankan_oleh, "
        f"created_at, engine, detail{tambahan} FROM eval_runs "
        "WHERE id = $1 AND tenant_id = $2", run_id, tenant_id))
