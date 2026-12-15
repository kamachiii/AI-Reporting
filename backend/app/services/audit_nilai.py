"""Aturan nilai murni untuk log turunan (hasil SQL, angka, teks) tanpa impor `app.*`.

Dipakai `audit_log_turunan` (pembaca tab) dan `audit_struktur` (pengurai baris anak). Dipisah agar modul tulis
(`audit_struktur`) tidak bergantung pada modul baca dan tidak membentuk siklus impor.
"""
from __future__ import annotations

import math

# Hasil percobaan SQL. `hasil_sql` dan `hasil_tunggal` menulis kolom `hasil` tabel anak (`audit_struktur`); filter
# `HASIL_SQL_VALID` di `audit_log_turunan` memakai konstanta yang sama agar filter dan nilai tersimpan tidak berbeda.
HASIL_LOLOS, HASIL_DITOLAK, HASIL_GAGAL = "lolos", "ditolak_gerbang", "gagal_eksekusi"
GATE_EKSEKUSI = "eksekusi"
STATUS_SUKSES = "success"


def angka(nilai):
    """Angka JSON apa adanya; bool, teks, NaN/inf, dan bentuk lain -> None."""
    if isinstance(nilai, bool) or not isinstance(nilai, (int, float)):
        return None
    if isinstance(nilai, float) and not math.isfinite(nilai):
        return None
    return nilai


def teks(nilai):
    return nilai if isinstance(nilai, str) else None


def hasil_sql(elem: dict) -> str:
    """Hasil satu percobaan SQL: `ok` benar -> lolos; `gate='eksekusi'` -> gagal_eksekusi; selain itu ditolak."""
    if elem.get("ok") is True:
        return HASIL_LOLOS
    return HASIL_GAGAL if elem.get("gate") == GATE_EKSEKUSI else HASIL_DITOLAK


def hasil_tunggal(status) -> str:
    """Baris sintetis dari `generated_sql` (log tanpa `sql_attempts`): hasil dari status log."""
    return HASIL_LOLOS if status == STATUS_SUKSES else HASIL_GAGAL
