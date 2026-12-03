"""Penjaga izin role bisnis (Fase C RBAC, Revisi v3).

Modul ini TIDAK mengeksekusi apa pun — hanya memuat izin dari
`role_permissions` (migrasi 017, mode 030) dan mengomposisikannya dengan
allowlist KB menjadi (diizinkan, dikecualikan) untuk `_siapkan_skema_efektif`.

Keputusan terikat:
- 'admin' tidak pernah chat (ditolak require_*_role) -> bukan urusan modul.
- 'user' legacy / role tak dikenal -> None (tanpa restriksi role bisnis,
  paritas perilaku lama; KB tetap berlaku).
- Permission mode: 'unrestricted' (semua tabel), 'allow' (hanya daftar),
  'deny' (semua kecuali daftar). 'unrestricted' hanya bila admin memilihnya.
- Baris izin role hilang, gagal dibaca, atau invalid ->
  RolePermissionUnavailable; pemanggil harus menghentikan permintaan dan
  mencatat masalah untuk admin. Custom role tanpa aturan per sumber default
  tolak (keputusan K4 2026-12-02, menggantikan keputusan 2026-11-05) dengan
  alasan `source_mapping_missing`, kecuali sumber ber-mode kategori.
- Mode allow tanpa tabel, atau scope yang tidak menyisakan tabel ->
  RoleDitolak (fail-closed keras: lebih baik error nyaring daripada akses
  penuh diam-diam).
- denied boleh berpola prefix "tabel_*" (mis. "untt_*") -> diperluas
  terhadap tabel skema aktual saat komposisi (audit tersimpan berpola).
"""

import logging

logger = logging.getLogger(__name__)

BISNIS_ROLES = frozenset({
    "direksi",
    "sales_manager",
    "sales_supervisor",
    "service_manager",
    "finance_manager",
    "accounting_manager",
    "admin_head",
})

# Role yang boleh masuk jalur chat (admin tetap ditolak di require_*).
CHAT_ROLES = ("user",) + tuple(sorted(BISNIS_ROLES))


class RoleDitolak(Exception):
    """Izin role tidak memungkinkan akses data (allowlist kosong/tak cocok)."""


class RolePermissionUnavailable(RuntimeError):
    """Scope role bisnis tidak bisa diverifikasi; pemanggil wajib fail-closed."""

    def __init__(self, role: str, reason_code: str):
        self.role = role
        self.reason_code = reason_code
        super().__init__(f"Scope role '{role}' tidak dapat diverifikasi ({reason_code}).")


def bisnis_role_user(user: dict | None) -> str | None:
    """Return every non-legacy chat role so unknown roles fail closed."""
    role = (user or {}).get("role")
    if not role or role in {"admin", "user"}:
        return None
    return role


async def ambil_izin_role(core_pool, role: str, db_connection_id: int | None = None) -> dict | None:
    """Load role permissions, requiring a source mapping for custom roles."""
    if not role or role in {"admin", "user"}:
        return None
    try:
        row = await core_pool.fetchrow(
            "SELECT p.permission_mode, p.allowed_tables, p.denied_tables, "
                "p.denied_columns, p.allowed_branches_mode, "
            "COALESCE(r.requires_source_mapping, FALSE) AS requires_source_mapping "
            "FROM role_permissions p LEFT JOIN role_registry r ON r.role = p.role "
            "WHERE p.role = $1", role)
        if row and row.get("requires_source_mapping") and db_connection_id is None:
            # Authentication needs only branch mode; read checks scope again
            # with the selected source before the AI receives its schema.
            return {
                "allowed_tables": [], "denied_columns": [],
                "allowed_branches_mode": row["allowed_branches_mode"],
                "mapping_pending": True,
            }
        if row and db_connection_id is not None:
            source_row = await core_pool.fetchrow(
                "SELECT permission_mode, allowed_tables, denied_tables, denied_columns "
                "FROM role_source_permissions WHERE role = $1 AND db_connection_id = $2",
                role, db_connection_id)
            if source_row:
                row = {**row, **source_row}
            elif row.get("requires_source_mapping"):
                # Review 3.19 (keputusan K4): role kustom tanpa aturan untuk
                # sumber ini default tolak. Tanda `mapping_missing` dibiarkan
                # sampai komposisi supaya sumber ber-mode kategori tetap bisa
                # memberi akses lewat pemberian kategori. Bentuk allow-kosong
                # membuat komposisi apa pun gagal tertutup (RoleDitolak).
                return {
                    "permission_mode": "allow", "allowed_tables": [],
                    "denied_tables": [], "denied_columns": [],
                    "allowed_branches_mode": row["allowed_branches_mode"],
                    "mapping_missing": True,
                }
    except RolePermissionUnavailable:
        raise
    except Exception as error:
        logger.error("Tidak dapat membaca scope role %s (%s)",
                     role, type(error).__name__)
        raise RolePermissionUnavailable(role, "permission_read_failed") from error
    if not row:
        raise RolePermissionUnavailable(role, "permission_row_missing")
    try:
        allowed_tables = row["allowed_tables"] or []
        denied_tables = row.get("denied_tables") or []
        denied_columns = row["denied_columns"] or []
        permission_mode = row.get("permission_mode", "allow")
        branch_mode = row["allowed_branches_mode"]
        if not isinstance(allowed_tables, (list, tuple)):
            raise TypeError("allowed_tables must be a list")
        if not isinstance(denied_tables, (list, tuple)):
            raise TypeError("denied_tables must be a list")
        if not isinstance(denied_columns, (list, tuple)):
            raise TypeError("denied_columns must be a list")
        allowed_tables = list(allowed_tables)
        denied_tables = list(denied_tables)
        denied_columns = list(denied_columns)
        if (permission_mode not in {"unrestricted", "allow", "deny"}
                or (permission_mode == "allow" and not allowed_tables)
                or any(not isinstance(name, str) or not name.strip()
                       for name in allowed_tables + denied_tables)
                or any(not isinstance(name, str) or not name.strip()
                       for name in denied_columns)
                or branch_mode not in {"own", "all"}):
            raise ValueError("invalid role permission values")
    except (KeyError, TypeError, ValueError) as error:
        logger.error("Konfigurasi scope role %s tidak valid (%s)",
                     role, type(error).__name__)
        raise RolePermissionUnavailable(role, "permission_config_invalid") from error
    return {
        "permission_mode": permission_mode,
        "allowed_tables": allowed_tables,
        "denied_tables": denied_tables,
        "denied_columns": denied_columns,
        "allowed_branches_mode": branch_mode,
    }


async def catat_gagal_scope_role(core_pool, *, role: str, reason_code: str,
                                 user_id: int | None, branch_code: str,
                                 error_type: str | None = None) -> int | None:
    """Catat kegagalan RBAC untuk admin; log aplikasi menjadi fallback."""
    logger.error("Verifikasi scope role gagal role=%s reason=%s error_type=%s",
                 role, reason_code, error_type or "unknown")
    try:
        from app.services.chat_pipeline import tulis_audit
        return await tulis_audit(
            core_pool, user_id=user_id, branch_code=branch_code or "GLOBAL",
            prompt_text="[verifikasi scope role]", ai_json_filter={
                "category": "role_scope_configuration",
                "mode": "rbac",
                "role": role,
                "reason_code": reason_code,
                "exception_type": error_type,
            }, generated_sql=None, execution_time_ms=None,
            status="error", error_message=reason_code)
    except Exception as error:
        logger.error("Audit admin untuk scope role gagal disimpan (%s)",
                     type(error).__name__)
        return None


def sql_ditolak_hanya_oleh_scope_role(sql: str, schema_role: dict,
                                     schema_penuh: dict,
                                     kb_forbidden=None) -> bool:
    """True hanya bila SQL gagal di skema role tetapi lolos skema tenant penuh.

    Pemeriksaan ini hanya mengklasifikasikan penolakan. SQL skema penuh tidak
    pernah dieksekusi dan tetap harus lolos verifier dengan skema role.
    """
    if (not isinstance(sql, str) or not sql.strip()
            or not isinstance(schema_role, dict)
            or not isinstance(schema_penuh, dict)
            or not schema_role.get("tables")
            or not schema_penuh.get("tables")):
        return False
    from app.services.sql_guard import verify_sql
    scoped = verify_sql(sql, schema_role, kb_forbidden=kb_forbidden)
    if scoped.get("ok") or scoped.get("gate") != "whitelist":
        return False
    full = verify_sql(sql, schema_penuh, kb_forbidden=kb_forbidden)
    return full.get("ok") is True


def perluas_denied(denied_columns: list[str],
                   schema_tables: dict[str, list[str]]) -> list[str]:
    """Perluas pola "prefix_*" menjadi "tabel.kolom" konkret per skema.

    Entri exact "tabel.kolom" diteruskan apa adanya; entri berpola
    "awalan_*" (satu, di ujung) diperluas ke seluruh kolom tabel skema
    yang berawalan cocok. Entri tak cocok diabaikan senyap (paritas
    _siapkan_skema_efektif).
    """
    hasil: list[str] = []
    for entri in denied_columns or []:
        if entri.endswith("_*") and entri.count("*") == 1:
            awalan = entri[:-1]  # "untt_*" -> "untt_"
            for tabel, kolom in (schema_tables or {}).items():
                if tabel.startswith(awalan):
                    hasil.extend(f"{tabel}.{k}" for k in kolom)
        elif entri:
            hasil.append(entri)
    return hasil


def komposisikan_izin(kb_allow: list[str], kb_deny: list[str],
                      role_perms: dict | None,
                      schema_tables: dict[str, list[str]]) -> tuple[list, list, bool]:
    """Gabung allowlist KB + izin role -> (diizinkan, dikecualikan, dibatasi).

    - Tanpa role_perms: (kb_allow, kb_deny, False) — paritas penuh.
    - Dengan role: diizinkan = (KB ∩ role) bila KB terisi, else role ∩ skema
      (unknown-name dibuang + RoleDitolak bila kosong — konfigurasi salah
      harus nyaring, bukan diam). dikecualikan = KB + perluasan pola role.
    """
    kb_allow = list(kb_allow or [])
    kb_deny = list(kb_deny or [])
    if not role_perms:
        return kb_allow, kb_deny, False
    skema = set((schema_tables or {}).keys())
    mode = role_perms.get("permission_mode", "allow")
    role_allow = set(role_perms.get("allowed_tables") or [])
    role_deny = set(role_perms.get("denied_tables") or [])
    if mode == "allow":
        if not role_allow:
            raise RoleDitolak(
                "mode allow membutuhkan minimal satu tabel")
        role_scope = role_allow & skema
    elif mode == "deny":
        role_scope = skema - role_deny
    elif mode == "unrestricted":
        role_scope = skema
    else:
        raise RoleDitolak("mode izin role tidak dikenal")
    if kb_allow:
        # KB allowlist tetap bisa mempersempit akses role, tidak pernah
        # memperluasnya.
        diizinkan = sorted(set(kb_allow) & role_scope)
    else:
        diizinkan = sorted(role_scope)
    if not diizinkan:
        raise RoleDitolak("aturan izin role tidak menyisakan tabel pada sumber")
    dikecualikan = kb_deny + perluas_denied(
        role_perms.get("denied_columns") or [], schema_tables or {})
    return diizinkan, dikecualikan, True


def saring_konteks_untuk_role(teks: str, tabel_boleh: set[str],
                              semua_tabel: set[str]) -> str:
    """Buang paragraf konteks yang menyebut tabel di luar izin role.

    Konteks Vanna disusun per paragraf (DDL "Table x ...", contoh SQL,
    instruksi domain). Paragraf yang menyebut SATU SAJA tabel terlarang
    dibuang utuh — contoh campuran (allowed+forbidden) ikut dibuang
    (strict: kebocoran nama dianggap lebih buruk dari contoh hilang).
    Pencocokan: header "Table <nama>" (panjang apa pun) ATAU sebutan
    bebas untuk nama >= 4 huruf (anti tabrakan kata umum seperti "wo").
    Tanpa pemangkasan (boleh == semua / teks kosong) -> teks apa adanya.
    Hasil kosong -> "" (LLM tetap jalan tanpa konteks, bukan error).
    """
    import re as _re
    if not teks:
        return ""
    boleh = {t.lower() for t in (tabel_boleh or set())}
    semua = {t.lower() for t in (semua_tabel or set())}
    terlarang = semua - boleh
    if not terlarang:
        return teks
    pendek = {t for t in terlarang if len(t) < 4}
    panjang = terlarang - pendek
    kept = []
    for para in teks.split("\n\n"):
        pl = para.lower()
        buang = False
        for t in terlarang:
            if _re.search(r"\btable\s+" + _re.escape(t) + r"\b", pl):
                buang = True
                break
        if not buang:
            for t in panjang:
                if _re.search(r"\b" + _re.escape(t) + r"\b", pl):
                    buang = True
                    break
        if not buang:
            kept.append(para)
    return "\n\n".join(kept)
