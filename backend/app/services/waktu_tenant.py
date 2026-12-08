"""Waktu menurut zona data tenant (Fase 1.4).

"Tahun ini", "bulan lalu", dan "hari ini" pada pertanyaan dihitung dari tanggal di zona data cabang, bukan dari jam
server aplikasi (`datetime.now()`), bukan dari `CURRENT_DATE` database tenant (zona dan jam server DB bisa
berbeda), dan bukan tahun yang ditulis tetap di kode. Zona disimpan di `tenants.zona_waktu_data` (migrasi 051) dan
ikut dimuat di baris tenant permintaan; tanpa baris tenant atau sebelum migrasi diterapkan, Asia/Jakarta.
"""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

ZONA_BAWAAN = "Asia/Jakarta"


def zona_valid(nama) -> bool:
    if not isinstance(nama, str) or not nama.strip() or len(nama) > 100:
        return False
    try:
        ZoneInfo(nama)
    except (ZoneInfoNotFoundError, ValueError):
        return False
    return nama in available_timezones() or nama == "UTC"


def zona_aktif() -> str:
    """Zona data tenant permintaan ini; nilai kosong/tidak sah jatuh ke Asia/Jakarta."""
    from app.services.database_source import current_tenant_row
    baris = current_tenant_row() or {}
    nama = baris.get("zona_waktu_data") if hasattr(baris, "get") else None
    return nama if zona_valid(nama) else ZONA_BAWAAN


def sekarang(zona: str | None = None) -> datetime:
    return datetime.now(ZoneInfo(zona if zona_valid(zona) else zona_aktif()))


def hari_ini(zona: str | None = None) -> date:
    return sekarang(zona).date()


def tahun_ini(zona: str | None = None) -> int:
    return hari_ini(zona).year
