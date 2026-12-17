"""Penolong parameter yang dipakai bersama semua endpoint daftar log admin (aktivitas, LLM, SQL, ...)."""
from datetime import date

from fastapi import HTTPException

from app.services.admin_report_scope import report_bounds

# Satu pola periode untuk semua daftar log; `7_days` = tujuh hari kalender lokal termasuk hari ini.
PERIODE_POLA = "^(today|7_days|month|year|all|custom)$"


def bersihkan(values):
    """Nilai facet: dipotong spasi, tanpa kosong/duplikat, urutan asli dipertahankan."""
    return list(dict.fromkeys(v.strip() for v in values or [] if v and v.strip()))


def nilai_sah(nama: str, values, sah: tuple[str, ...]) -> list[str]:
    values = bersihkan(values)
    if any(v not in sah for v in values):
        raise HTTPException(status_code=422, detail=f"Filter {nama} tidak valid.")
    return values


def rentang(period, date_from, date_to):
    """(bounds, parsed_from, parsed_to). asyncpg menolak string untuk parameter ::date, jadi diparse di sini."""
    try:
        parsed_from = date.fromisoformat(date_from) if date_from else None
        parsed_to = date.fromisoformat(date_to) if date_to else None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Filter tanggal harus format YYYY-MM-DD") from exc
    if parsed_from and parsed_to and parsed_from > parsed_to:
        raise HTTPException(status_code=400, detail="Tanggal mulai harus sebelum atau sama dengan tanggal akhir")
    if parsed_to and parsed_to.year == 9999:
        raise HTTPException(status_code=400, detail="Tanggal akhir terlalu besar.")
    bounds = report_bounds(period, parsed_from, parsed_to) if period else None
    return bounds, parsed_from, parsed_to
