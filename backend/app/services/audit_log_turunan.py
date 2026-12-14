"""Daftar log turunan (Panggilan LLM) yang dibaca dari JSONB `audit_logs.ai_json_filter`.

Satu elemen `stage_timing.llm_call_trace[]` = satu baris, lewat `jsonb_array_elements ... WITH ORDINALITY`. Tanpa
migrasi dan tanpa mengubah cara log ditulis. Bentuk JSON log lama berbeda-beda, jadi SQL hanya mengambil teks/JSON
mentah dan tidak pernah melakukan cast yang bisa gagal; angka dikonversi di Python (bukan angka -> `None`).
Input pengguna hanya masuk lewat parameter $n; kolom urut lewat whitelist.
"""
from __future__ import annotations

import json
import math

from app.services.audit_kelas import klausa_sumber
from app.services.audit_log_filter import escape_like, susun_filter_dasar
from app.services.galat_domain import PermintaanDitolak

FASE_VALID = ("initial", "sql_repair", "after_tool")
# Nilai `outcome` yang ditulis pembuat jejak (`services/agen/vanna_agen.py`); satu-satunya daftar nilai sah `hasil`.
HASIL_VALID = ("response", "empty", "error", "usage_recording_failed")

_JALUR_TRACE = "al.ai_json_filter->'stage_timing'->'llm_call_trace'"
_JALUR_USAGE = "al.ai_json_filter->'stage_timing'->'llm_per_call_usage'"
# Token dipasang hanya bila `llm_per_call_usage` selaras dengan `llm_call_trace` (sama-sama array, sama panjang).
# Penulis hanya menambah usage bila tidak nol dan audit membuang item kosong, jadi indeksnya bisa bergeser;
# bila tidak selaras, token dikosongkan (tidak menebak panggilan mana pemilik angkanya).
USAGE_SELARAS_SQL = (f"CASE WHEN jsonb_typeof({_JALUR_USAGE}) = 'array' AND jsonb_typeof({_JALUR_TRACE}) = 'array' "
                     f"AND jsonb_array_length({_JALUR_USAGE}) = jsonb_array_length({_JALUR_TRACE}) "
                     f"THEN {_JALUR_USAGE}->((t.ord - 1)::int) END")
_DURASI_SQL = ("(CASE WHEN jsonb_typeof(t.elem->'duration_ms') = 'number' "
               "THEN (t.elem->>'duration_ms')::numeric END)")
_URUTAN_LLM = {"created_at": "al.created_at", "durasi": _DURASI_SQL}
_KUNCI_TOKEN = {"prompt": "prompt_tokens", "completion": "completion_tokens",
                "cached": "cached_tokens", "total": "total_tokens"}


def larik_aman(jalur: str) -> str:
    """Ekspresi SQL yang selalu berupa array JSONB: nilai NULL, objek, atau skalar menjadi array kosong."""
    return f"(CASE WHEN jsonb_typeof({jalur}) = 'array' THEN {jalur} ELSE '[]'::jsonb END)"


def json_aman(nilai):
    """Nilai kolom/ekspresi JSONB dari asyncpg (teks) menjadi objek Python; tidak sah -> None."""
    if isinstance(nilai, (str, bytes)):
        try:
            return json.loads(nilai)
        except ValueError:
            return None
    return nilai


def angka(nilai):
    """Angka JSON apa adanya; bool, teks, NaN/inf, dan bentuk lain -> None."""
    if isinstance(nilai, bool) or not isinstance(nilai, (int, float)):
        return None
    if isinstance(nilai, float) and not math.isfinite(nilai):
        return None
    return nilai


def teks(nilai):
    return nilai if isinstance(nilai, str) else None


def _token(usage) -> dict:
    usage = usage if isinstance(usage, dict) else {}
    return {nama: angka(usage.get(kunci)) for nama, kunci in _KUNCI_TOKEN.items()}


def _baris_llm(row) -> dict:
    trace = json_aman(row["trace"])
    trace = trace if isinstance(trace, dict) else {}
    return {
        "id": f"{row['log_id']}:{row['indeks']}", "log_id": row["log_id"], "indeks": row["indeks"],
        "created_at": row["created_at"], "branch_code": row["branch_code"], "user_name": row["user_name"],
        "provider_model": teks(trace.get("provider_model")), "fase": teks(trace.get("phase")),
        "hasil": teks(trace.get("outcome")), "durasi_ms": angka(trace.get("duration_ms")),
        "token": _token(json_aman(row["usage"])), "trace": trace,
    }


async def cari_llm(pool, *, page, per_page, q=None, branch_code=None, branch_codes=None, company_code=None,
                   bounds=None, parsed_from=None, parsed_to=None, sumber: str = "pengguna", log=None,
                   fase=(), hasil=(), provider=(), sort_by: str = "created_at", sort_dir: str = "desc") -> dict:
    kolom_urut = _URUTAN_LLM.get(sort_by)
    if not kolom_urut:
        raise PermintaanDitolak(f"sort_by tidak valid: {sort_by}")
    dasar = await susun_filter_dasar(
        pool, alias="al", user_alias="u", company_code=company_code, branch_codes=branch_codes,
        branch_code=branch_code, bounds=bounds, parsed_from=parsed_from, parsed_to=parsed_to, q=q,
        q_ekstra=("COALESCE(t.elem->>'provider_model', '')",))
    where = ["jsonb_typeof(t.elem) = 'object'", *dasar.where]
    params = dasar.params
    idx = dasar.next_idx

    if log is not None:
        # log induk eksplisit mengalahkan sumber, agar tautan ke log uji/admin tidak mendarat di daftar kosong
        where.append(f"al.id = ${idx}")
        params.append(log)
        idx += 1
    else:
        klausa = klausa_sumber(sumber, "al")
        if klausa:
            where.append(klausa)
    if fase:
        where.append(f"t.elem->>'phase' = ANY(${idx}::text[])")
        params.append(list(fase))
        idx += 1
    if hasil:
        where.append(f"t.elem->>'outcome' = ANY(${idx}::text[])")
        params.append(list(hasil))
        idx += 1
    if provider:
        where.append(f"t.elem->>'provider_model' ILIKE ANY(${idx}::text[])")
        params.append([f"%{escape_like(v)}%" for v in provider])
        idx += 1

    dari = (f"FROM audit_logs al LEFT JOIN users u ON u.id = al.user_id "
            f"CROSS JOIN LATERAL jsonb_array_elements({larik_aman(_JALUR_TRACE)}) WITH ORDINALITY AS t(elem, ord) "
            f"WHERE {' AND '.join(where)}")
    total = await pool.fetchval(f"SELECT COUNT(*) {dari}", *params)

    arah = "ASC" if str(sort_dir).lower() == "asc" else "DESC"
    usage_sql = USAGE_SELARAS_SQL
    rows = await pool.fetch(
        f"SELECT al.id AS log_id, (t.ord - 1)::int AS indeks, al.created_at, al.branch_code, "
        f"u.username AS user_name, t.elem AS trace, {usage_sql} AS usage {dari} "
        f"ORDER BY {kolom_urut} {arah} NULLS LAST, al.id DESC, t.ord ASC LIMIT ${idx} OFFSET ${idx + 1}",
        *params, per_page, (page - 1) * per_page)
    return {"data": [_baris_llm(r) for r in rows], "total": total, "page": page, "per_page": per_page}
