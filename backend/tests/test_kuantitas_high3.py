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
from app.services.vanna_engine import (
    _format_ringkasan_otomatis,
    _is_column_money as vanna_is_money,
    _is_column_qty as vanna_is_qty,
    susun_kueri_komparasi_deterministik,
)


COLUMNS = ["tahun", "jumlah_wo", "total_biaya_servis"]
ROWS = [[2024, 14812, 0], [2025, 13313, 0]]


def test_kuantitas_tidak_diformat_rupiah():
    """Kuantitas WO TIDAK boleh muncul sebagai Rupiah saat biaya 0."""
    ringkasan = _format_ringkasan_otomatis([list(r) for r in ROWS], list(COLUMNS))
    assert "Rp" not in ringkasan, ringkasan
    assert "14.812" in ringkasan, ringkasan
    assert "13.313" in ringkasan, ringkasan


def test_alias_komparasi_bukan_nama_moneter():
    """Alias `jumlah_wo` = kuantitas, BUKAN moneter; alias lama memang moneter."""
    assert vanna_is_qty("jumlah_wo") is True
    assert vanna_is_money("jumlah_wo") is False
    assert fanout_is_qty("jumlah_wo") is True
    assert fanout_is_money("jumlah_wo") is False
    assert _is_col_qty("jumlah_wo") is True
    assert _is_col_money("jumlah_wo") is False
    # Akar HIGH-3: `total_servis` memang diklasifikasikan moneter -> alias itu
    # tidak boleh lagi dipakai untuk COUNT.
    assert fanout_is_money("total_servis") is True

    sql = susun_kueri_komparasi_deterministik(
        {"periods": [2024, 2025], "subject": "servis"},
        "bandingkan jumlah servis 2024 vs 2025",
    )
    assert sql is not None, sql
    assert "AS jumlah_wo" in sql, sql
    assert "AS total_servis" not in sql, sql


def test_ringkasan_biaya_nol_jujur():
    """Biaya seluruhnya 0 -> nyatakan tidak tersedia, BUKAN 'total Rp 0'."""
    ringkasan = _format_ringkasan_otomatis([list(r) for r in ROWS], list(COLUMNS))
    assert "tidak tersedia" in ringkasan, ringkasan
    assert "Rp 0" not in ringkasan, ringkasan
    assert "total Rp" not in ringkasan, ringkasan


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
    """vanna_engine, fanout_engine, result_normalizer sepakat kelas qty vs money."""
    for nama, harapan in KELAS_KANONIK.items():
        vanna_kelas = _kelas(vanna_is_qty, vanna_is_money, nama)
        fanout_kelas = _kelas(fanout_is_qty, fanout_is_money, nama)
        norm_kelas = _kelas(_is_col_qty, _is_col_money, nama)
        assert vanna_kelas == harapan, (nama, vanna_kelas)
        assert fanout_kelas == harapan, (nama, fanout_kelas)
        assert norm_kelas == harapan, (nama, norm_kelas)
        assert vanna_kelas == fanout_kelas == norm_kelas, nama
