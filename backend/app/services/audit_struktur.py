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
