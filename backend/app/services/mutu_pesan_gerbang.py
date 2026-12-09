"""Mutu pesan tolakan gerbang: setiap tolakan harus bisa ditindaklanjuti model pada percobaan berikutnya.

Tolakan yang hanya berkata "tidak tersedia" tanpa menyebut apa yang salah membuat model mengulang kesalahan yang
sama sampai batas percobaan (eval #1025, 9 Des 2026: tiga percobaan ditolak dengan pesan identik). Pesan dianggap
bisa ditindaklanjuti bila (1) menyebut subjek konkret yang ada di SQL atau pertanyaan, atau potongan kode, dan
(2) menyebut perbaikan. Dipakai tes kontrak dan `scripts/korpus_gerbang.py ukur` untuk mengukur semua alasan.
"""
from __future__ import annotations

import re

_PERBAIKAN = re.compile(
    r"\b(gunakan|tambahkan|pertahankan|kembalikan|harus|wajib|batasi|hapus|ganti|tulis|pakai|minta|tanyakan|"
    r"jangan|pilih|sertakan|baca|hitung|terapkan|kelompokkan|ulangi|relasikan|tampilkan|urutkan|hentikan|"
    r"memerlukan|membutuhkan)\b", re.IGNORECASE)
_KODE = re.compile(r"`[^`]+`|'[^']+'|\b\w+\.\w+\b")
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")
_ANGKA = re.compile(r"\b\d{1,4}\b")


def subjek_konkret(alasan: str, sql: str = "", pertanyaan: str = "") -> bool:
    """True bila pesan menyebut potongan kode, identifier dari SQL, atau angka/tahun dari pertanyaan."""
    if _KODE.search(alasan or ""):
        return True
    teks = (alasan or "").lower()
    identifier = {t.lower() for t in _IDENTIFIER.findall(sql or "")}
    if any(re.search(rf"\b{re.escape(t)}\b", teks) for t in identifier if "_" in t or len(t) >= 5):
        return True
    return bool(set(_ANGKA.findall(pertanyaan or "")) & set(_ANGKA.findall(alasan or "")))


def bisa_ditindaklanjuti(alasan: str, sql: str = "", pertanyaan: str = "") -> bool:
    return bool(alasan) and bool(_PERBAIKAN.search(alasan)) and subjek_konkret(alasan, sql, pertanyaan)
