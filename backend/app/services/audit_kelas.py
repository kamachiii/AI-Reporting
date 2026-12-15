"""Kelas sumber log audit: `pengguna` (trafik nyata), `uji` (eval/probe), `admin` (tindakan admin).

Kelas dihitung dari kategori log oleh `kelas_log` saat log ditulis (`audit_struktur.kepala_dari_log`) dan saat log
lama diisi ulang (`scripts/isi_audit_log.py`); keduanya menyimpannya di kolom `audit_logs.kategori` dan
`audit_logs.kelas` (migrasi 057). Pembaca SQL hanya membaca kolom itu, tanpa membuka JSON `ai_json_filter` dan
tanpa CASE per baris. Isi SQL hanya nama kolom dan literal konstanta; input pengguna tidak pernah masuk ke teks SQL.
Kode ini butuh migrasi 057 dan backfill-nya.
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


def ekspresi_kategori_sql(alias: str = "al") -> str:
    return f"{alias}.kategori"


def ekspresi_kelas_sql(alias: str = "al") -> str:
    return f"{alias}.kelas"


def klausa_sumber(sumber: str, alias: str = "al") -> str | None:
    if sumber not in SUMBER_VALID:
        raise ValueError(f"sumber tidak valid: {sumber}")
    if sumber == "semua":
        return None
    return f"{ekspresi_kelas_sql(alias)} = '{sumber}'"
