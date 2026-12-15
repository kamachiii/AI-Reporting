"""Daftar log turunan (Panggilan LLM, Query SQL) yang dibaca dari JSONB `audit_logs.ai_json_filter`.

Satu elemen `stage_timing.llm_call_trace[]` atau `sql_attempts[]` = satu baris, lewat
`jsonb_array_elements ... WITH ORDINALITY`. Tanpa migrasi dan tanpa mengubah cara log ditulis. Bentuk JSON log lama
berbeda-beda, jadi SQL hanya mengambil teks/JSON mentah dan tidak pernah melakukan cast yang bisa gagal; angka
dikonversi di Python (bukan angka -> `None`).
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

# Hasil percobaan SQL. `HASIL_SQL_VALID`, `hasil_sql`, dan CASE SQL pasangannya (`HASIL_ATTEMPT_SQL`,
# `HASIL_TUNGGAL_SQL`) dibangun dari konstanta yang sama agar filter dan tampilan tidak bisa berbeda.
HASIL_LOLOS, HASIL_DITOLAK, HASIL_GAGAL = "lolos", "ditolak_gerbang", "gagal_eksekusi"
HASIL_SQL_VALID = (HASIL_LOLOS, HASIL_DITOLAK, HASIL_GAGAL)
GATE_EKSEKUSI = "eksekusi"
STATUS_SUKSES = "success"
# Nilai `sql_attempts[].gate` yang ditulis kode: catatan verifier agen (`agen/vanna_agen.py`) dan verdict
# `sql_guard`/`query_verifier`. Dijaga tes lintas-sumber; percobaan yang lolos menulis gate "" (bukan pilihan filter).
GERBANG_VALID = ("arguments", "katalog", "ambiguity", "reference", "intent", "result_completeness", GATE_EKSEKUSI,
                 "infra", "explain", "bentuk", "whitelist", "profil", "budget")
JALUR_ATTEMPTS = "al.ai_json_filter->'sql_attempts'"
# `vanna_engine` menulis generated_sql = '' untuk jawaban tanpa SQL; hanya teks tak kosong yang menjadi baris tunggal.
SQL_TUNGGAL_ADA = "NULLIF(btrim(al.generated_sql), '') IS NOT NULL"
HASIL_ATTEMPT_SQL = (f"(CASE WHEN t.elem->'ok' = 'true'::jsonb THEN '{HASIL_LOLOS}' "
                     f"WHEN t.elem->>'gate' = '{GATE_EKSEKUSI}' THEN '{HASIL_GAGAL}' ELSE '{HASIL_DITOLAK}' END)")
HASIL_TUNGGAL_SQL = f"(CASE WHEN al.status = '{STATUS_SUKSES}' THEN '{HASIL_LOLOS}' ELSE '{HASIL_GAGAL}' END)"
_GATE_ATTEMPT_SQL = "t.elem->>'gate'"
_URUTAN_SQL = {"created_at": "b.created_at"}

_JALUR_TRACE = "al.ai_json_filter->'stage_timing'->'llm_call_trace'"
_JALUR_USAGE = "al.ai_json_filter->'stage_timing'->'llm_per_call_usage'"
# Token dipasang hanya bila `llm_per_call_usage` selaras dengan `llm_call_trace` (sama-sama array, sama panjang).
# Penulis hanya menambah usage bila tidak nol dan audit membuang item kosong, jadi indeksnya bisa bergeser;
# bila tidak selaras, token dikosongkan (tidak menebak panggilan mana pemilik angkanya).
# CASE bertingkat: `jsonb_array_length` baru dievaluasi setelah keduanya terbukti array (urutan evaluasi dijamin).
USAGE_SELARAS_SQL = (f"CASE WHEN jsonb_typeof({_JALUR_USAGE}) = 'array' AND jsonb_typeof({_JALUR_TRACE}) = 'array' "
                     f"THEN CASE WHEN jsonb_array_length({_JALUR_USAGE}) = jsonb_array_length({_JALUR_TRACE}) "
                     f"THEN {_JALUR_USAGE}->((t.ord - 1)::int) END END")
_DURASI_SQL = ("(CASE WHEN jsonb_typeof(t.elem->'duration_ms') = 'number' "
               "THEN (t.elem->>'duration_ms')::numeric END)")
_URUTAN_LLM = {"created_at": "al.created_at", "durasi": _DURASI_SQL}
_KUNCI_TOKEN = {"prompt": "prompt_tokens", "completion": "completion_tokens",
                "cached": "cached_tokens", "total": "total_tokens"}


def larik_aman(jalur: str) -> str:
    """Ekspresi SQL yang selalu berupa array JSONB: nilai NULL, objek, atau skalar menjadi array kosong."""
    return f"(CASE WHEN jsonb_typeof({jalur}) = 'array' THEN {jalur} ELSE '[]'::jsonb END)"


def larik_sekali(jalur: str) -> tuple[str, str]:
    """(gabungan FROM, ekspresi larik) yang membaca `jalur` dari JSONB tepat sekali per baris log.

    `larik_aman` menulis jalur tiga kali; tiap penulisan membuka (dekompresi) seluruh JSONB baris itu dari TOAST,
    dan log uji bisa belasan KB. `OFFSET 0` mencegah planner memasukkan ulang ekspresi ke setiap pemakai."""
    return f"CROSS JOIN LATERAL (SELECT {jalur} AS j OFFSET 0) a ", larik_aman("a.j")


KOLOM_BARIS_LLM, KOLOM_BARIS_SQL = "jumlah_baris_llm", "jumlah_baris_sql"  # kolom turunan migrasi 056


def jalur_cepat(*, q, sort_by: str, filter_elemen: bool) -> bool:
    """Jalur cepat memakai kolom jumlah baris (migrasi 056) dan membuka JSON hanya untuk log yang tampil.

    Hanya berlaku bila tidak ada kondisi yang bergantung isi satu elemen: pencarian teks `q` ikut mencari di dalam
    elemen, urutan selain waktu dan filter fase/hasil/gerbang/provider juga menilai elemen. Selain itu total dan
    halaman tidak bisa ditentukan tanpa membuka elemen, sehingga memakai jalur penuh."""
    return not q and not filter_elemen and sort_by == "created_at"


def _kandidat(kolom: str, umum: list[str], arah: str, idx_batas: int) -> str:
    """CTE `kandidat`: log terbaru (urutan daftar) yang menghasilkan minimal satu baris. Satu halaman cukup dengan
    `offset + per_page` log karena tiap log menghasilkan minimal satu baris; JSON dibuka dari log ini saja.
    Dimaterialisasi agar kedua cabang UNION di tab SQL memakai satu hasil pemilihan."""
    where = " AND ".join([f"al.{kolom} > 0", *umum])
    return (f"WITH kandidat AS MATERIALIZED (SELECT al.* FROM audit_logs al "
            f"LEFT JOIN users u ON u.id = al.user_id WHERE {where} "
            f"ORDER BY al.created_at {arah} NULLS LAST, al.id DESC LIMIT ${idx_batas}) ")


async def _total_cepat(pool, kolom: str, umum: list[str], params) -> int:
    where = f" WHERE {' AND '.join(umum)}" if umum else ""
    return await pool.fetchval(
        f"SELECT COALESCE(SUM(al.{kolom}), 0) FROM audit_logs al LEFT JOIN users u ON u.id = al.user_id{where}",
        *params)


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
    umum = list(dasar.where)  # kondisi tingkat log; `elemen` di bawahnya menilai isi satu elemen
    params = dasar.params
    idx = dasar.next_idx

    if log is not None:
        # log induk eksplisit mengalahkan sumber, agar tautan ke log uji/admin tidak mendarat di daftar kosong
        umum.append(f"al.id = ${idx}")
        params.append(log)
        idx += 1
    else:
        klausa = klausa_sumber(sumber, "al")
        if klausa:
            umum.append(klausa)
    elemen = ["jsonb_typeof(t.elem) = 'object'"]
    if fase:
        elemen.append(f"t.elem->>'phase' = ANY(${idx}::text[])")
        params.append(list(fase))
        idx += 1
    if hasil:
        elemen.append(f"t.elem->>'outcome' = ANY(${idx}::text[])")
        params.append(list(hasil))
        idx += 1
    if provider:
        elemen.append(f"t.elem->>'provider_model' ILIKE ANY(${idx}::text[])")
        params.append([f"%{escape_like(v)}%" for v in provider])
        idx += 1

    cepat = jalur_cepat(q=q, sort_by=sort_by, filter_elemen=bool(fase or hasil or provider))
    arah = "ASC" if str(sort_dir).lower() == "asc" else "DESC"
    offset = (page - 1) * per_page
    gabung, larik = larik_sekali(_JALUR_TRACE)
    perluasan = f"{gabung}CROSS JOIN LATERAL jsonb_array_elements({larik}) WITH ORDINALITY AS t(elem, ord) "
    if cepat:
        total = await _total_cepat(pool, KOLOM_BARIS_LLM, umum, params)
        awalan = _kandidat(KOLOM_BARIS_LLM, umum, arah, idx + 2)
        dari = f"FROM kandidat al LEFT JOIN users u ON u.id = al.user_id {perluasan}WHERE {' AND '.join(elemen)}"
        params_halaman = [*params, per_page, offset, offset + per_page]
    else:
        awalan = ""
        dari = (f"FROM audit_logs al LEFT JOIN users u ON u.id = al.user_id {perluasan}"
                f"WHERE {' AND '.join([*elemen, *umum])}")
        total = await pool.fetchval(f"SELECT COUNT(*) {dari}", *params)
        params_halaman = [*params, per_page, offset]
    rows = await pool.fetch(
        f"{awalan}SELECT al.id AS log_id, (t.ord - 1)::int AS indeks, al.created_at, al.branch_code, "
        f"u.username AS user_name, t.elem AS trace, {USAGE_SELARAS_SQL} AS usage {dari} "
        f"ORDER BY {kolom_urut} {arah} NULLS LAST, al.id DESC, t.ord ASC LIMIT ${idx} OFFSET ${idx + 1}",
        *params_halaman)
    return {"data": [_baris_llm(r) for r in rows], "total": total, "page": page, "per_page": per_page}


def hasil_sql(elem: dict) -> str:
    """Hasil satu percobaan SQL: `ok` benar -> lolos; `gate='eksekusi'` -> gagal_eksekusi; selain itu ditolak."""
    if elem.get("ok") is True:
        return HASIL_LOLOS
    return HASIL_GAGAL if elem.get("gate") == GATE_EKSEKUSI else HASIL_DITOLAK


def hasil_tunggal(status) -> str:
    """Baris sintetis dari `generated_sql` (log tanpa `sql_attempts`): hasil dari status log."""
    return HASIL_LOLOS if status == STATUS_SUKSES else HASIL_GAGAL


def _baris_sql(row) -> dict:
    elem = json_aman(row["elem"])
    elem = elem if isinstance(elem, dict) else {}
    tunggal = row["tunggal"] is True
    return {
        "id": f"{row['log_id']}:{row['indeks']}", "log_id": row["log_id"], "indeks": row["indeks"],
        "created_at": row["created_at"], "branch_code": row["branch_code"], "user_name": row["user_name"],
        "sql": teks(elem.get("sql")), "final_sql": teks(elem.get("final_sql")),
        "gate": teks(elem.get("gate")) or None,  # penulis mengisi "" untuk percobaan yang lolos
        "hasil": hasil_tunggal(row["status_log"]) if tunggal else hasil_sql(elem),
        "alasan": teks(elem.get("reason")), "meta": elem.get("meta") is True,
        "duplikat": elem.get("duplicate_rejection") is True, "tunggal": tunggal, "attempt": elem,
    }


_KOLOM_DASAR_SQL = ("al.id AS log_id, {indeks} AS indeks, al.created_at, al.branch_code, u.username AS user_name, "
                    "t.elem AS elem, {tunggal} AS tunggal, al.status AS status_log, {hasil} AS hasil, {gate} AS gate")
def _dari_log(sumber_log: str = "audit_logs") -> str:
    return f"FROM {sumber_log} al LEFT JOIN users u ON u.id = al.user_id "


async def cari_sql(pool, *, page, per_page, q=None, branch_code=None, branch_codes=None, company_code=None,
                   bounds=None, parsed_from=None, parsed_to=None, sumber: str = "pengguna", log=None,
                   hasil=(), gerbang=(), sort_by: str = "created_at", sort_dir: str = "desc") -> dict:
    kolom_urut = _URUTAN_SQL.get(sort_by)
    if not kolom_urut:
        raise PermintaanDitolak(f"sort_by tidak valid: {sort_by}")
    dasar = await susun_filter_dasar(
        pool, alias="al", user_alias="u", company_code=company_code, branch_codes=branch_codes,
        branch_code=branch_code, bounds=bounds, parsed_from=parsed_from, parsed_to=parsed_to, q=q,
        q_ekstra=("COALESCE(t.elem->>'sql', '')",))
    umum = list(dasar.where)  # dipakai kedua cabang UNION: nomor parameter sama, nilainya sekali
    params = dasar.params
    idx = dasar.next_idx

    if log is not None:
        # log induk eksplisit mengalahkan sumber, agar tautan ke log uji/admin tidak mendarat di daftar kosong
        umum.append(f"al.id = ${idx}")
        params.append(log)
        idx += 1
    else:
        klausa = klausa_sumber(sumber, "al")
        if klausa:
            umum.append(klausa)
    luar: list[str] = []
    if hasil:
        luar.append(f"b.hasil = ANY(${idx}::text[])")
        params.append(list(hasil))
        idx += 1
    if gerbang:
        luar.append(f"b.gate = ANY(${idx}::text[])")
        params.append(list(gerbang))
        idx += 1

    cepat = jalur_cepat(q=q, sort_by=sort_by, filter_elemen=bool(hasil or gerbang))
    arah = "ASC" if str(sort_dir).lower() == "asc" else "DESC"
    offset = (page - 1) * per_page
    if cepat:
        # log dipilih lebih dulu di `_kandidat`; kedua cabang hanya memperluas log terpilih
        total = await _total_cepat(pool, KOLOM_BARIS_SQL, umum, params)
        awalan = _kandidat(KOLOM_BARIS_SQL, umum, arah, idx + 2)
        sumber_log = "kandidat"
        syarat = ""
        params_halaman = [*params, per_page, offset, offset + per_page]
    else:
        awalan, sumber_log = "", "audit_logs"
        syarat = "".join(f" AND {k}" for k in umum)
        params_halaman = [*params, per_page, offset]
    gabung, larik = larik_sekali(JALUR_ATTEMPTS)
    kolom_atp = _KOLOM_DASAR_SQL.format(indeks="(t.ord - 1)::int", tunggal="false", hasil=HASIL_ATTEMPT_SQL,
                                        gate=_GATE_ATTEMPT_SQL)
    kolom_tgl = _KOLOM_DASAR_SQL.format(indeks="0", tunggal="true", hasil=HASIL_TUNGGAL_SQL, gate="NULL::text")
    percobaan = (f"SELECT {kolom_atp} "
                 f"{_dari_log(sumber_log)}{gabung}CROSS JOIN LATERAL jsonb_array_elements({larik}) WITH ORDINALITY AS t(elem, ord) "
                 f"WHERE jsonb_typeof(t.elem) = 'object'{syarat}")
    tunggal = (f"SELECT {kolom_tgl} "
               f"{_dari_log(sumber_log)}{gabung}CROSS JOIN LATERAL (SELECT jsonb_build_object('sql', al.generated_sql) AS elem) AS t "
               f"WHERE jsonb_array_length({larik}) = 0 AND {SQL_TUNGGAL_ADA}{syarat}")
    dari = f"FROM ({percobaan} UNION ALL {tunggal}) b" + (f" WHERE {' AND '.join(luar)}" if luar else "")
    if not cepat:
        total = await pool.fetchval(f"SELECT COUNT(*) {dari}", *params)
    rows = await pool.fetch(
        f"{awalan}SELECT b.log_id, b.indeks, b.created_at, b.branch_code, b.user_name, b.elem, b.tunggal, b.status_log {dari} "
        f"ORDER BY {kolom_urut} {arah} NULLS LAST, b.log_id DESC, b.indeks ASC LIMIT ${idx} OFFSET ${idx + 1}",
        *params_halaman)
    return {"data": [_baris_sql(r) for r in rows], "total": total, "page": page, "per_page": per_page}
