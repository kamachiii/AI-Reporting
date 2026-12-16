"""Daftar log turunan (Panggilan LLM, Query SQL) yang dibaca dari tabel anak `audit_llm_panggilan` dan
`audit_sql_percobaan` (migrasi 059).

Satu baris tabel anak = satu baris daftar. Baris anak ditulis `audit_tulis` dan diisi ulang `scripts/isi_audit_log.py`
dari pengurai `audit_struktur`; pembaca ini hanya membaca, sehingga log yang belum terisi anaknya belum tampil.
Filter fase/hasil/gerbang/provider dan pencarian teks adalah kondisi biasa pada kolom anak, total = `COUNT(*)` pada
FROM/WHERE yang sama dengan halaman. Input pengguna hanya masuk lewat parameter $n; kolom urut lewat whitelist.
"""
from __future__ import annotations

import json
from decimal import Decimal
from urllib.parse import quote

from app.services.audit_kelas import klausa_sumber
from app.services.audit_log_filter import IndeksQ, escape_like, susun_filter_dasar
from app.services.audit_nilai import (  # noqa: F401 - aturan nilai dipindah ke audit_nilai (dipakai juga audit_struktur)
    GATE_EKSEKUSI, HASIL_DITOLAK, HASIL_GAGAL, HASIL_LOLOS, angka, hasil_sql, hasil_tunggal, teks)
from app.services.galat_domain import PermintaanDitolak

FASE_VALID = ("initial", "sql_repair", "after_tool")
# Nilai `outcome` yang ditulis pembuat jejak (`services/agen/vanna_agen.py`); satu-satunya daftar nilai sah `hasil`.
HASIL_VALID = ("response", "empty", "error", "usage_recording_failed")
# Hasil percobaan SQL; `hasil_sql` dan `hasil_tunggal` (di `audit_nilai`) memakai konstanta yang sama.
HASIL_SQL_VALID = (HASIL_LOLOS, HASIL_DITOLAK, HASIL_GAGAL)
# Nilai `sql_attempts[].gate` yang ditulis kode: catatan verifier agen (`agen/vanna_agen.py`) dan verdict
# `sql_guard`/`query_verifier`. Dijaga tes lintas-sumber; percobaan yang lolos menulis gate "" (bukan pilihan filter).
GERBANG_VALID = ("arguments", "katalog", "ambiguity", "reference", "intent", "result_completeness", GATE_EKSEKUSI,
                 "infra", "explain", "bentuk", "whitelist", "profil", "budget")

_DARI_LLM = ("FROM audit_llm_panggilan a JOIN audit_logs al ON al.id = a.audit_id "
             "LEFT JOIN users u ON u.id = al.user_id")
_DARI_SQL = ("FROM audit_sql_percobaan a JOIN audit_logs al ON al.id = a.audit_id "
             "LEFT JOIN users u ON u.id = al.user_id")
_URUTAN_LLM = {"created_at": "al.created_at", "durasi": "a.durasi_ms"}
_URUTAN_SQL = {"created_at": "al.created_at"}
_KOLOM_LOG = "al.id AS log_id, a.tab, a.indeks, al.created_at, al.branch_code, u.username AS user_name"
_KOLOM_LLM = (f"{_KOLOM_LOG}, a.fase, a.hasil, a.provider_model, a.durasi_ms, a.token_prompt, a.token_completion, "
              "a.token_cached, a.token_total, a.elemen")
_KOLOM_SQL = (f"{_KOLOM_LOG}, a.sql, a.final_sql, a.gate, a.hasil, a.alasan, a.meta, a.duplikat, a.tunggal, "
              "a.elemen")


def json_aman(nilai):
    """Nilai kolom/ekspresi JSONB dari asyncpg (teks) menjadi objek Python; tidak sah -> None."""
    if isinstance(nilai, (str, bytes)):
        try:
            return json.loads(nilai)
        except ValueError:
            return None
    return nilai


def id_baris(log_id: int, tab: str, indeks: int) -> str:
    """Id baris daftar: `log:indeks` untuk baris tingkat log, `log:tab-tersandi:indeks` untuk baris fan-out.

    Tab disandi persen penuh (`safe=''`), sehingga `:` dan `/` di nama tab tidak pernah menjadi pemisah."""
    return f"{log_id}:{indeks}" if not tab else f"{log_id}:{quote(tab, safe='')}:{indeks}"


def _durasi(nilai):
    """Kolom NUMERIC (Decimal) tampil sebagai angka JSON: bulat -> int, selain itu float (seperti JSON aslinya)."""
    if isinstance(nilai, Decimal):
        return int(nilai) if nilai == nilai.to_integral_value() else float(nilai)
    return angka(nilai)


def _elemen(nilai) -> dict:
    nilai = json_aman(nilai)
    return nilai if isinstance(nilai, dict) else {}


def _baris_llm(row) -> dict:
    return {
        "id": id_baris(row["log_id"], row["tab"], row["indeks"]), "log_id": row["log_id"], "tab": row["tab"],
        "indeks": row["indeks"], "created_at": row["created_at"], "branch_code": row["branch_code"],
        "user_name": row["user_name"], "provider_model": row["provider_model"], "fase": row["fase"],
        "hasil": row["hasil"], "durasi_ms": _durasi(row["durasi_ms"]),
        "token": {"prompt": row["token_prompt"], "completion": row["token_completion"],
                  "cached": row["token_cached"], "total": row["token_total"]},
        "trace": _elemen(row["elemen"]),
    }


def _baris_sql(row) -> dict:
    return {
        "id": id_baris(row["log_id"], row["tab"], row["indeks"]), "log_id": row["log_id"], "tab": row["tab"],
        "indeks": row["indeks"], "created_at": row["created_at"], "branch_code": row["branch_code"],
        "user_name": row["user_name"], "sql": row["sql"], "final_sql": row["final_sql"], "gate": row["gate"],
        "hasil": row["hasil"], "alasan": row["alasan"], "meta": row["meta"], "duplikat": row["duplikat"],
        "tunggal": row["tunggal"], "attempt": _elemen(row["elemen"]),
    }


def _syarat_log(dasar, sumber: str, log):
    """(kondisi, params, indeks berikut): filter dasar + log induk eksplisit, atau klausa sumber bila tanpa log.

    Log induk eksplisit mengalahkan sumber, agar tautan ke log uji/admin tidak mendarat di daftar kosong."""
    kondisi, params, idx = list(dasar.where), dasar.params, dasar.next_idx
    if log is not None:
        kondisi.append(f"al.id = ${idx}")
        params.append(log)
        idx += 1
    else:
        klausa = klausa_sumber(sumber, "al")
        if klausa:
            kondisi.append(klausa)
    return kondisi, params, idx


def _arah(sort_dir) -> str:
    return "ASC" if str(sort_dir).lower() == "asc" else "DESC"


async def cari_llm(pool, *, page, per_page, q=None, branch_code=None, branch_codes=None, company_code=None,
                   bounds=None, parsed_from=None, parsed_to=None, sumber: str = "pengguna", log=None,
                   fase=(), hasil=(), provider=(), sort_by: str = "created_at", sort_dir: str = "desc") -> dict:
    kolom_urut = _URUTAN_LLM.get(sort_by)
    if not kolom_urut:
        raise PermintaanDitolak(f"sort_by tidak valid: {sort_by}")
    dasar = await susun_filter_dasar(
        pool, alias="al", user_alias="u", company_code=company_code, branch_codes=branch_codes,
        branch_code=branch_code, bounds=bounds, parsed_from=parsed_from, parsed_to=parsed_to, q=q,
        indeks_q=IndeksQ(kunci="a.audit_id", ekstra_anak=("a.provider_model",)))
    kondisi, params, idx = _syarat_log(dasar, sumber, log)
    if fase:
        kondisi.append(f"a.fase = ANY(${idx}::text[])")
        params.append(list(fase))
        idx += 1
    if hasil:
        kondisi.append(f"a.hasil = ANY(${idx}::text[])")
        params.append(list(hasil))
        idx += 1
    if provider:
        kondisi.append(f"a.provider_model ILIKE ANY(${idx}::text[])")
        params.append([f"%{escape_like(v)}%" for v in provider])
        idx += 1

    dari = f"{_DARI_LLM}{' WHERE ' + ' AND '.join(kondisi) if kondisi else ''}"
    total = await pool.fetchval(f"SELECT COUNT(*) {dari}", *params)
    rows = await pool.fetch(
        f"SELECT {_KOLOM_LLM} {dari} ORDER BY {kolom_urut} {_arah(sort_dir)} NULLS LAST, al.id DESC, a.tab ASC, "
        f"a.indeks ASC LIMIT ${idx} OFFSET ${idx + 1}", *params, per_page, (page - 1) * per_page)
    return {"data": [_baris_llm(r) for r in rows], "total": total, "page": page, "per_page": per_page}


async def cari_sql(pool, *, page, per_page, q=None, branch_code=None, branch_codes=None, company_code=None,
                   bounds=None, parsed_from=None, parsed_to=None, sumber: str = "pengguna", log=None,
                   hasil=(), gerbang=(), sort_by: str = "created_at", sort_dir: str = "desc") -> dict:
    kolom_urut = _URUTAN_SQL.get(sort_by)
    if not kolom_urut:
        raise PermintaanDitolak(f"sort_by tidak valid: {sort_by}")
    dasar = await susun_filter_dasar(
        pool, alias="al", user_alias="u", company_code=company_code, branch_codes=branch_codes,
        branch_code=branch_code, bounds=bounds, parsed_from=parsed_from, parsed_to=parsed_to, q=q,
        indeks_q=IndeksQ(kunci="a.audit_id", ekstra_anak=("a.sql",)))
    kondisi, params, idx = _syarat_log(dasar, sumber, log)
    if hasil:
        kondisi.append(f"a.hasil = ANY(${idx}::text[])")
        params.append(list(hasil))
        idx += 1
    if gerbang:
        kondisi.append(f"a.gate = ANY(${idx}::text[])")
        params.append(list(gerbang))
        idx += 1

    dari = f"{_DARI_SQL}{' WHERE ' + ' AND '.join(kondisi) if kondisi else ''}"
    total = await pool.fetchval(f"SELECT COUNT(*) {dari}", *params)
    rows = await pool.fetch(
        f"SELECT {_KOLOM_SQL} {dari} ORDER BY {kolom_urut} {_arah(sort_dir)} NULLS LAST, al.id DESC, a.tab ASC, "
        f"a.indeks ASC LIMIT ${idx} OFFSET ${idx + 1}", *params, per_page, (page - 1) * per_page)
    return {"data": [_baris_sql(r) for r in rows], "total": total, "page": page, "per_page": per_page}
