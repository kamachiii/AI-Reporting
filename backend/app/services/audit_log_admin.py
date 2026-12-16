"""Daftar Tindakan Admin: entri `audit_logs` berkelas `admin` (ditulis `services/admin_audit.py`).

Berbeda dari log turunan: satu baris = satu entri audit, bukan elemen JSONB. Kelas dibaca dari kolom `al.kelas`;
`aksi` dan `objek` dari tabel anak `audit_tindakan_admin` (migrasi 057, ditulis bersama log). Entri tanpa aksi
(penugasan admin, registri, konfigurasi cakupan role, insiden galat admin) memakai kategorinya, dan `objek` tanpa
baris anak diturunkan dari `prompt_text` (tanpa awalan `[aksi] `). Tabel anak digabung dengan LEFT JOIN: log admin
yang baris anaknya gagal tertulis tetap tampil. Input pengguna hanya masuk lewat parameter $n; kolom urut lewat
whitelist.
"""
from __future__ import annotations

from app.services.audit_kelas import ekspresi_kategori_sql, ekspresi_kelas_sql
from app.services.audit_log_filter import IndeksQ, susun_filter_dasar
from app.services.audit_reporting import result_state_sql
from app.services.audit_struktur import objek_dari  # noqa: F401 - dipindah ke audit_struktur (memutus siklus impor)
from app.services.galat_domain import PermintaanDitolak

# Nilai `result_state_sql` (`audit_reporting.RESULT_STATE_SQL`); satu-satunya daftar nilai sah `result_status`.
RESULT_STATUS_VALID = ("success", "partial", "error", "rejected", "other")
_URUTAN_ADMIN = {"created_at": "al.created_at"}


def _baris_admin(row) -> dict:
    aksi = row["aksi"] if isinstance(row["aksi"], str) and row["aksi"] else None
    kategori = row["kategori"] if isinstance(row["kategori"], str) else None
    # `ta.objek` NULL = tanpa baris anak: turunkan dari prompt_text. Objek kosong ('') yang sah tidak diganti.
    objek = row["objek"] if row["objek"] is not None else objek_dari(row["prompt_text"])
    return {
        "id": row["id"], "created_at": row["created_at"], "user_id": row["user_id"], "user_name": row["user_name"],
        "branch_code": row["branch_code"], "aksi": aksi or kategori, "objek": objek,
        "status": row["status"], "result_status": row["result_status"], "error_message": row["error_message"],
    }


async def cari_admin(pool, *, page, per_page, q=None, branch_code=None, branch_codes=None, company_code=None,
                     bounds=None, parsed_from=None, parsed_to=None, aksi=(), result_status=(),
                     sort_by: str = "created_at", sort_dir: str = "desc") -> dict:
    kolom_urut = _URUTAN_ADMIN.get(sort_by)
    if not kolom_urut:
        raise PermintaanDitolak(f"sort_by tidak valid: {sort_by}")
    kategori = ekspresi_kategori_sql("al")
    aksi_sql = f"COALESCE(ta.aksi, {kategori})"
    dasar = await susun_filter_dasar(
        pool, alias="al", user_alias="u", company_code=company_code, branch_codes=branch_codes,
        branch_code=branch_code, bounds=bounds, parsed_from=parsed_from, parsed_to=parsed_to, q=q,
        indeks_q=IndeksQ(kunci="al.id", ekstra_log=(aksi_sql,),
                         gabung_log="LEFT JOIN audit_tindakan_admin ta ON ta.audit_id = al.id"))
    where = [f"{ekspresi_kelas_sql('al')} = 'admin'", *dasar.where]
    params = dasar.params
    idx = dasar.next_idx
    if aksi:
        where.append(f"{aksi_sql} = ANY(${idx}::text[])")
        params.append(list(aksi))
        idx += 1
    if result_status:
        where.append(f"({result_state_sql('al')}) = ANY(${idx}::text[])")
        params.append(list(result_status))
        idx += 1

    dari = (f"FROM audit_logs al LEFT JOIN audit_tindakan_admin ta ON ta.audit_id = al.id "
            f"LEFT JOIN users u ON u.id = al.user_id WHERE {' AND '.join(where)}")
    total = await pool.fetchval(f"SELECT COUNT(*) {dari}", *params)

    arah = "ASC" if str(sort_dir).lower() == "asc" else "DESC"
    rows = await pool.fetch(
        f"SELECT al.id, al.created_at, al.user_id, u.username AS user_name, al.branch_code, "
        f"{aksi_sql} AS aksi, ta.objek AS objek, {kategori} AS kategori, al.prompt_text, al.status, "
        f"({result_state_sql('al')}) AS result_status, al.error_message {dari} "
        f"ORDER BY {kolom_urut} {arah}, al.id DESC LIMIT ${idx} OFFSET ${idx + 1}",
        *params, per_page, (page - 1) * per_page)
    return {"data": [_baris_admin(r) for r in rows], "total": total, "page": page, "per_page": per_page}
