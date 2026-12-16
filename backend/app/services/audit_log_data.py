"""Pencarian dan detail audit log untuk router `admin/audit_logs` (review 4.3, TD-17).

Pool diterima dari router (tes mengganti `get_core_pool` milik router). Klausa WHERE/ORDER disusun dari daftar
kolom tetap dan parameter $n; input pengguna tidak pernah disisipkan ke teks SQL.
"""
from __future__ import annotations

import time

from app.services.audit_kelas import ekspresi_kategori_sql, klausa_sumber
from app.services.audit_log_filter import IndeksQ, susun_filter_dasar
from app.services.audit_reporting import public_audit, result_state_sql
from app.services.galat_domain import PermintaanDitolak, TidakDitemukan


async def cari_log(pool, *, page, per_page, status, result_status, category, provider, q, branch_code,
                   branch_codes, company_code, bounds, parsed_from, parsed_to, sort_by, sort_dir,
                   sumber: str = "pengguna") -> dict:
    # provider/model ikut dicari oleh q, jadi dikirim sebagai ekspresi tambahan
    dasar = await susun_filter_dasar(
        pool, alias="al", user_alias="u", company_code=company_code, branch_codes=branch_codes,
        branch_code=branch_code, bounds=bounds, parsed_from=parsed_from, parsed_to=parsed_to, q=q,
        indeks_q=IndeksQ(kunci="al.id", ekstra_log=("COALESCE(al.provider, '')", "COALESCE(al.model, '')")))
    where = dasar.where
    params = dasar.params
    idx = dasar.next_idx

    if status:
        where.append(f"al.status = ANY(${idx}::text[])")
        params.append(status)
        idx += 1
    if result_status:
        where.append(f"({result_state_sql('al')}) = ANY(${idx}::text[])")
        params.append(result_status)
        idx += 1
    if category:
        where.append(f"{ekspresi_kategori_sql('al')} = ANY(${idx}::text[])")
        params.append(category)
        idx += 1
    else:
        # kategori eksplisit mengalahkan sumber; klausa kelas hanya literal konstanta, tanpa parameter
        klausa = klausa_sumber(sumber, "al")
        if klausa:
            where.append(klausa)
    if provider:
        where.append(f"al.provider ILIKE ANY(${idx}::text[])")
        params.append([f"%{value}%" for value in provider])
        idx += 1

    where_clause = "WHERE " + " AND ".join(where) if where else ""

    # JOIN users ikut dihitung agar filter q (username) konsisten dengan data query
    count_sql = (
        f"SELECT COUNT(*) FROM audit_logs al "
        f"LEFT JOIN users u ON u.id = al.user_id {where_clause}"
    )
    total = await pool.fetchval(count_sql, *params)

    allowed_sorts = {
        "created_at": "al.created_at",
        "user_name": "u.username",
        "branch_code": "al.branch_code",
        "execution_time_ms": "al.execution_time_ms",
        "status": "al.status",
        "ai_provider": "al.provider",
        "log_category": ekspresi_kategori_sql("al"),
    }
    col_sql = allowed_sorts.get(sort_by)
    if not col_sql:
        raise PermintaanDitolak(f"sort_by tidak valid: {sort_by}")

    dir_sql = "ASC" if str(sort_dir).lower() == "asc" else "DESC"
    # Unknown admin-operation durations are not the longest measured queries.
    null_order = ' NULLS LAST' if sort_by=='execution_time_ms' and dir_sql=='DESC' else ''

    offset = (page - 1) * per_page
    data_sql = f"""
        SELECT al.id, al.user_id, al.branch_code, al.prompt_text,
               al.ai_json_filter, al.generated_sql, al.execution_time_ms,
               al.status, al.error_message, al.created_at,
               u.username AS user_name,
               COALESCE(al.provider, '') AS ai_provider,
               COALESCE(al.model, '') AS ai_model,
               {ekspresi_kategori_sql('al')} AS log_category
        FROM audit_logs al
        LEFT JOIN users u ON u.id = al.user_id
        {where_clause}
        ORDER BY {col_sql} {dir_sql}{null_order}, al.id DESC
        LIMIT ${idx} OFFSET ${idx + 1}
    """
    rows = await pool.fetch(data_sql, *params, per_page, offset)

    return {
        "data": [public_audit(r) for r in rows],
        "total": total,
        "page": page,
        "per_page": per_page,
    }


# Provider dan kategori hanya berubah saat ada provider/kategori baru pertama kali muncul di log, tetapi mencarinya
# memindai seluruh audit_logs (DISTINCT atas kolom `provider`/`kategori`, tanpa membuka JSON). Disimpan sebentar per
# pool (proses); perusahaan dan cabang selalu dibaca langsung.
OPSI_CACHE_DETIK = 300
_cache_opsi: dict = {}
_sekarang = time.monotonic


async def _provider_dan_kategori(pool) -> tuple[list, list]:
    isi = _cache_opsi.get('isi')
    if isi and isi['pool'] is pool and _sekarang() < isi['berlaku_sampai']:
        return isi['providers'], isi['categories']
    providers = await pool.fetch("""SELECT DISTINCT provider AS value FROM audit_logs
        WHERE COALESCE(provider,'') <> '' ORDER BY value""")
    categories = await pool.fetch("""SELECT DISTINCT kategori AS value FROM audit_logs
        WHERE kategori IS NOT NULL ORDER BY value""")
    hasil = ([row['value'] for row in providers], [row['value'] for row in categories])
    _cache_opsi['isi'] = {'pool': pool, 'berlaku_sampai': _sekarang() + OPSI_CACHE_DETIK,
                          'providers': hasil[0], 'categories': hasil[1]}
    return hasil


async def opsi_log(pool, bagian: str = 'semua') -> dict:
    # Metadata from the local core only, never test/open a tenant connection.
    # bagian='cabang': hanya perusahaan dan cabang. Provider dan kategori butuh DISTINCT atas seluruh audit_logs,
    # sedangkan tab LLM/SQL/Tindakan Admin tidak memakainya.
    branches=await pool.fetch('''SELECT COALESCE(b.code,t.branch_code) AS branch_code,
        COALESCE(b.name,t.branch_code) AS branch_name,COALESCE(t.is_active,b.is_active) AS is_active,
        b.company_code,c.name AS company_name FROM branches b FULL JOIN tenants t ON t.branch_code=b.code
        LEFT JOIN companies c ON c.code=b.company_code ORDER BY 1''')
    companies=await pool.fetch('SELECT code,name,is_active FROM companies ORDER BY name,code')
    providers, categories = await _provider_dan_kategori(pool) if bagian=='semua' else ([], [])
    return {'branch_options':[dict(row) for row in branches],'company_options':[dict(row) for row in companies],
            'providers':list(providers),'categories':list(categories)}


# Kolom `al.*` yang tidak boleh bocor ke respons detail: kolom kepala 057 yang sudah punya padanan di respons
# (`log_category`, `ai_provider`, `ai_model`, `result_status`; `jalur_jawaban` ditangani `public_audit`) dan
# `kategori_log`. Kolom terakhir dibuang migrasi 061, tetapi sengaja tetap ada di daftar: bila 061 di-rollback
# (kolomnya kembali) atau tes memasangnya ulang, responsnya tetap tidak berubah. Kuncinya dibuang dengan
# `pop(..., None)`, jadi kolom yang tidak ada tidak masalah.
_KOLOM_TURUNAN = ('kategori_log','kategori','kelas','provider','model','hasil')


async def detail_log(pool, audit_id: int) -> dict:
    row=await pool.fetchrow("""SELECT al.*,u.username AS user_name,
        COALESCE(al.provider,'') AS ai_provider,
        COALESCE(al.model,'') AS ai_model,
        al.kategori AS log_category
        FROM audit_logs al LEFT JOIN users u ON u.id=al.user_id WHERE al.id = $1""",audit_id)
    if row is None: raise TidakDitemukan('Log tidak ditemukan.')
    detail=public_audit(row)
    # `al.*` ikut membawa kolom turunan migrasi 055 dan kolom kepala 057; bentuk respons tidak boleh berubah.
    # `jalur_jawaban` sengaja tidak dibuang: `public_audit` selalu mengisinya (dari JSON, nilai sama dengan kolom).
    for kolom in _KOLOM_TURUNAN: detail.pop(kolom,None)
    # satu pencarian lewat indeks idx_admin_error_incidents_last_audit; tanpa insiden -> None
    insiden=await pool.fetchrow("""SELECT id, status FROM admin_error_incidents WHERE last_audit_id = $1
        ORDER BY last_seen_at DESC LIMIT 1""",audit_id)
    detail['insiden']={'id':insiden['id'],'status':insiden['status']} if insiden else None
    return detail
