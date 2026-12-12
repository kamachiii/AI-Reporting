from decimal import Decimal

from app.services.answer_blocks import _rupiah_singkat
from app.services.fanout_engine import _format_rupiah_singkat
from app.services.format_rupiah import rupiah_singkat


def test_satu_aturan_pembulatan_untuk_semua_kalimat_jawaban():
    # 33.915.000.000 dulu tampil 33,91 (float .2f) di ringkasan dan 33,92 (Decimal) di kartu.
    for nilai in (33915000000, 33915000000.0, Decimal('33915000000')):
        assert rupiah_singkat(nilai) == 'Rp 33,92 Miliar'
        assert _format_rupiah_singkat(nilai) == _rupiah_singkat(Decimal(str(nilai))) == 'Rp 33,92 Miliar'


def test_satuan_naik_dan_nilai_kecil():
    assert rupiah_singkat(999995000) == 'Rp 1 Miliar'
    assert rupiah_singkat(2500000) == 'Rp 2,5 Juta'
    assert rupiah_singkat(950000) == 'Rp 950.000'
    assert rupiah_singkat(-1.2e9) == 'Rp -1,2 Miliar'
    assert rupiah_singkat('bukan angka') == 'Rp bukan angka'
