"""Helper kecil engine Vanna: batas cuplikan riwayat, teks klarifikasi berpilihan, izin grain bulanan."""
from __future__ import annotations

_SQL_PREV_MEMORY_MAX_CHAR = 500


_KOLOM_PREV_MAX = 24


def _dengan_pilihan(pertanyaan: str, opsi) -> str:
    """Pertanyaan klarifikasi beserta pilihannya bila pertanyaan belum menyebutnya.

    Teks ini tetap memuat daftar agar riwayat dan klien lama dapat dibaca. Router chat melepasnya lagi
    bila pilihan dikirim sebagai tombol (`pilihan_klarifikasi.terapkan_pilihan_publik`), jadi bentuk
    akhiran harus sama dengan `akhiran_daftar`.
    """
    from app.services.pilihan_klarifikasi import akhiran_daftar, daftar_pilihan
    daftar = daftar_pilihan(opsi)
    if not daftar or any(o.casefold() in (pertanyaan or '').casefold() for o in daftar):
        return pertanyaan
    return (pertanyaan or '').rstrip() + akhiran_daftar(daftar)
