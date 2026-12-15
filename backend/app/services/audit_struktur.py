"""Aturan turunan struktur `audit_logs` (kepala dan aksi admin), satu sumber untuk penulisan, backfill, dan tes.

Fungsi murni tanpa I/O. Hasilnya harus sama persis dengan ekspresi SQL lama:
- kategori: `COALESCE(ai_json_filter->>'category', ai_json_filter->>'mode', 'data_query')`;
- hasil: `audit_reporting.RESULT_STATE_SQL` (lewat `audit_result_status`, aturannya tidak diduplikasi di sini);
- kelas: `audit_kelas.kelas_log`.

Kontrak: semua fungsi menerima `ai_json` yang SUDAH didecode (dict atau nilai JSON lain). String mentah diperlakukan
sebagai skalar, sama dengan jsonb string di PostgreSQL; pemanggil yang membaca kolom teks dari asyncpg wajib
`json.loads` lebih dulu.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from app.services.audit_kelas import kelas_log
from app.services.audit_nilai import angka, hasil_sql, hasil_tunggal, teks
from app.services.audit_reporting import audit_result_status

_AWALAN_AKSI = re.compile(r"\[[^\]\r\n]*\](?: |$)")


def objek_dari(prompt_text):
    """`'[user-create] budi'` -> `'budi'`; teks tanpa awalan `[aksi] ` apa adanya; bukan teks -> None."""
    if not isinstance(prompt_text, str):
        return None
    awalan = _AWALAN_AKSI.match(prompt_text)
    return prompt_text[awalan.end():] if awalan else prompt_text


def teks_jsonb(nilai) -> str | None:
    """Meniru operator `->>` PostgreSQL pada nilai JSON hasil `json.loads`.

    Untuk dict/list multi-kunci, urutan kunci dan normalisasi angka jsonb PostgreSQL bisa berbeda dari `json.dumps`.
    """
    if nilai is None:
        return None
    if isinstance(nilai, str):
        return nilai
    if isinstance(nilai, bool):
        return "true" if nilai else "false"
    return json.dumps(nilai, ensure_ascii=False)


def _bidang(ai_json, kunci: str) -> str | None:
    return teks_jsonb(ai_json.get(kunci)) if isinstance(ai_json, dict) else None


def kategori_log(ai_json) -> str:
    kategori = _bidang(ai_json, "category")
    if kategori is None:
        kategori = _bidang(ai_json, "mode")
    return "data_query" if kategori is None else kategori


def hasil_log(status, ai_json) -> str:
    # Hanya dict yang diteruskan: `audit_result_status` men-decode `str`, sedangkan jsonb string adalah skalar.
    return audit_result_status(status, ai_json if isinstance(ai_json, dict) else None)


@dataclass(frozen=True)
class Kepala:
    kategori: str
    kelas: str
    provider: str | None
    model: str | None
    jalur_jawaban: str | None
    hasil: str


def kepala_dari_log(*, ai_json, status) -> Kepala:
    kategori = kategori_log(ai_json)
    return Kepala(
        kategori=kategori,
        kelas=kelas_log(kategori),
        provider=_bidang(ai_json, "provider") or None,
        model=_bidang(ai_json, "model") or None,
        jalur_jawaban=_bidang(ai_json, "jalur_jawaban") or None,
        hasil=hasil_log(status, ai_json),
    )


def tindakan_admin(*, ai_json, prompt_text, kategori) -> tuple[str, str | None]:
    """`(aksi, objek)`: aksi dari `ai_json['aksi']` bila string tak kosong, selain itu kategori."""
    aksi = ai_json.get("aksi") if isinstance(ai_json, dict) else None
    return (aksi if isinstance(aksi, str) and aksi else kategori), objek_dari(prompt_text)


# --- baris anak (`audit_llm_panggilan`, `audit_sql_percobaan`) ---------------------------------------------------
# Satu elemen objek `llm_call_trace[]` / `sql_attempts[]` = satu baris, sama dengan kueri tab lama
# (`jsonb_array_elements ... WITH ORDINALITY`): elemen bukan objek dilewati tetapi tetap memakai satu posisi, dan
# `indeks` = posisi di larik asli (0-based). Log fan-out membawa larik per tab di `tab_sql_attempts[tab]` dan
# `tab_stage_timing[tab].llm_call_trace` (`vanna_engine`); barisnya bertab `tab`, baris tingkat log bertab ''.
# `tab_stage_timing[tab]` ditulis `vanna_audit._waktu_tahap_audit_aman`, yang memuat `llm_call_trace` dan
# `llm_per_call_usage` bila ada; tab tanpa kunci itu tidak menghasilkan baris LLM.
_BIGINT_MIN, _BIGINT_MAX = -(2 ** 63), 2 ** 63 - 1
_KUNCI_TOKEN = ("prompt_tokens", "completion_tokens", "cached_tokens", "total_tokens")


@dataclass(frozen=True)
class BarisLlm:
    tab: str
    indeks: int
    fase: str | None
    hasil: str | None
    provider_model: str | None
    durasi_ms: float | None
    token_prompt: int | None
    token_completion: int | None
    token_cached: int | None
    token_total: int | None
    elemen: dict


@dataclass(frozen=True)
class BarisSql:
    tab: str
    indeks: int
    sql: str | None
    final_sql: str | None
    gate: str | None
    hasil: str
    alasan: str | None
    meta: bool
    duplikat: bool
    tunggal: bool
    elemen: dict


def _per_tab(ai_json, kunci_log: str, kunci_tab: str):
    """`(tab, nilai)`: nilai tingkat log (`ai_json[kunci_log]`, tab '') lalu `ai_json[kunci_tab][tab]` per tab.

    `tab_*` yang bukan objek dilewati; kunci tab kosong juga (akan bentrok dengan baris tingkat log).
    """
    if not isinstance(ai_json, dict):
        return
    yield "", ai_json.get(kunci_log)
    per_tab = ai_json.get(kunci_tab)
    if isinstance(per_tab, dict):
        for tab, nilai in per_tab.items():
            if isinstance(tab, str) and tab:
                yield tab, nilai


def _elemen_objek(larik):
    """`(posisi, elemen)` untuk elemen objek sebuah larik; bukan larik -> kosong."""
    if isinstance(larik, list):
        for posisi, elemen in enumerate(larik):
            if isinstance(elemen, dict):
                yield posisi, elemen


def _durasi(nilai) -> float | None:
    nilai = angka(nilai)
    try:
        return None if nilai is None else float(nilai)
    except OverflowError:  # int JSON di luar jangkauan float
        return None


def _token(usage, kunci: str) -> int | None:
    """Token kolom bigint: bilangan bulat (float integral ikut), selain itu atau di luar jangkauan -> None."""
    nilai = angka(usage.get(kunci)) if isinstance(usage, dict) else None
    if isinstance(nilai, float):
        nilai = int(nilai) if nilai.is_integer() else None
    return nilai if nilai is not None and _BIGINT_MIN <= nilai <= _BIGINT_MAX else None


def baris_llm(ai_json) -> list[BarisLlm]:
    """Baris `audit_llm_panggilan` dari `stage_timing.llm_call_trace` (tab '') dan tiap tab fan-out.

    Token dipasang hanya bila `llm_per_call_usage` (dalam `stage_timing` yang sama) adalah larik dengan panjang yang
    sama dengan `llm_call_trace`: penulis hanya menambah usage bila tidak nol dan audit membuang item kosong,
    sehingga indeksnya bisa bergeser; bila tidak selaras semua token None (tidak menebak pemilik angkanya).
    """
    hasil: list[BarisLlm] = []
    for tab, timing in _per_tab(ai_json, "stage_timing", "tab_stage_timing"):
        if not isinstance(timing, dict):
            continue
        trace, usage = timing.get("llm_call_trace"), timing.get("llm_per_call_usage")
        selaras = isinstance(trace, list) and isinstance(usage, list) and len(trace) == len(usage)
        for posisi, elem in _elemen_objek(trace):
            pakai = usage[posisi] if selaras else None
            hasil.append(BarisLlm(
                tab=tab, indeks=posisi, fase=teks(elem.get("phase")), hasil=teks(elem.get("outcome")),
                provider_model=teks(elem.get("provider_model")), durasi_ms=_durasi(elem.get("duration_ms")),
                token_prompt=_token(pakai, _KUNCI_TOKEN[0]), token_completion=_token(pakai, _KUNCI_TOKEN[1]),
                token_cached=_token(pakai, _KUNCI_TOKEN[2]), token_total=_token(pakai, _KUNCI_TOKEN[3]),
                elemen=elem))
    return hasil


def baris_sql(*, ai_json, generated_sql, status) -> list[BarisSql]:
    """Baris `audit_sql_percobaan` dari `sql_attempts` (tab ''), `tab_sql_attempts[tab]`, dan baris tunggal.

    Baris tunggal (`tunggal=True`, indeks 0, tab '') dibuat dari `generated_sql` hanya bila larik tingkat log
    kosong atau bukan larik dan SQL-nya tak kosong; `tab_sql_attempts` tidak ikut menentukan (kueri tab lama).
    Kosong dinilai seperti `NULLIF(btrim(generated_sql), '')`: hanya spasi biasa yang dipangkas.
    """
    hasil: list[BarisSql] = []
    for tab, larik in _per_tab(ai_json, "sql_attempts", "tab_sql_attempts"):
        for posisi, elem in _elemen_objek(larik):
            hasil.append(BarisSql(
                tab=tab, indeks=posisi, sql=teks(elem.get("sql")), final_sql=teks(elem.get("final_sql")),
                gate=teks(elem.get("gate")) or None, hasil=hasil_sql(elem), alasan=teks(elem.get("reason")),
                meta=elem.get("meta") is True, duplikat=elem.get("duplicate_rejection") is True, tunggal=False,
                elemen=elem))
    tingkat_log = ai_json.get("sql_attempts") if isinstance(ai_json, dict) else None
    if not (isinstance(tingkat_log, list) and tingkat_log) and isinstance(generated_sql, str) \
            and generated_sql.strip(" "):
        hasil.insert(0, BarisSql(
            tab="", indeks=0, sql=generated_sql, final_sql=None, gate=None, hasil=hasil_tunggal(status), alasan=None,
            meta=False, duplikat=False, tunggal=True, elemen={"sql": generated_sql}))
    return hasil
