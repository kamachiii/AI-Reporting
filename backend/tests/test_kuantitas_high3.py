"""Regresi HIGH-3 — satuan kuantitas tidak boleh diformat Rupiah.

Konteks (audit sprint-1 keamanan, HEAD 15c05f5): kueri komparasi servis tahunan
deterministik (`susun_kueri_komparasi_deterministik`) memberi alias `total_servis`
pada `COUNT(nomor)`. Whitelist `_is_column_money` mengenali `total_servis` sebagai
kolom moneter, sehingga jumlah work order diformat sebagai Rupiah (selisih ~6 orde
magnitudo dari revenue asli). Ringkasan juga menjumlahkan SEMUA kolom moneter.

Fix: alias -> `jumlah_wo` (konsisten konvensi kuantitas), seleksi SATU kolom
moneter via `_rank_money_column`, dan ringkasan jujur bila nilai biaya 0/absen.
"""
from app.services.fanout_engine import (
    _is_column_money as fanout_is_money,
    _is_column_qty as fanout_is_qty,
)
from app.services.result_normalizer import _is_col_money, _is_col_qty


COLUMNS = ["tahun", "jumlah_wo", "total_biaya_servis"]
ROWS = [[2024, 14812, 0], [2025, 13313, 0]]


# Kelas kanonik kolom ambigu lintas divisi: "qty" atau "money".
KELAS_KANONIK = {
    "total_servis": "money",
    "jumlah_wo": "qty",
    "total_wo": "qty",
    "grand_total_servis": "money",
    "total_biaya_servis": "money",
    "totalestimasibiaya": "money",
}


def _kelas(qty_fn, money_fn, nama):
    if money_fn(nama):
        return "money"
    if qty_fn(nama):
        return "qty"
    return "lain"


def test_klasifikasi_kolom_kanonik_sepakat():
    """fanout_engine dan result_normalizer sepakat kelas qty vs money."""
    for nama, harapan in KELAS_KANONIK.items():
        fanout_kelas = _kelas(fanout_is_qty, fanout_is_money, nama)
        norm_kelas = _kelas(_is_col_qty, _is_col_money, nama)
        assert fanout_kelas == harapan, (nama, fanout_kelas)
        assert norm_kelas == harapan, (nama, norm_kelas)
        assert fanout_kelas == norm_kelas, nama
