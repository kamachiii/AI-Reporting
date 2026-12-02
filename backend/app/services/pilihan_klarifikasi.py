"""Pilihan klarifikasi yang dikirim ke antarmuka sebagai tombol.

Model mengirim `clarification_options` bersama pertanyaan klarifikasi. Pilihan itu disimpan di
`pending_clarification` (state internal, tidak dikirim ke klien) dan juga ditempel ke teks jawaban
sebagai daftar bernomor supaya klien lama tetap dapat membacanya. Modul ini menurunkan daftar
publik `clarification_options` dan melepas daftar bernomor dari teks bila tombol akan tampil.
"""
from app.services.narasi_publik import _posisi_kode

MAKS_PILIHAN = 6
MAKS_PANJANG = 160
_JUDUL_DAFTAR = '\n\nPilihan:\n'


def daftar_pilihan(opsi) -> list[str]:
    """Pilihan berupa teks rapi: spasi dirapatkan, kosong/duplikat dibuang, maksimal enam."""
    hasil: list[str] = []
    for o in opsi if isinstance(opsi, list) else []:
        if not isinstance(o, str):
            continue
        teks = ' '.join(o.split())
        if teks and len(teks) <= MAKS_PANJANG and teks.casefold() not in {h.casefold() for h in hasil}:
            hasil.append(teks)
    return hasil[:MAKS_PILIHAN]


def akhiran_daftar(opsi: list[str]) -> str:
    return _JUDUL_DAFTAR + '\n'.join(f'{i}. {o}' for i, o in enumerate(opsi, 1))


def tanpa_daftar_pilihan(teks, opsi: list[str]):
    """Teks tanpa daftar bernomor yang ditempel `_dengan_pilihan`; teks lain tidak diubah."""
    if not isinstance(teks, str) or not opsi:
        return teks
    akhiran = akhiran_daftar(opsi)
    return teks[:-len(akhiran)].rstrip() if teks.endswith(akhiran) else teks


def terapkan_pilihan_publik(response: dict, sql_terlihat: bool) -> dict:
    """Tambahkan `clarification_options` pada respons klarifikasi.

    Untuk role tanpa hak SQL, pilihan yang memuat nama teknis membatalkan seluruh tombol: daftar
    sebagian akan menyesatkan, jadi teks (yang kemudian disaring seperti biasa) tetap dipakai.
    """
    pending = response.get('pending_clarification')
    if response.get('conversation_kind') != 'clarification' or not isinstance(pending, dict):
        return response
    opsi = daftar_pilihan(pending.get('options'))
    if not opsi or (not sql_terlihat and any(_posisi_kode(o) is not None for o in opsi)):
        return response
    response['clarification_options'] = opsi
    response['ringkasan'] = tanpa_daftar_pilihan(response.get('ringkasan'), opsi)
    return response
