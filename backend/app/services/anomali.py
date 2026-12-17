"""Deteksi anomali deterministik pada hasil tabel terverifikasi, tanpa model.

Temuan dihitung dari baris hasil yang sama dengan tabel yang tampil, sehingga setiap kalimat punya
bukti (indeks baris dan nilai). Statistik memakai median dan MAD (robust z-score, ambang 3,5), bukan
rata-rata, agar satu lonjakan tidak menggeser pola dasarnya.

Yang dinyatakan hanya apa yang terlihat pada hasil: "jauh di atas/bawah pola periode lain", "bernilai
nol pada hasil", "tidak ada baris untuk bulan X". Sebab bisnis tidak pernah disimpulkan di sini, dan
baris yang tidak ada tidak diklaim sebagai transaksi nol.
"""
from __future__ import annotations

import re
from decimal import Decimal
from statistics import median

from app.services.answer_blocks import (
    _BULAN, _desimal, _kapital, _kolom_ukur, _kolom_waktu, _label, _nilai_teks, _tahun_dari_nilai, _tampilan_bulan,
)

MIN_TITIK = 6
AMBANG_Z = 3.5
MAKS_TEMUAN_PER_METRIK = 3
_MAKS_BARIS = 400


def _kunci_urut(kolom: list[str], baris: list[dict], ukur: list[str]) -> str | None:
    """Kolom pembeda baris: bukan metrik, bernilai beragam, mengutamakan bulan."""
    kandidat = [c for c in kolom if c not in ukur and len({str(r.get(c)) for r in baris}) > 1]
    for c in kandidat:
        if str(c).lower() in {'bulan', 'month', 'periode', 'period'}:
            return c
    return kandidat[0] if kandidat else None


def _nama_kunci(nilai, kolom: str) -> str:
    if str(kolom).lower() in {'bulan', 'month'}:
        nama = _tampilan_bulan(nilai)
        if nama:
            return nama
    tahun = _tahun_dari_nilai(nilai)
    m = re.match(r'^(20\d{2})-(0[1-9]|1[0-2])', str(nilai))
    if tahun and m:
        return f'{_BULAN[int(m.group(2)) - 1]} {m.group(1)}'
    return str(nilai)


def _bulan_berurut(kunci_nilai: list) -> list[int] | None:
    """Nomor bulan 1..12 bila kunci berupa bulan (angka atau YYYY-MM) dari satu tahun; selain itu None."""
    hasil = []
    tahun = set()
    for v in kunci_nilai:
        m = re.match(r'^(20\d{2})-(0[1-9]|1[0-2])$', str(v))
        if m:
            tahun.add(m.group(1))
            hasil.append(int(m.group(2)))
            continue
        d = _desimal(v)
        if d is not None and d == d.to_integral_value() and 1 <= int(d) <= 12:
            hasil.append(int(d))
        else:
            return None
    return hasil if len(tahun) <= 1 and len(set(hasil)) == len(hasil) else None


def _robust_z(nilai: list[Decimal]) -> tuple[Decimal, list[Decimal | None]] | None:
    pusat = median(nilai)
    simpangan = [abs(v - pusat) for v in nilai]
    mad = median(simpangan)
    if mad == 0:
        rata = sum(simpangan) / len(simpangan)
        if rata == 0:
            return None
        return pusat, [Decimal('0.7979') * (v - pusat) / rata for v in nilai]
    return pusat, [Decimal('0.6745') * (v - pusat) / mad for v in nilai]


def deteksi_anomali(kolom: list[str], baris: list[dict], metadata: dict, *, hanya_deret_waktu: bool = False) -> list[dict]:
    """Temuan terurut menurut kekuatan: [{measure, label, kind, key, key_label, row_index, value,
    median, rasio, jenis, skor, kalimat}]. Kosong bila data terlalu sedikit atau tidak ada yang menyimpang."""
    if not kolom or not baris or len(baris) > _MAKS_BARIS:
        return []
    ukur = _kolom_ukur(kolom, metadata, baris)
    kunci = _kunci_urut(kolom, baris, ukur)
    if not ukur or kunci is None or len(baris) < MIN_TITIK:
        return []
    # Pada peringkat atau daftar kelompok (model, cabang) item teratas hampir selalu jauh di atas median,
    # jadi analisis proaktif hanya untuk deret waktu; analisis yang diminta pengguna boleh semua kunci.
    if hanya_deret_waktu and not _kolom_waktu(kunci, baris):
        return []
    temuan: list[dict] = []
    for m in ukur:
        info = metadata[m]
        titik = [(i, _desimal(r.get(m))) for i, r in enumerate(baris)]
        titik = [(i, v) for i, v in titik if v is not None]
        if len(titik) < MIN_TITIK:
            continue
        hitung = _robust_z([v for _, v in titik])
        if hitung is None:
            continue
        pusat, skor = hitung
        kind, nama_ukur = info.get('kind'), (info.get('label') or _kapital(_label(m)))
        per_metrik = []
        for (i, v), z in zip(titik, skor, strict=True):
            if v == 0 and pusat > 0:
                jenis = 'nol'
            elif abs(z) >= Decimal(str(AMBANG_Z)):
                jenis = 'lonjakan' if z > 0 else 'penurunan'
            else:
                continue
            nama = _nama_kunci(baris[i].get(kunci), kunci)
            rasio = (v / pusat) if pusat != 0 else None
            if jenis == 'lonjakan':
                kalimat = (f"{nama}: {nama_ukur.lower()} {_nilai_teks(v, kind)}"
                           + (f", sekitar {_angka_x(rasio)} kali median periode lain ({_nilai_teks(pusat, kind)})" if rasio else '')
                           + ', jauh di atas pola periode lain.')
            elif jenis == 'penurunan':
                kalimat = (f"{nama}: {nama_ukur.lower()} {_nilai_teks(v, kind)}, jauh di bawah median periode lain "
                           f"({_nilai_teks(pusat, kind)}).")
            else:
                kalimat = (f"{nama}: {nama_ukur.lower()} bernilai 0 pada hasil, padahal median periode lain "
                           f"{_nilai_teks(pusat, kind)}.")
            per_metrik.append({
                'measure': m, 'label': nama_ukur, 'kind': kind, 'key': kunci, 'key_label': nama,
                'row_index': i, 'value': v, 'median': pusat, 'rasio': rasio, 'jenis': jenis,
                'skor': abs(z), 'kalimat': kalimat,
            })
        per_metrik.sort(key=lambda t: t['skor'], reverse=True)
        temuan.extend(per_metrik[:MAKS_TEMUAN_PER_METRIK])

    # Celah kalender: bulan yang tidak ada di antara bulan pertama dan terakhir pada hasil.
    bulan = _bulan_berurut([r.get(kunci) for r in baris])
    if bulan and len(bulan) >= 3:
        hilang = [b for b in range(min(bulan), max(bulan) + 1) if b not in bulan]
        if hilang:
            nama = ', '.join(_BULAN[b - 1] for b in hilang)
            temuan.append({
                'measure': None, 'label': None, 'kind': None, 'key': kunci, 'key_label': nama,
                'row_index': None, 'value': None, 'median': None, 'rasio': None, 'jenis': 'celah',
                'skor': Decimal('999'),
                'kalimat': (f"Tidak ada baris untuk {nama} pada hasil, di antara {_BULAN[min(bulan) - 1]} dan "
                            f"{_BULAN[max(bulan) - 1]}. Ini belum berarti transaksinya nol."),
            })
    temuan.sort(key=lambda t: t['skor'], reverse=True)
    return temuan


def _angka_x(rasio: Decimal) -> str:
    teks = f'{rasio:.1f}'.replace('.', ',')
    return teks[:-2] if teks.endswith(',0') else teks


_CUE_ANALISIS = re.compile(
    r'\b(?:aneh|janggal|ganjil|anomali|keanehan|tidak\s+(?:wajar|biasa|normal)|tak\s+wajar|mencurigakan|'
    r'menyimpang|penyimpangan|lonjakan|melonjak|anjlok|drastis|kenapa|mengapa|penyebab|analisis|analisa|insight|'
    r'temuan|ada\s+apa)\b', re.IGNORECASE)


_CUE_TELUSURI = re.compile(
    r'\b(?:telusuri|menelusuri|selidiki|menyelidiki|investigasi|cari\s+tahu|bedah|gali|korek|rincikan\s+penyebab|'
    r'analisis\s+lebih|periksa\s+lebih|cek\s+lebih)\b', re.IGNORECASE)


def minta_telusuri(pertanyaan: str) -> bool:
    """Perintah eksplisit menelusuri dengan query baru, bukan sekadar meminta penjelasan hasil.

    "Kenapa X?" tetap penjelasan hasil sebelumnya (tanpa query baru, tanpa mengarang sebab). Bila pengguna
    memerintahkan menelusuri/menyelidiki, query penelusuran baru diperbolehkan dan hasilnya ditampilkan.
    """
    return bool(_CUE_TELUSURI.search(pertanyaan or ''))


def ingin_analisis(pertanyaan: str) -> bool:
    """Pertanyaan meminta menelusuri keanehan/sebab, bukan sekadar menampilkan angka.

    Dipakai hanya untuk tidak memotong jalur jawaban deterministik, supaya agen sempat memakai
    `temukan_anomali` dan menelusuri sebab. Pertanyaan lain tetap mendapat temuan kuat secara proaktif
    (tanpa model) lewat `deteksi_anomali`, jadi parafrase yang tak terdaftar di sini tidak kehilangan temuan.
    """
    return bool(_CUE_ANALISIS.search(pertanyaan or ''))


def untuk_model(temuan: list[dict]) -> list[dict]:
    """Bentuk ringkas untuk dibaca agen: tanpa objek Decimal, hanya yang perlu ditelusuri."""
    return [{'jenis': t['jenis'], 'periode': t['key_label'], 'metrik': t['label'], 'baris': t['row_index'],
             'nilai': float(t['value']) if t['value'] is not None else None,
             'median': float(t['median']) if t['median'] is not None else None,
             'kalimat': t['kalimat']} for t in temuan]
