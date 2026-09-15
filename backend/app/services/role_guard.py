"""Penjaga izin role bisnis (Fase C RBAC, Revisi v3).

Modul ini TIDAK mengeksekusi apa pun — hanya memuat izin dari
`role_permissions` (migrasi 017) dan mengomposisikannya dengan allowlist
KB menjadi (diizinkan, dikecualikan) untuk `_siapkan_skema_efektif`.

Keputusan terikat:
- 'admin' tidak pernah chat (ditolak require_*_role) -> bukan urusan modul.
- 'user' legacy / role tak dikenal / baris izin hilang -> None
  (TANPA restriksi role; paritas perilaku lama, KB tetap berlaku).
- Baris izin ADA tapi allowed_tables kosong -> RoleDitolak (fail-closed
  keras: lebih baik error nyaring daripada akses penuh diam-diam).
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
    """Izin role tidak memungkinkan akses data (allowlist kosong/tak cocok).

    Pemanggil memetakan ke error jalurnya: Tier1 -> VerifierDitolak
    (verdict sintetis gate "skema"), vanna -> SqlGuardError.
    """


def bisnis_role_user(user: dict | None) -> str | None:
    """Role bisnis dari payload user, atau None bila tak dibatasi role.

    'admin'/'user'/kosong/tak dikenal -> None (paritas: tanpa restriksi).
    """
    role = (user or {}).get("role")
    if not role or role not in BISNIS_ROLES:
        return None
    return role


async def ambil_izin_role(core_pool, role: str) -> dict | None:
    """Muat satu baris role_permissions; None bila tak ada restriksi.

    Returns {"allowed_tables", "denied_columns", "allowed_branches_mode"}
    atau None untuk role non-bisnis / baris belum ada (paritas lama).
    """
    if not role or role not in BISNIS_ROLES:
        return None
    try:
        row = await core_pool.fetchrow(
            "SELECT allowed_tables, denied_columns, allowed_branches_mode "
            "FROM role_permissions WHERE role = $1", role)
    except Exception as e:
        logger.warning("Gagal memuat izin role %s: %s", role, e)
        return None
    if not row:
        return None
    return {
        "allowed_tables": list(row["allowed_tables"] or []),
        "denied_columns": list(row["denied_columns"] or []),
        "allowed_branches_mode": row["allowed_branches_mode"] or "own",
    }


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
    role_allow = set(role_perms.get("allowed_tables") or [])
    if not role_allow:
        raise RoleDitolak(
            "role tidak memiliki allowed_tables (konfigurasi belum lengkap)")
    skema = set((schema_tables or {}).keys())
    if kb_allow:
        # serahkan unknown-name ke _siapkan_skema_efektif (tabel_diabaikan /
        # VerifierDitolak), bukan ditolak di sini.
        diizinkan = sorted(set(kb_allow) & role_allow)
    else:
        diizinkan = sorted(role_allow & skema)
        if not diizinkan:
            raise RoleDitolak(
                "allowed_tables role tidak cocok dengan skema tenant")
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
