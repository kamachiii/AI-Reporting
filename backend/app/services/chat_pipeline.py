"""Helper chat bersama untuk jalur Vanna SDK.

Router chat aktif memakai Agent Vanna. Modul ini menyediakan resolver tenant,
audit, percakapan, penyiapan skema efektif, dan pemeriksaan kuota token yang
masih dipakai Vanna serta endpoint admin.

Jalur lama (tier1/tier2, `proses_pertanyaan`, replay SQL Memory, antrean
promosi KB) sudah dihapus — lihat `sql/migrations/032_hapus_mesin_memori.sql`.
Tidak ada lagi pencocokan pertanyaan ternormalisasi maupun replay SQL; jawaban
selalu dihasilkan model dari skema efektif + KB tenant.
"""
import json
import logging
import re
from datetime import datetime

from app.core.config import settings

from app.services.audit_struktur import kepala_dari_log
from app.services.audit_tulis import sisip_log, sisip_log_di_kolam
from app.services.knowledge_base import (
    muat_kb_gabungan,
    suntikkan_relasi_ke_skema,
)
from app.services.query_executor import verify_and_execute
from app.services.role_guard import (
    RoleDitolak,
    RolePermissionUnavailable,
    ambil_izin_role,
    bisnis_role_user,
    catat_gagal_scope_role,
    komposisikan_izin,
)

logger = logging.getLogger(__name__)

# Normalisasi mempertahankan arti operator dan merapikan tanda baca.
_TANDA_BACA_RE = re.compile(r"[^\w\s]", re.UNICODE)
_SPASI_RE = re.compile(r"\s+")

_STATUS_SUCCESS = "success"
_STATUS_REJECTED = "rejected"
_STATUS_ERROR = "error"

_CONF_A = "A"
_CONF_B = "B"
_CONF_C = "C"


# ===========================================================================
# Exception domain (router memetakan ke HTTP)
# ===========================================================================
class TenantTidakAda(Exception):
    """Cabang belum terhubung sebagai tenant / tenant nonaktif (409)."""


class SkemaTidakTersedia(Exception):
    """Tenant terhubung tetapi schema_config_json belum diintrospeksi (409)."""


class VerifierDitolak(Exception):
    """Verifier menolak SQL (gerbang mana pun) — bawa verdict utuh (422)."""

    def __init__(self, verdict: dict):
        self.verdict = verdict
        super().__init__(verdict.get("reason") or "verifier menolak SQL")


class KuotaTokenHabis(Exception):
    """Kuota analisis AI harian untuk cabang telah habis (429)."""
    failure_info: dict | None = None


# ===========================================================================
# Helper murni / pembacaan
# ===========================================================================
_OPERATOR_SUBSTITUTIONS = [
    (re.compile(r">="), " _gte_ "),
    (re.compile(r"<="), " _lte_ "),
    (re.compile(r"!=|<>"), " _neq_ "),
    (re.compile(r">"), " _gt_ "),
    (re.compile(r"<"), " _lt_ "),
    (re.compile(r"="), " _eq_ "),
    (re.compile(r"\+"), " _plus_ "),
    (re.compile(r"%"), " _pct_ "),
]


def normalisasi_pertanyaan(pertanyaan: str) -> str:
    """Lowercase + preserving operator makna + strip tanda baca umum + rapikan spasi.

    Operator logika & aritmatika (>=, <=, !=, >, <, =, +, %) dikonversi ke token
    eksplisit agar pertanyaan dengan maksud komparasi berbeda tetap memiliki
    normalisasi berbeda.
    """
    if not pertanyaan:
        return ""
    teks = pertanyaan.lower()
    for pattern, pengganti in _OPERATOR_SUBSTITUTIONS:
        teks = pattern.sub(pengganti, teks)
    tanpa_tanda = _TANDA_BACA_RE.sub(" ", teks)
    return _SPASI_RE.sub(" ", tanpa_tanda).strip()


def _parse_json_mungkin_str(raw):
    """Kolom JSONB asyncpg datang sebagai string (pool inti tanpa codec) —
    terima juga dict bila codec aktif. Rusak/None -> None (pemanggil punya
    jalur fallback, KB/skema rusak tidak boleh menjatuhkan pipeline)."""
    if raw is None:
        return None
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw) if isinstance(raw, str) else None
    except (ValueError, TypeError):
        return None


def _parse_schema_config(raw) -> dict:
    """schema_config_json wajib objek dengan 'tables' — syarat verifier."""
    data = _parse_json_mungkin_str(raw)
    if not isinstance(data, dict) or not data.get("tables"):
        raise SkemaTidakTersedia(
            "Skema database tenant belum tersedia. Hubungi administrator "
            "untuk menjalankan introspeksi skema.")
    return data


# Ambang gagal-cepat: skema dengan tabel lebih banyak dari ini WAJIB punya
# allowlist — prompt planner & whitelist verifier tidak realistis untuk skema
# raksasa (kasus nyata tenant: 2.387 tabel).
_SKEMA_MAX_TABEL = 150


def _siapkan_skema_efektif(schema_config: dict, tabel_dilarang: list[str],
                           tabel_diizinkan: list[str],
                           kolom_dikecualikan: list[str], *,
                           allow_large_schema: bool = False) -> tuple[dict, list[str]]:
    """Skema penuh tenant -> skema EFEKTIF untuk seluruh tahap downstream.

    Urutan pemotongan (terikat keputusan):
    1. `tabel_dilarang` SELALU dipotong lebih dulu — DILARANG menang atas
       DIIZINKAN bila satu tabel masuk dua daftar sekaligus.
    2. Bila `tabel_diizinkan` terisi, sisa skema disempitkan HANYA ke tabel
       pada allowlist; struktur kolom/FK tabel yang lolos dipertahankan apa
       adanya. Nama allowlist yang tidak ada di skema DIABAIKAN dan
       dikembalikan di `tabel_diabaikan` untuk catatan audit/log.
    3. `kolom_dikecualikan` membuang kolom (exact match "tabel.kolom") dari
       sisa tabel — entri yang tidak cocok diabaikan senyap. Skema efektif
       yang sama dipakai verifier, jadi SQL yang memakai kolom terbuang
       otomatis ditolak gerbang whitelist tanpa perubahan verifier.

    Bila allowlist kosong dan jumlah tabel melewati _SKEMA_MAX_TABEL — atau
    allowlist terisi tetapi tidak cocok satu tabel pun — -> VerifierDitolak
    dengan verdict sintetis gate "skema" (dipetakan 422 oleh router lewat
    pola error map verifier yang sudah ada; tanpa class error baru).

    `allow_large_schema=True` hanya dipakai bila batas tabel sudah ditentukan
    oleh izin role yang tersimpan. Izin itu sudah memotong skema, jadi ambang
    gagal-cepat milik jalur tenant tanpa izin tidak boleh menolaknya.
    """
    tables = dict(schema_config.get("tables") or {})
    semua_tabel_db = set(tables.keys())
    for nama in tabel_dilarang or []:
        tables.pop(nama, None)  # dilarang menang: buang sebelum allowlist

    tabel_diabaikan: list[str] = []
    if tabel_diizinkan:
        saring = set(tabel_diizinkan)
        tabel_diabaikan = sorted({n for n in tabel_diizinkan if n not in tables})
        tables = {n: t for n, t in tables.items() if n in saring}
        if not tables:
            raise VerifierDitolak({
                "ok": False, "gate": "skema",
                "reason": "tabel_diizinkan tidak cocok dengan skema tenant "
                          "(tidak ada nama yang dikenal). Periksa kembali "
                          "allowlist di Knowledge Base."})
    elif len(tables) > _SKEMA_MAX_TABEL and not allow_large_schema:
        raise VerifierDitolak({
            "ok": False, "gate": "skema",
            "reason": f"Skema tenant terlalu besar ({len(tables)} tabel). "
                      "Admin perlu menetapkan tabel_diizinkan di Knowledge "
                      "Base."})

    # 3. Buang kolom dikecualikan (exact match "tabel.kolom"). Entri tabel
    #    yang berubah diganti salinan BARU — info dict milik schema_config
    #    asal jangan dimutasi in-place (pemanggil masih memegang referensi).
    if kolom_dikecualikan:
        dibuang = set(kolom_dikecualikan)
        for nama, info in tables.items():
            kolom_lama = info.get("columns") or []
            kolom_baru = [c for c in kolom_lama
                          if f"{nama}.{c.get('name')}" not in dibuang]
            if len(kolom_baru) != len(kolom_lama):
                info_baru = dict(info)
                info_baru["columns"] = kolom_baru
                tables[nama] = info_baru

    skema = dict(schema_config)  # pertahankan kunci lain (introspected_at, dll)
    skema["_all_tables"] = semua_tabel_db
    skema["tables"] = tables
    return skema, tabel_diabaikan


_SQL_TENANT = (
    "SELECT t.id AS tenant_id, t.branch_code, t.daily_token_quota, t.daily_cost_quota_usd, t.schema_config_json, "
    "       t.knowledge_base, t.is_active AS tenant_aktif, "
    # Kolom dibaca langsung (migrasi 051/052): to_jsonb(t) menyalin skema dan KB (~1 MB) per baris.
    "       t.zona_waktu_data, coalesce(t.kesiapan_wajib, FALSE) AS kesiapan_wajib, "
    "       b.is_active AS branch_aktif, c.is_active AS company_aktif, "
    "       dc.id AS db_connection_id, dc.db_host, dc.db_port, dc.db_name, "
    "       dc.db_username, dc.db_password, dc.db_engine, dc.db_schemas, dc.connection_options, dc.source_revision, dc.is_active AS koneksi_aktif, "
    "       (SELECT COUNT(*) FROM tenants shared WHERE shared.db_connection_id = t.db_connection_id AND shared.diputus_pada IS NULL) AS connection_tenant_count "
    "FROM tenants t "
    "JOIN branches b ON b.code = t.branch_code "
    "JOIN companies c ON c.code = b.company_code "
    "JOIN db_connections dc ON dc.id = t.db_connection_id "
    "WHERE t.branch_code = $1")


async def resolve_tenant(core_pool, branch_code: str) -> dict:
    """Tenant + koneksi DB untuk satu cabang; tidak ada/nonaktif -> error."""
    row = await core_pool.fetchrow(_SQL_TENANT, branch_code)
    if not row:
        raise TenantTidakAda(
            f"Cabang '{branch_code}' belum terhubung ke database tenant.")
    if not (row["tenant_aktif"] and row["branch_aktif"]
            and row["company_aktif"] and row["koneksi_aktif"]):
        raise TenantTidakAda(
            f"Akses tenant untuk cabang '{branch_code}' sedang nonaktif.")
    if int(row.get("connection_tenant_count") or 1) > 1:
        try:
            await tulis_audit(
                core_pool, user_id=None, branch_code=branch_code,
                prompt_text="[shared_database_without_row_scope]",
                ai_json_filter={
                    "category": "row_scope_configuration",
                    "mode": "rbac",
                    "reason_code": "shared_connection_without_verified_row_scope",
                }, generated_sql=None, execution_time_ms=None,
                status="error",
                error_message="shared_connection_without_verified_row_scope",
            )
        except Exception as error:
            logger.error("Audit shared DB tanpa row-scope gagal (%s)",
                         type(error).__name__)
        raise TenantTidakAda(
            "Akses dihentikan karena koneksi database dipakai beberapa cabang "
            "tanpa aturan isolasi baris yang terverifikasi.")
    return dict(row)



# --- Catatan: konfirmasi/penolakan SQL memory dihapus (migrasi 032) -------
# Jalur jawaban hanya Vanna SDK; tabel sql_memory & promosi_kb sudah tidak ada.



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


def judul_percakapan(pertanyaan: str) -> str:
    """Judul arsip yang layak dibaca dari pertanyaan pertama.

    Potongan mentah menghasilkan entri seperti "pe" atau beberapa baris kembar;
    judul dipendekkan pada batas kata dan diberi fallback bila terlalu pendek.
    """
    teks = " ".join((pertanyaan or "").split()).strip(" ?!.,;:")
    if len(teks) < 4:
        return "Percakapan baru"
    if len(teks) > 60:
        potong = teks[:60].rsplit(" ", 1)[0].rstrip(" ,;:-")
        teks = potong or teks[:60]
    return teks[0].upper() + teks[1:]


async def ambil_atau_buat_conversation(core_pool, user_id: int,
                                       branch_code: str, judul: str,
                                       conversation_id: int | None = None) -> int:
    """Satu conversation per (user, branch) — pakai conversation_id jika valid, atau buat baru."""
    if conversation_id is not None:
        valid_cid = await core_pool.fetchval(
            "SELECT id FROM conversations WHERE id = $1 AND user_id = $2 AND branch_code = $3",
            conversation_id, user_id, branch_code)
        if valid_cid is not None:
            try:
                await core_pool.execute(
                    "UPDATE conversations SET updated_at = CURRENT_TIMESTAMP WHERE id = $1",
                    valid_cid)
            except Exception as error:
                logger.warning("Waktu percakapan %s tidak diperbarui (%s)", valid_cid, type(error).__name__)
            return valid_cid

    clean_title = judul_percakapan(judul)
    return await core_pool.fetchval(
        "INSERT INTO conversations (user_id, branch_code, title) "
        "VALUES ($1, $2, $3) RETURNING id", user_id, branch_code, clean_title)


async def simpan_pesan(core_pool, conversation_id: int, role: str,
                       content: str) -> None:
    if role == "assistant":
        from app.services.ai_usage import attach_usage
        try:
            response=attach_usage(json.loads(content))
            from app.services.database_source import current_tenant_row,source_metadata
            if current_tenant_row() is not None:response.setdefault('database_source',source_metadata())
            content = json.dumps(response, ensure_ascii=False, default=str)
        except (ValueError, TypeError):
            pass
    await core_pool.execute(
        "INSERT INTO messages (conversation_id, role, content) "
        "VALUES ($1, $2, $3)", conversation_id, role, content)


# --- Jalur lama tier1/tier2 dihapus (migrasi 032) -------------------------
# Di bawah ini hanya sisa helper yang masih dipakai jalur Vanna SDK.

async def _cek_kuota_token(core_pool, branch_code: str, kuota_harian: int | None,
                           kuota_usd_harian=None) -> None:
    """Check subscription entitlement and configured tenant AI caps."""
    from app.services.ai_entitlements import check_ai_entitlement, quota_usage, raise_if_quota_exhausted
    settings = await check_ai_entitlement(core_pool, branch_code)
    if settings is not None:
        if any(settings.get(key) is not None for key in (
                'daily_token_quota', 'daily_cost_quota_usd', 'monthly_cost_quota_usd')):
            state = await quota_usage(core_pool, dict(settings))
            raise_if_quota_exhausted(state, branch_code)
        return
    if not kuota_harian and not kuota_usd_harian:
        return
    from app.services.ai_usage import daily_usage
    raise_if_quota_exhausted(await daily_usage(core_pool, branch_code), branch_code)



# ===========================================================================
# Pipeline utama
# ===========================================================================
