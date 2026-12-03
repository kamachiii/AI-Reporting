"""Best-effort, privacy-conscious persistence for admin-visible incidents."""
import hashlib
import json
import logging
import re

from app.services.audit_reporting import audit_result_status
from app.services.galat_domain import TidakDitemukan

logger = logging.getLogger(__name__)

_CATEGORY_LABELS = {
    "role_scope_configuration": "Verifikasi izin role gagal.",
    "row_scope_configuration": "Isolasi data cabang belum dapat diverifikasi.",
    "provider_error": "Permintaan ke penyedia AI gagal.",
    "sql_error": "Eksekusi kueri data gagal.",
    "generation_error": "Jawaban tidak berhasil dibuat.",
    "request_timeout": "Permintaan melewati batas waktu.",
    "missing_definition": "Istilah dipakai tanpa definisi resmi.",
}
_VALID_CATEGORIES = frozenset(_CATEGORY_LABELS)
_TOKEN = re.compile(r"^[a-z][a-z0-9_.-]{0,63}$")
_BRANCH = re.compile(r"^[A-Za-z0-9_.-]{1,50}$")


def _metadata(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            return {}
    return value if isinstance(value, dict) else {}


def _token(value, fallback="unknown"):
    if not isinstance(value, str):
        return fallback
    value = value.strip().lower()
    return value if _TOKEN.fullmatch(value) else fallback


def incident_fields(*, status, ai_json_filter, branch_code):
    """Return safe normalized incident fields, or None for non-incidents."""
    metadata = _metadata(ai_json_filter)
    if audit_result_status(status, metadata) != "error":
        return None

    trace = metadata.get("trace")
    trace = trace if isinstance(trace, dict) else {}
    failure = metadata.get("failure")
    failure = failure if isinstance(failure, dict) else {}
    trace_failure = trace.get("failure")
    trace_failure = trace_failure if isinstance(trace_failure, dict) else {}

    raw_category = metadata.get("category") or metadata.get("mode")
    category = _token(raw_category, "system_error")
    if category not in _VALID_CATEGORIES:
        category = "system_error"
    code = _token(failure.get("code") or trace_failure.get("code") or metadata.get("reason_code"))
    reason = _token(metadata.get("reason_code") or failure.get("code") or trace_failure.get("code"))
    cause = _token(metadata.get("exception_type") or failure.get("kind") or trace_failure.get("kind"))
    role = _token(metadata.get("role"))
    branch = branch_code.strip() if isinstance(branch_code, str) and _BRANCH.fullmatch(branch_code.strip()) else ""
    summary = _CATEGORY_LABELS.get(category, "Kegagalan aplikasi perlu ditinjau.")
    fingerprint_parts = [category, code, cause, reason, branch, role]
    fingerprint = hashlib.sha256("\x1f".join(fingerprint_parts).encode("utf-8")).hexdigest()
    return {
        "fingerprint": fingerprint,
        "category": category,
        "code": code,
        "cause_type": cause,
        "reason_code": reason,
        "branch_code": branch or None,
        "role": role if role != "unknown" else None,
        "summary": summary,
    }


async def record_missing_definition(pool, *, istilah, dasar, branch_code,
                                    role=None, dasar_sumber=None):
    """Catat istilah yang dasarnya dipilih sistem karena belum didefinisikan.

    Berbeda dari `record_admin_error_incident`: jawabannya BERHASIL. Yang dicatat
    bukan kegagalan, melainkan celah definisi — supaya admin tahu istilah mana
    yang perlu dituliskan, lengkap dengan dasar yang sedang dipakai otomatis.
    Dedup memakai fingerprint per (istilah, branch) agar satu istilah yang sering
    ditanyakan menjadi satu baris dengan penghitung, bukan ratusan baris.

    Best-effort: kegagalan mencatat tidak boleh mengubah jawaban pengguna.
    """
    try:
        istilah_aman = " ".join(str(istilah or "").split())[:80]
        if not istilah_aman:
            return False
        branch = (branch_code.strip()
                  if isinstance(branch_code, str) and _BRANCH.fullmatch(branch_code.strip())
                  else "")
        dasar_aman = _token(dasar, "default")
        fingerprint = hashlib.sha256(
            "\x1f".join(["missing_definition", istilah_aman.casefold(), branch]).encode("utf-8")
        ).hexdigest()
        summary = f'Belum ada definisi untuk "{istilah_aman}".'
        label = {"quantity": "jumlah terbanyak", "money": "nilai tertinggi"}.get(dasar_aman)
        if label:
            if dasar_sumber == "disebut":
                summary += f" Dasar {label} diambil dari kata di pertanyaan."
            else:
                summary += f" Sistem memakai dasar {label} secara otomatis."
        await pool.execute(
            """INSERT INTO admin_error_incidents (
                   fingerprint, category, code, cause_type, reason_code,
                   branch_code, role, summary, last_audit_id)
               VALUES ($1, 'missing_definition', 'definition_absent', 'configuration',
                       $2, $3, $4, $5, NULL)
               ON CONFLICT (fingerprint) DO UPDATE SET
                   last_seen_at = CURRENT_TIMESTAMP,
                   occurrence_count = admin_error_incidents.occurrence_count + 1,
                   summary = EXCLUDED.summary,
                   status = CASE WHEN admin_error_incidents.status = 'resolved'
                                 THEN 'open' ELSE admin_error_incidents.status END""",
            fingerprint, dasar_aman, branch or None,
            role if isinstance(role, str) and _TOKEN.fullmatch(role) else None,
            summary,
        )
        return True
    except Exception as error:
        logger.warning("Gagal mencatat definisi yang belum ada (%s)", type(error).__name__)
        return False


async def record_admin_error_incident(pool, *, status, ai_json_filter,
                                      branch_code, audit_id):
    """Upsert one deduplicated incident without copying raw error details."""
    fields = incident_fields(
        status=status, ai_json_filter=ai_json_filter, branch_code=branch_code)
    if fields is None:
        return False
    await pool.execute(
        """INSERT INTO admin_error_incidents (
               fingerprint, category, code, cause_type, reason_code,
               branch_code, role, summary, last_audit_id)
           VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
           ON CONFLICT (fingerprint) DO UPDATE SET
               last_seen_at = CURRENT_TIMESTAMP,
               occurrence_count = admin_error_incidents.occurrence_count + 1,
               last_audit_id = COALESCE(EXCLUDED.last_audit_id, admin_error_incidents.last_audit_id),
               summary = EXCLUDED.summary,
               status = CASE WHEN admin_error_incidents.status = 'resolved'
                             THEN 'open' ELSE admin_error_incidents.status END,
               acknowledged_by = CASE WHEN admin_error_incidents.status = 'resolved'
                                      THEN NULL ELSE admin_error_incidents.acknowledged_by END,
               acknowledged_at = CASE WHEN admin_error_incidents.status = 'resolved'
                                      THEN NULL ELSE admin_error_incidents.acknowledged_at END,
               resolved_by = CASE WHEN admin_error_incidents.status = 'resolved'
                                  THEN NULL ELSE admin_error_incidents.resolved_by END,
               resolved_at = CASE WHEN admin_error_incidents.status = 'resolved'
                                  THEN NULL ELSE admin_error_incidents.resolved_at END""",
        fields["fingerprint"], fields["category"], fields["code"],
        fields["cause_type"], fields["reason_code"], fields["branch_code"],
        fields["role"], fields["summary"], audit_id,
    )
    return True


# ---------------------------------------------------------------------------
# Kotak masuk admin (`/admin/errors`), dipindah dari router (review 4.3, TD-17). Pool diterima dari router.
# ---------------------------------------------------------------------------
async def ringkasan_insiden(pool) -> dict:
    row = await pool.fetchrow("""SELECT
        COUNT(*) FILTER (WHERE status = 'open')::int AS open_count,
        (SELECT id FROM admin_error_incidents ORDER BY last_seen_at DESC, id DESC LIMIT 1) AS latest_id,
        (SELECT occurrence_count FROM admin_error_incidents ORDER BY last_seen_at DESC, id DESC LIMIT 1) AS latest_count,
        (SELECT last_seen_at FROM admin_error_incidents ORDER BY last_seen_at DESC, id DESC LIMIT 1) AS latest_seen_at
        FROM admin_error_incidents""")
    latest = None
    if row["latest_id"] is not None:
        latest = {
            "id": row["latest_id"],
            "occurrence_count": row["latest_count"],
            "last_seen_at": row["latest_seen_at"].isoformat(),
        }
    return {"open_count": row["open_count"], "latest_activity": latest}


async def daftar_insiden(pool, status: str, limit: int, offset: int) -> dict:
    where = "" if status == "all" else "WHERE status = $1"
    args = () if status == "all" else (status,)
    count = await pool.fetchval(
        f"SELECT COUNT(*) FROM admin_error_incidents {where}", *args)
    rows = await pool.fetch(
        f"""SELECT id, category, code, cause_type, reason_code, branch_code,
                   role, summary, first_seen_at, last_seen_at,
                   occurrence_count, status, acknowledged_by, acknowledged_at,
                   resolved_by, resolved_at, last_audit_id
            FROM admin_error_incidents {where}
            ORDER BY CASE status WHEN 'open' THEN 0 WHEN 'acknowledged' THEN 1 ELSE 2 END,
                     last_seen_at DESC, id DESC
            LIMIT ${len(args) + 1} OFFSET ${len(args) + 2}""",
        *args, limit, offset,
    )
    return {"data": [dict(row) for row in rows], "total": count,
            "limit": limit, "offset": offset, "status": status}


async def ubah_status_insiden(pool, incident_id: int, status: str, actor_id) -> dict:
    row = await pool.fetchrow("""UPDATE admin_error_incidents SET
        status = $2::varchar,
        acknowledged_by = CASE WHEN $2::varchar = 'acknowledged' THEN COALESCE(acknowledged_by, $3)
                               WHEN $2::varchar = 'open' THEN NULL ELSE acknowledged_by END,
        acknowledged_at = CASE WHEN $2::varchar = 'acknowledged' THEN COALESCE(acknowledged_at, CURRENT_TIMESTAMP)
                               WHEN $2::varchar = 'open' THEN NULL ELSE acknowledged_at END,
        resolved_by = CASE WHEN $2::varchar = 'resolved' THEN $3
                           WHEN $2::varchar = 'open' THEN NULL ELSE resolved_by END,
        resolved_at = CASE WHEN $2::varchar = 'resolved' THEN CURRENT_TIMESTAMP
                           WHEN $2::varchar = 'open' THEN NULL ELSE resolved_at END
        WHERE id = $1
        RETURNING id, status, category, branch_code, role, last_audit_id""",
        incident_id, status, actor_id)
    if row is None:
        raise TidakDitemukan("Insiden tidak ditemukan.")
    return dict(row)
