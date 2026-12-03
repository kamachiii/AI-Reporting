"""Eval golden set sebagai job latar (review 3.7).

- Satu run berjalan per cabang: indeks unik parsial `uq_eval_runs_satu_berjalan` (migrasi 050) berlaku
  lintas worker. Run kedua ditolak dengan `RunSedangBerjalan`.
- Setiap kasus yang selesai langsung disimpan ke baris run, jadi kuota habis, timeout, atau server berhenti
  di tengah tidak menghapus kasus yang sudah dijawab. Run seperti itu berstatus `terhenti` dan kesehatannya
  `tidak_sah` (bukan ukuran akurasi).
- Run `berjalan` yang tidak bergerak lebih dari `BATAS_MACET_MENIT` dianggap terputus (worker mati) dan
  ditandai `terhenti` saat run baru diminta, supaya kunci cabang tidak tertahan selamanya.
"""
from __future__ import annotations

import asyncio
import json
import logging

import asyncpg

from app.services.eval_runner import nilai_kesehatan_run

logger = logging.getLogger(__name__)

BATAS_MACET_MENIT = 15


class RunSedangBerjalan(RuntimeError):
    def __init__(self, run_id: int | None):
        self.run_id = run_id
        super().__init__("Run evaluasi lain untuk cabang ini masih berjalan.")


def _ringkas(detail: list[dict]) -> dict:
    total = len(detail)
    lulus = sum(k.get("status") in {"persis", "semantik"} for k in detail)
    pelanggaran = sum(k.get("status") == "pelanggaran" for k in detail)
    return {"total": total, "lulus": lulus, "pelanggaran_verifier": pelanggaran,
            "pass_rate": lulus / total if total else 0.0}


async def mulai_run(pool, tenant_id: int, *, dijalankan_oleh: str, penguji: str | None) -> int:
    await pool.execute(
        "UPDATE eval_runs SET status = 'terhenti', kesehatan = 'tidak_sah', selesai_at = now(), "
        "alasan_berhenti = 'Proses terputus: tidak ada kemajuan lebih dari "
        f"{BATAS_MACET_MENIT} menit.' "
        "WHERE tenant_id = $1 AND status = 'berjalan' "
        "AND diperbarui_at < now() - make_interval(mins => $2)", tenant_id, BATAS_MACET_MENIT)
    try:
        return await pool.fetchval(
            "INSERT INTO eval_runs (tenant_id, total, lulus, pelanggaran_verifier, pass_rate, detail, "
            "dijalankan_oleh, engine, penguji, status, diperbarui_at) "
            "VALUES ($1, 0, 0, 0, 0, '[]'::jsonb, $2, 'vanna', $3, 'berjalan', now()) RETURNING id",
            tenant_id, dijalankan_oleh, penguji)
    except asyncpg.UniqueViolationError:
        berjalan = await pool.fetchval(
            "SELECT id FROM eval_runs WHERE tenant_id = $1 AND status = 'berjalan'", tenant_id)
        raise RunSedangBerjalan(berjalan) from None


async def simpan_kemajuan(pool, run_id: int, detail: list[dict], rencana_total: int) -> None:
    r = _ringkas(detail)
    await pool.execute(
        "UPDATE eval_runs SET detail = $2::jsonb, total = $3, lulus = $4, pelanggaran_verifier = $5, "
        "pass_rate = $6, rencana_total = $7, diperbarui_at = now() WHERE id = $1 AND status = 'berjalan'",
        run_id, json.dumps(detail, ensure_ascii=False, default=str), r["total"], r["lulus"],
        r["pelanggaran_verifier"], float(r["pass_rate"]), rencana_total)


async def selesaikan_run(pool, run_id: int, detail: list[dict], *, status: str,
                         alasan: str | None = None) -> dict:
    r = _ringkas(detail)
    kesehatan = nilai_kesehatan_run(detail)["status"] if status == "selesai" else "tidak_sah"
    await pool.execute(
        "UPDATE eval_runs SET detail = $2::jsonb, total = $3, lulus = $4, pelanggaran_verifier = $5, "
        "pass_rate = $6, status = $7, kesehatan = $8, alasan_berhenti = $9, selesai_at = now(), "
        "diperbarui_at = now() WHERE id = $1",
        run_id, json.dumps(detail, ensure_ascii=False, default=str), r["total"], r["lulus"],
        r["pelanggaran_verifier"], float(r["pass_rate"]), status, kesehatan, alasan)
    return {**r, "status": status, "kesehatan": kesehatan, "alasan_berhenti": alasan}


async def jalankan_run_latar(pool, run_id: int, branch_code: str, tester: dict, *, batas,
                             tenant_pool_manager, jalankan, catat_audit=None) -> dict:
    """Jalankan kasus, simpan tiap kasus, lalu tutup run dengan status akhir yang jujur."""
    from app.services.chat_deadline import ChatCleanupError
    from app.services.chat_pipeline import KuotaTokenHabis

    tersimpan: list[dict] = []

    async def saat_kasus(detail, rencana_total):
        tersimpan[:] = detail
        await simpan_kemajuan(pool, run_id, detail, rencana_total)

    try:
        hasil = await jalankan(pool, branch_code, tester, batas=batas,
                               tenant_pool_manager=tenant_pool_manager, saat_kasus=saat_kasus)
        akhir = await selesaikan_run(pool, run_id, hasil["detail"], status="selesai")
    except asyncio.CancelledError:
        await asyncio.shield(selesaikan_run(pool, run_id, tersimpan, status="terhenti",
                                            alasan="Server berhenti sebelum run selesai."))
        raise
    except KuotaTokenHabis as error:
        akhir = await selesaikan_run(pool, run_id, tersimpan, status="terhenti",
                                     alasan=f"Kuota habis: {str(error)[:200]}")
    except ChatCleanupError:
        akhir = await selesaikan_run(pool, run_id, tersimpan, status="terhenti",
                                     alasan="Pembersihan permintaan chat gagal; run dihentikan.")
    except Exception as error:
        logger.error("Eval latar run %s gagal: %s", run_id, type(error).__name__)
        status = "terhenti" if tersimpan else "gagal"
        akhir = await selesaikan_run(pool, run_id, tersimpan, status=status,
                                     alasan=f"Galat teknis ({type(error).__name__}).")
    if catat_audit is not None:
        try:
            await catat_audit(run_id, akhir)
        except Exception as error:
            logger.error("Audit akhir eval run %s gagal: %s", run_id, type(error).__name__)
    return akhir
