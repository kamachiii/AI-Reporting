"""Satu formatter angka dan rupiah ringkas untuk kalimat jawaban.

Sebelumnya `answer_blocks` membulatkan setengah-genap (Decimal) dan `fanout_engine` memakai float
`.2f`, sehingga 33.915.000.000 tampil "Rp 33,92 Miliar" di satu kartu dan "Rp 33,91 Miliar" di
ringkasan jawaban yang sama. Aturannya kini sama dengan frontend (`Intl.NumberFormat`): maksimal
dua desimal, setengah dibulatkan menjauhi nol, titik ribuan, koma pecahan.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_SATUAN = ((Decimal(10) ** 12, 'Triliun'), (Decimal(10) ** 9, 'Miliar'), (Decimal(10) ** 6, 'Juta'))


def ke_decimal(nilai) -> Decimal | None:
    """Float lewat repr terpendeknya, seperti Intl: 33.915 tetap 33.915, bukan 33.91499..."""
    try:
        angka = nilai if isinstance(nilai, Decimal) else Decimal(str(nilai))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return angka if angka.is_finite() else None


def angka_id(angka: Decimal, desimal: int = 2) -> str:
    """Format id-ID: titik ribuan, koma pecahan, pecahan nol dibuang."""
    bulat = angka.quantize(Decimal(1).scaleb(-desimal), rounding=ROUND_HALF_UP)
    teks = f'{bulat:,.{desimal}f}'.replace(',', '_').replace('.', ',').replace('_', '.')
    if ',' in teks:
        teks = teks.rstrip('0').rstrip(',')
    return teks


def rupiah_singkat(nilai) -> str:
    """'Rp 33,92 Miliar'; di bawah satu juta ditulis utuh ('Rp 950.000')."""
    angka = ke_decimal(nilai)
    if angka is None:
        return f'Rp {nilai}'
    besar = abs(angka)
    for i, (batas, satuan) in enumerate(_SATUAN):
        if besar >= batas:
            # Naik satu satuan bila pembulatan mencapai 1.000: "Rp 1 Miliar", bukan "Rp 1.000 Juta".
            if i and (besar / batas).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP) >= 1000:
                batas, satuan = _SATUAN[i - 1]
            return f'Rp {angka_id(angka / batas)} {satuan}'
    return f'Rp {angka_id(angka, 0)}'
