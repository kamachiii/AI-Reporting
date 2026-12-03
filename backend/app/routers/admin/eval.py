"""Endpoints admin untuk Eval Harness Golden-Set (F2.7, docs v2 §6/§8).

Golden set per tenant (tabel `eval_cases`, migration 009):
- GET    /admin/tenants/{branch_code}/eval-cases          — daftar kasus
- POST   /admin/tenants/{branch_code}/eval-cases          — tambah kasus
- PUT    /admin/tenants/{branch_code}/eval-cases/{id}     — edit kasus
- DELETE /admin/tenants/{branch_code}/eval-cases/{id}     — hapus kasus

sql_harapan WAJIB lolos verifier (sql_guard.verify_sql) terhadap skema
EFEKTIF tenant (KB tabel_diizinkan/tabel_dilarang/kolom_dikecualikan) —
golden set yang salah tidak boleh masuk (422 gate+reason).

Eksekusi eval + riwayat (tabel `eval_runs`, migration 010):
- POST /admin/tenants/{branch_code}/eval-run?tester_user_id=... — jalankan
    golden set lewat Vanna sebagai pengguna aktif yang ditugaskan ke cabang.
    Parameter `batas` membatasi jumlah kasus; percakapan, audit, dan kuota
    mengikuti identitas pengguna tersebut.
- GET  /admin/tenants/{branch_code}/eval-runs?limit=5 — riwayat snapshot.

Semua endpoint di-guard `require_admin_role` (pola router admin lain) dan
ter-audit via tulis_audit (sukses maupun penolakan — pola tenants.py).
"""
import asyncio
import json
import logging
from typing import Literal

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.core.database import get_core_pool
from app.core.security import require_admin_role
from app.services.chat_pipeline import TenantTidakAda, resolve_tenant, \
    tulis_audit
from app.services.eval_runner import (
    _MAX_ROWS, _eksekusi_bandingkan, ambil_pengguna_eval, jalankan_eval,
    verifikasi_sql_harapan)
from app.services.tenant_pool import get_tenant_pool_manager

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin - Eval Harness"])


# Batas masukan form: kasus uji bukan tempat menyimpan teks bebas besar.
MAKS_PERTANYAAN = 500
MAKS_GILIRAN_AWAL = 5


class EvalCaseCreate(BaseModel):
    pertanyaan: str
    # Wajib untuk jenis "data". Untuk klarifikasi/penolakan diabaikan (runner tidak memakainya).
    sql_harapan: str = ""
    catatan: str | None = None
    jenis_harapan: Literal["data", "klarifikasi", "penolakan"] = "data"
    # Pertanyaan yang dijalankan lebih dulu dalam percakapan yang sama (pertanyaan lanjutan).
    giliran_awal: list[str] | None = None
    # Kosong = ikut bawaan: kasus penolakan nonaktif (bergantung pada izin akun penguji).
    aktif: bool | None = None


class EvalSqlPreview(BaseModel):
    sql_harapan: str


class EvalCaseUpdate(BaseModel):
    pertanyaan: str | None = None
    sql_harapan: str | None = None
    catatan: str | None = None
    aktif: bool | None = None
    # None = tidak diubah, daftar kosong = hapus semua giliran awal. Jenis kasus tidak dapat
    # diubah lewat sini: mengganti data menjadi penolakan mengubah arti kasusnya, jadi hapus
    # dan buat ulang.
    giliran_awal: list[str] | None = None


_KOLOM_CASE = ("id, pertanyaan, sql_harapan, catatan, aktif, "
               "jenis_harapan, giliran_awal, created_at, updated_at")


def _giliran_dari_baris(mentah) -> list[str]:
    """giliran_awal (JSONB, bisa berupa teks atau daftar) -> daftar teks."""
    if isinstance(mentah, str):
        try:
            mentah = json.loads(mentah)
        except ValueError:
            return []
    return [str(x) for x in mentah] if isinstance(mentah, list) else []


def _case_response(row) -> dict:
    """Baris eval_cases -> bentuk response (timestamp ISO string)."""
    return {
        "id": row["id"],
        "pertanyaan": row["pertanyaan"],
        "sql_harapan": row["sql_harapan"],
        "catatan": row["catatan"],
        "aktif": row["aktif"],
        "jenis_harapan": row["jenis_harapan"],
        "giliran_awal": _giliran_dari_baris(row["giliran_awal"]),
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


async def _audit(pool, user, branch_code: str, aksi: str, status: str,
                 pesan: str | None = None, extra: dict | None = None) -> None:
    """Audit operasi eval (pola tulis_audit chat_pipeline)."""
    try:
        await tulis_audit(
            pool, user_id=(user or {}).get("user_id"), branch_code=branch_code,
            prompt_text=f"[eval-{aksi}] {branch_code}",
            ai_json_filter=extra, generated_sql=None, execution_time_ms=None,
            status=status, error_message=pesan)
    except Exception as e:  # audit tidak pernah menggagalkan operasi
        logger.error("eval router: gagal menulis audit: %s", e)


async def _resolve_tenant_atau_404(pool, branch_code: str) -> dict:
    """Tenant utk cabang admin; TenantTidakAda -> 404 (konteks admin)."""
    try:
        return await resolve_tenant(pool, branch_code)
    except TenantTidakAda as e:
        raise HTTPException(status_code=404, detail=str(e))


# ===========================================================================
# CRUD eval-cases
# ===========================================================================
@router.get("/tenants/{branch_code}/eval-cases")
async def get_eval_cases(branch_code: str,
                         user: dict = Depends(require_admin_role)):
    """Daftar pertanyaan emas (golden set) milik tenant cabang ini."""
    try:
        pool = await get_core_pool()
        tenant = await _resolve_tenant_atau_404(pool, branch_code)
        rows = await pool.fetch(
            f"SELECT {_KOLOM_CASE} FROM eval_cases WHERE tenant_id = $1 "
            "ORDER BY id", tenant["tenant_id"])
        return [_case_response(r) for r in rows]
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching eval cases {branch_code}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


def _tolak_bentuk(alasan: str) -> HTTPException:
    return HTTPException(status_code=422, detail={"gate": "bentuk", "reason": alasan})


def _periksa_giliran(mentah) -> list[str]:
    """Daftar giliran awal yang dirapikan (spasi, entri kosong) dan dibatasi jumlah/panjangnya."""
    giliran = [g.strip() for g in (mentah or []) if isinstance(g, str) and g.strip()]
    if len(giliran) > MAKS_GILIRAN_AWAL:
        raise _tolak_bentuk(f"giliran awal maksimal {MAKS_GILIRAN_AWAL} pertanyaan")
    if any(len(g) > MAKS_PERTANYAAN for g in giliran):
        raise _tolak_bentuk(f"tiap giliran awal maksimal {MAKS_PERTANYAAN} karakter")
    return giliran


def _validasi_kasus_baru(payload: EvalCaseCreate) -> tuple[str, str, list[str]]:
    """Normalkan dan periksa bentuk kasus baru: (pertanyaan, sql_harapan, giliran_awal).

    Hanya bentuk. Verifier SQL dijalankan terpisah dan hanya untuk jenis "data".
    """
    pertanyaan = (payload.pertanyaan or "").strip()
    if not pertanyaan:
        raise _tolak_bentuk("pertanyaan tidak boleh kosong")
    if len(pertanyaan) > MAKS_PERTANYAAN:
        raise _tolak_bentuk(f"pertanyaan maksimal {MAKS_PERTANYAAN} karakter")
    giliran = _periksa_giliran(payload.giliran_awal)
    if payload.jenis_harapan != "data":
        return pertanyaan, "", giliran
    sql_harapan = (payload.sql_harapan or "").strip()
    if not sql_harapan:
        raise _tolak_bentuk("sql_harapan tidak boleh kosong")
    return pertanyaan, sql_harapan, giliran


@router.post("/tenants/{branch_code}/eval-cases/preview")
async def pratinjau_sql_harapan(branch_code: str, payload: EvalSqlPreview,
                                user: dict = Depends(require_admin_role)):
    """Pratinjau hasil SQL acuan sebelum disimpan sebagai kasus uji.

    SQL melewati verifier yang sama dengan penyimpanan kasus (default-deny, skema efektif),
    lalu dijalankan baca-saja di database cabang dengan batas waktu dan batas baris yang sama
    dengan pembanding evaluasi: paling banyak 20 baris pertama, yaitu yang benar-benar
    dibandingkan saat run. Tidak ada yang disimpan.
    """
    pool = None
    try:
        pool = await get_core_pool()
        tenant = await _resolve_tenant_atau_404(pool, branch_code)
        sql_harapan = (payload.sql_harapan or "").strip()
        if not sql_harapan:
            raise _tolak_bentuk("sql_harapan tidak boleh kosong")
        verdict = verifikasi_sql_harapan(tenant, sql_harapan)
        if not verdict["ok"]:
            await _audit(pool, user, branch_code, "case-preview", "error",
                         pesan=f"sql_harapan ditolak verifier: {verdict['reason']}",
                         extra={"gate": verdict["gate"]})
            raise HTTPException(status_code=422, detail={
                "gate": verdict["gate"], "reason": verdict["reason"]})
        pool_tenant = await get_tenant_pool_manager().get_pool(tenant)
        conn = await pool_tenant.acquire()
        try:
            kolom, baris = await _eksekusi_bandingkan(conn, verdict["detail"]["final_sql"])
        except Exception as e:
            await _audit(pool, user, branch_code, "case-preview", "error",
                         pesan=type(e).__name__)
            raise HTTPException(status_code=422, detail={
                "gate": "eksekusi",
                "reason": "SQL lolos verifier tetapi gagal dijalankan di database cabang "
                          f"({type(e).__name__}). Periksa sintaks atau tipe data."})
        finally:
            await pool_tenant.release(conn)
        await _audit(pool, user, branch_code, "case-preview", "success",
                     extra={"jumlah_baris": len(baris)})
        return {"kolom": kolom, "baris": baris, "jumlah_baris": len(baris),
                "batas_baris": _MAX_ROWS}
    except HTTPException:
        raise
    except TenantTidakAda as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error("Error preview eval %s: %s", branch_code, type(e).__name__)
        raise HTTPException(status_code=500, detail="Internal server error")


@router.post("/tenants/{branch_code}/eval-cases")
async def create_eval_case(branch_code: str, payload: EvalCaseCreate,
                           user: dict = Depends(require_admin_role)):
    """Tambah pertanyaan emas. sql_harapan diverifikasi dulu terhadap skema
    efektif — verifier menolak = 422 (golden set yang salah tidak masuk)."""
    try:
        pool = await get_core_pool()
        tenant = await _resolve_tenant_atau_404(pool, branch_code)

        pertanyaan, sql_harapan, giliran_awal = _validasi_kasus_baru(payload)
        jenis = payload.jenis_harapan

        if jenis == "data":
            verdict = verifikasi_sql_harapan(tenant, sql_harapan)
            if not verdict["ok"]:
                await _audit(pool, user, branch_code, "case-create", "error",
                             pesan=f"sql_harapan ditolak verifier: "
                                   f"{verdict['reason']}",
                             extra={"gate": verdict["gate"]})
                raise HTTPException(status_code=422, detail={
                    "gate": verdict["gate"], "reason": verdict["reason"]})

        # Kasus penolakan bergantung pada izin akun penguji: akun berizin luas berhak menjawab
        # dengan data, sehingga kasusnya baru bermakna dengan akun terbatas. Nonaktif bawaan.
        aktif = payload.aktif if payload.aktif is not None else jenis != "penolakan"
        row = await pool.fetchrow(
            f"INSERT INTO eval_cases (tenant_id, pertanyaan, sql_harapan, catatan, "
            f"jenis_harapan, giliran_awal, aktif) "
            f"VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7) RETURNING {_KOLOM_CASE}",
            tenant["tenant_id"], pertanyaan, sql_harapan, payload.catatan, jenis,
            json.dumps(giliran_awal, ensure_ascii=False) if giliran_awal else None, aktif)
        await _audit(pool, user, branch_code, "case-create", "success",
                     extra={"eval_case_id": row["id"], "pertanyaan": pertanyaan,
                            "jenis_harapan": jenis, "giliran_awal": len(giliran_awal)})
        return _case_response(row)
    except HTTPException:
        raise
    except Exception as e:
        if "duplicate key" in str(e).lower():
            raise HTTPException(
                status_code=400,
                detail=f"Pertanyaan emas ini sudah ada untuk cabang "
                       f"{branch_code} (UNIQUE tenant+pertanyaan).")
        logger.error(f"Error creating eval case {branch_code}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.put("/tenants/{branch_code}/eval-cases/{case_id}")
async def update_eval_case(branch_code: str, case_id: int,
                           payload: EvalCaseUpdate,
                           user: dict = Depends(require_admin_role)):
    """Edit pertanyaan emas (field yang dikirim saja yang berubah)."""
    try:
        pool = await get_core_pool()
        tenant = await _resolve_tenant_atau_404(pool, branch_code)
        lama = await pool.fetchrow(
            f"SELECT {_KOLOM_CASE} FROM eval_cases WHERE id = $1 "
            "AND tenant_id = $2", case_id, tenant["tenant_id"])
        if not lama:
            raise HTTPException(
                status_code=404,
                detail=f"Eval case #{case_id} tidak ditemukan untuk cabang "
                       f"'{branch_code}'.")

        pertanyaan = payload.pertanyaan \
            if payload.pertanyaan is not None else lama["pertanyaan"]
        pertanyaan = (pertanyaan or "").strip()
        if not pertanyaan:
            raise HTTPException(
                status_code=422, detail={
                    "gate": "bentuk",
                    "reason": "pertanyaan tidak boleh kosong"})
        if len(pertanyaan) > MAKS_PERTANYAAN:
            raise _tolak_bentuk(f"pertanyaan maksimal {MAKS_PERTANYAAN} karakter")
        # Kasus klarifikasi/penolakan tidak memakai SQL acuan: kiriman sql_harapan diabaikan.
        jenis_lama = lama["jenis_harapan"] or "data"
        sql_harapan = payload.sql_harapan \
            if payload.sql_harapan is not None and jenis_lama == "data" else lama["sql_harapan"]
        sql_harapan = (sql_harapan or "").strip()
        catatan = payload.catatan if payload.catatan is not None \
            else lama["catatan"]
        aktif = payload.aktif if payload.aktif is not None else lama["aktif"]
        if payload.giliran_awal is None:
            giliran_awal = _giliran_dari_baris(lama["giliran_awal"])
        else:
            giliran_awal = _periksa_giliran(payload.giliran_awal)

        # Validasi hanya bila teks SQL benar-benar berubah (hemat + idempotent)
        if sql_harapan != lama["sql_harapan"]:
            if not sql_harapan:
                raise HTTPException(
                    status_code=422, detail={
                        "gate": "bentuk",
                        "reason": "sql_harapan tidak boleh kosong"})
            verdict = verifikasi_sql_harapan(tenant, sql_harapan)
            if not verdict["ok"]:
                await _audit(pool, user, branch_code, "case-update", "error",
                             pesan=f"sql_harapan ditolak verifier: "
                                   f"{verdict['reason']}",
                             extra={"eval_case_id": case_id,
                                    "gate": verdict["gate"]})
                raise HTTPException(status_code=422, detail={
                    "gate": verdict["gate"], "reason": verdict["reason"]})

        # updated_at = kapan ISI kasus terakhir berubah (pertanyaan, SQL acuan, atau giliran awal),
        # bukan sembarang PUT. Menonaktifkan kasus atau mengubah catatan tidak mengubah arti
        # kasus, jadi tidak boleh membuat hasil run lama tampak usang di halaman Evaluasi.
        isi_berubah = (
            pertanyaan != (lama["pertanyaan"] or "").strip()
            or sql_harapan != (lama["sql_harapan"] or "").strip()
            or giliran_awal != _giliran_dari_baris(lama["giliran_awal"]))
        row = await pool.fetchrow(
            f"UPDATE eval_cases SET pertanyaan = $2, sql_harapan = $3, "
            f"catatan = $4, aktif = $5, giliran_awal = $7::jsonb, "
            f"updated_at = CASE WHEN $8::boolean THEN CURRENT_TIMESTAMP ELSE updated_at END "
            f"WHERE id = $1 AND tenant_id = $6 RETURNING {_KOLOM_CASE}",
            case_id, pertanyaan, sql_harapan, catatan, aktif,
            tenant["tenant_id"],
            json.dumps(giliran_awal, ensure_ascii=False) if giliran_awal else None,
            isi_berubah)
        if not row:
            raise HTTPException(
                status_code=404,
                detail=f"Eval case #{case_id} tidak ditemukan untuk cabang "
                       f"'{branch_code}'.")
        await _audit(pool, user, branch_code, "case-update", "success",
                     extra={"eval_case_id": case_id, "aktif": aktif,
                            "giliran_awal": len(giliran_awal)})
        return _case_response(row)
    except HTTPException:
        raise
    except Exception as e:
        if "duplicate key" in str(e).lower():
            raise HTTPException(
                status_code=400,
                detail="Pertanyaan emas baru bertabrakan dengan kasus lain "
                       "(UNIQUE tenant+pertanyaan).")
        logger.error(f"Error updating eval case {case_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.delete("/tenants/{branch_code}/eval-cases/{case_id}")
async def delete_eval_case(branch_code: str, case_id: int,
                           user: dict = Depends(require_admin_role)):
    """Hapus pertanyaan emas dari golden set."""
    try:
        pool = await get_core_pool()
        tenant = await _resolve_tenant_atau_404(pool, branch_code)
        # RETURNING supaya audit menyimpan pertanyaan yang dihapus: setelah baris hilang,
        # hanya ID yang tersisa dan tindakan yang tidak bisa dibatalkan ini tidak terlacak.
        row = await pool.fetchrow(
            "DELETE FROM eval_cases WHERE id = $1 AND tenant_id = $2 "
            "RETURNING id, pertanyaan, jenis_harapan",
            case_id, tenant["tenant_id"])
        if not row:
            raise HTTPException(
                status_code=404,
                detail=f"Eval case #{case_id} tidak ditemukan untuk cabang "
                       f"'{branch_code}'.")
        await _audit(pool, user, branch_code, "case-delete", "success",
                     extra={"eval_case_id": case_id,
                            "pertanyaan": row["pertanyaan"],
                            "jenis_harapan": row["jenis_harapan"]})
        return {"message": f"Eval case #{case_id} dihapus",
                "id": case_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting eval case {case_id}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


# ===========================================================================
# Eksekusi eval Vanna + riwayat
# ===========================================================================
# Review 3.7: run eval adalah job latar. Referensi task disimpan agar tidak dibuang garbage collector.
_RUN_LATAR: set = set()


def _jadwalkan(coro):
    """Jadwalkan job latar (dipisah supaya tes bisa menjalankannya secara terkendali)."""
    task = asyncio.get_running_loop().create_task(coro)
    _RUN_LATAR.add(task)
    task.add_done_callback(_RUN_LATAR.discard)
    return task


@router.post("/tenants/{branch_code}/eval-run", status_code=202)
async def run_eval(branch_code: str,
                   tester_user_id: int = Query(..., ge=1,
                       description="ID pengguna aktif yang berhak chat di cabang ini"),
                   batas: int | None = Query(default=None, ge=1,
                       description="Maks kasus per run (default semua kasus aktif)"),
                   user: dict = Depends(require_admin_role)):
    """Mulai run golden set lewat Vanna sebagai pengguna chat yang dipilih.

    Validasi (tenant, langganan AI, penguji) tetap sinkron. Kasus dijalankan di latar dan disimpan satu per
    satu; status dan kemajuan dibaca lewat GET eval-runs/{run_id}. Run kedua di cabang yang sama -> 409.
    """
    from app.services.eval_job import RunSedangBerjalan, jalankan_run_latar, mulai_run
    pool = None
    try:
        pool = await get_core_pool()
        tenant = await _resolve_tenant_atau_404(pool, branch_code)
        from app.services.ai_entitlements import check_ai_entitlement, AIEntitlementError
        try:
            await check_ai_entitlement(pool, branch_code)
        except AIEntitlementError as error:
            from app.services.query_failure import public_failure
            safe = public_failure(error.failure_info)
            if safe is None:
                logger.error("eval router: unsupported entitlement failure identity")
                raise HTTPException(
                    status_code=500, detail="Internal server error")
            raise HTTPException(status_code=403, detail={
                'message': safe['safe_reason'], 'failure': safe})
        tester = await ambil_pengguna_eval(
            pool, tester_user_id, branch_code)
        username = (user or {}).get("username") or "admin"
        # dijalankan_oleh = admin yang menekan tombol; penguji = akun yang menjawab pertanyaan.
        run_id = await mulai_run(pool, tenant["tenant_id"], dijalankan_oleh=username,
                                 penguji=tester.get("username"))

        async def catat_akhir(rid, akhir):
            await _audit(pool, user, branch_code, "run",
                         "success" if akhir["status"] == "selesai" else "error",
                         pesan=None if akhir["status"] == "selesai" else akhir["status"],
                         extra={"run_id": rid, "total": akhir["total"], "lulus": akhir["lulus"],
                                "pelanggaran_verifier": akhir["pelanggaran_verifier"],
                                "pass_rate": akhir["pass_rate"], "status": akhir["status"],
                                "engine": "vanna", "tester_user_id": tester["user_id"]})

        _jadwalkan(jalankan_run_latar(
            pool, run_id, branch_code, tester, batas=batas,
            tenant_pool_manager=get_tenant_pool_manager(), jalankan=jalankan_eval,
            catat_audit=catat_akhir))
        await _audit(pool, user, branch_code, "run-start", "success",
                     extra={"run_id": run_id, "engine": "vanna", "tester_user_id": tester["user_id"]})
        return {"run_id": run_id, "status": "berjalan", "branch_code": branch_code, "engine": "vanna",
                "dijalankan_dengan": {
                    "user_id": tester["user_id"],
                    "username": tester["username"],
                    "role": tester["role"],
                }}
    except HTTPException:
        raise
    except RunSedangBerjalan as e:
        raise HTTPException(status_code=409, detail={
            "message": "Run evaluasi lain untuk cabang ini masih berjalan. Tunggu sampai selesai.",
            "run_id": e.run_id})
    except TenantTidakAda as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionError as e:
        if pool is not None:
            await _audit(pool, user, branch_code, "run", "error",
                         pesan="tester_access_denied",
                         extra={"tester_user_id": tester_user_id})
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        logger.error("Vanna eval start failed for branch %s: %s",
                     branch_code, type(e).__name__)
        if pool is not None:
            await _audit(pool, user, branch_code, "run", "error",
                         pesan=type(e).__name__)
        raise HTTPException(status_code=500, detail="Internal server error")


# Kolom tambahan eval_runs dari migrasi 040 (kesehatan) dan 041 (penguji), dari yang terlengkap.
# Migrasi yang belum diterapkan tidak boleh membuat riwayat run gagal dimuat.
_VARIAN_KOLOM_RUN = (", kesehatan, penguji, status, rencana_total, alasan_berhenti, diperbarui_at",
                     ", kesehatan, penguji", ", kesehatan", "")


def _status_run(r) -> dict:
    """Status job (migrasi 050). Run lama tanpa kolom ini dianggap selesai."""
    return {
        "status": r.get("status") or "selesai",
        "rencana_total": r.get("rencana_total"),
        "alasan_berhenti": r.get("alasan_berhenti"),
        "diperbarui_at": r["diperbarui_at"].isoformat() if r.get("diperbarui_at") else None,
    }


async def _ambil_dengan_varian(jalankan):
    """Jalankan query dengan kolom terlengkap yang ada; `jalankan(tambahan)` mengembalikan awaitable."""
    for indeks, tambahan in enumerate(_VARIAN_KOLOM_RUN):
        try:
            return await jalankan(tambahan)
        except asyncpg.UndefinedColumnError:
            if indeks == len(_VARIAN_KOLOM_RUN) - 1:
                raise


@router.get("/tenants/{branch_code}/eval-runs")
async def get_eval_runs(branch_code: str, limit: int = Query(default=5, ge=1,
                        le=50),
                        user: dict = Depends(require_admin_role)):
    """Riwayat evaluasi; run tanpa engine tercatat berasal dari runner legacy."""
    try:
        pool = await get_core_pool()
        tenant = await _resolve_tenant_atau_404(pool, branch_code)
        rows = await _ambil_dengan_varian(lambda tambahan: pool.fetch(
            "SELECT id, total, lulus, pelanggaran_verifier, pass_rate, "
            f"dijalankan_oleh, created_at, engine{tambahan} FROM eval_runs "
            "WHERE tenant_id = $1 "
            "ORDER BY created_at DESC, id DESC LIMIT $2",
            tenant["tenant_id"], limit))
        return [{
            "id": r["id"], "total": r["total"], "lulus": r["lulus"],
            # None = run lama yang belum dinilai (sebelum migrasi 040).
            "kesehatan": r.get("kesehatan"),
            # None = run lama tanpa catatan penguji (sebelum migrasi 041): pakai dijalankan_oleh.
            "penguji": r.get("penguji"),
            "pelanggaran_verifier": r["pelanggaran_verifier"],
            "pass_rate": float(r["pass_rate"]),
            "dijalankan_oleh": r["dijalankan_oleh"],
            "engine": r.get("engine") or "legacy",
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            **_status_run(r),
        } for r in rows]
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching eval runs {branch_code}: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


# Kunci hasil per kasus yang boleh keluar lewat rincian run. SQL yang dihasilkan AI sengaja tidak
# ikut: halaman rincian menjawab "kasus mana yang gagal dan kenapa", bukan menampilkan SQL.
_KUNCI_RINCIAN_KASUS = ("id", "pertanyaan", "status", "durasi_s", "llm_calls", "llm_tokens")
_MAKS_ALASAN = 300


def _rincian_kasus(mentah) -> list[dict]:
    """detail eval_runs (JSON teks atau daftar) -> daftar kasus yang aman dan ringkas."""
    if isinstance(mentah, str):
        try:
            mentah = json.loads(mentah)
        except ValueError:
            return []
    if not isinstance(mentah, list):
        return []
    hasil = []
    for kasus in mentah:
        if not isinstance(kasus, dict):
            continue
        item = {k: kasus.get(k) for k in _KUNCI_RINCIAN_KASUS}
        item["alasan"] = str(kasus.get("alasan") or "")[:_MAKS_ALASAN]
        hasil.append(item)
    return hasil


@router.get("/tenants/{branch_code}/eval-runs/{run_id}")
async def get_eval_run_detail(branch_code: str, run_id: int,
                              user: dict = Depends(require_admin_role)):
    """Rincian satu run: ringkasan dan hasil tiap kasus (tanpa SQL yang dihasilkan AI)."""
    try:
        pool = await get_core_pool()
        tenant = await _resolve_tenant_atau_404(pool, branch_code)
        r = await _ambil_dengan_varian(lambda tambahan: pool.fetchrow(
            "SELECT id, total, lulus, pelanggaran_verifier, pass_rate, dijalankan_oleh, "
            f"created_at, engine, detail{tambahan} FROM eval_runs "
            "WHERE id = $1 AND tenant_id = $2", run_id, tenant["tenant_id"]))
        if not r:
            raise HTTPException(
                status_code=404,
                detail=f"Run #{run_id} tidak ditemukan untuk cabang '{branch_code}'.")
        return {
            "id": r["id"], "total": r["total"], "lulus": r["lulus"],
            "kesehatan": r.get("kesehatan"),
            "penguji": r.get("penguji"),
            "pelanggaran_verifier": r["pelanggaran_verifier"],
            "pass_rate": float(r["pass_rate"]),
            "dijalankan_oleh": r["dijalankan_oleh"],
            "engine": r.get("engine") or "legacy",
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            **_status_run(r),
            "detail": _rincian_kasus(r["detail"]),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching eval run {run_id} {branch_code}: {type(e).__name__}")
        raise HTTPException(status_code=500, detail="Internal server error")
