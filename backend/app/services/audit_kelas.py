"""Kelas sumber log audit: `pengguna` (trafik nyata), `uji` (eval/probe), `admin` (tindakan admin).

Kelas dihitung dari kategori log. Ekspresi SQL dan `kelas_log` dibangun dari konstanta yang sama agar tidak
bisa berbeda. Isi SQL hanya literal konstanta; input pengguna tidak pernah masuk ke teks SQL.

Kategori dibaca dari kolom turunan `audit_logs.kategori_log` (migrasi 055), bukan dari JSON `ai_json_filter`: membuka
JSON seluruh baris membuat filter Sumber sekitar 1 detik lebih lambat di 20 ribu log. Kode ini butuh migrasi 055.
"""
from __future__ import annotations

KATEGORI_UJI = ("golden_set_eval", "verification_probe", "instrumented_native_agent_diagnostic")
KATEGORI_ADMIN = ("admin", "company_admin_assignment", "platform_admin_registry", "role_scope_configuration",
                  "admin_error_incident")
SUMBER_VALID = ("pengguna", "uji", "semua")
# Pola `Query(pattern=...)` untuk parameter `sumber`; dibangun dari SUMBER_VALID agar router tidak menyalin daftar.
SUMBER_POLA = "^(" + "|".join(SUMBER_VALID) + ")$"
# Batas int4 kolom `audit_logs.id`; nilai di atasnya membuat asyncpg melempar DataError (500), jadi ditolak 422.
ID_LOG_MAKS = 2147483647


def kelas_log(kategori: str | None) -> str:
    if kategori in KATEGORI_ADMIN:
        return "admin"
    if kategori in KATEGORI_UJI:
        return "uji"
    return "pengguna"


def _daftar_literal(kategori: tuple[str, ...]) -> str:
    return ", ".join(f"'{k}'" for k in kategori)


def ekspresi_kategori_sql(alias: str = "al") -> str:
    return f"{alias}.kategori_log"


def ekspresi_kelas_sql(alias: str = "al") -> str:
    kategori = ekspresi_kategori_sql(alias)
    return (f"(CASE WHEN {kategori} IN ({_daftar_literal(KATEGORI_ADMIN)}) THEN 'admin' "
            f"WHEN {kategori} IN ({_daftar_literal(KATEGORI_UJI)}) THEN 'uji' ELSE 'pengguna' END)")


def klausa_sumber(sumber: str, alias: str = "al") -> str | None:
    if sumber not in SUMBER_VALID:
        raise ValueError(f"sumber tidak valid: {sumber}")
    if sumber == "semua":
        return None
    return f"{ekspresi_kelas_sql(alias)} = '{sumber}'"
