"""SUM atas kolom bukan uang adalah kuantitas, sehingga nilainya menjadi bukti narasi.

Run #1110 kasus 98 (LCL_CH_02): `SUM(StockAwal + Masuk - Keluar) AS sisa_stok` tidak mendapat jenis apa pun, jadi
penjelasan pendukung yang menyebut sisa stok ditolak empat kali berturut-turut walaupun angkanya ada di hasil.
"""
import pytest

from app.services.database_source import source_scope
from app.services.result_semantics import result_column_metadata
from app.services.vanna_engine import _ringkasan_vanna_sdk_aman

SQL = ("SELECT t.LokasiCabang AS lokasi_cabang, t.Periode AS periode_terakhir, COUNT(*) AS jumlah_baris_part, "
       "SUM(t.StockAwal + t.Masuk - t.Keluar) AS sisa_stok FROM SrvT_StockParts AS t GROUP BY t.LokasiCabang, t.Periode")
KOLOM = ["lokasi_cabang", "periode_terakhir", "jumlah_baris_part", "sisa_stok"]
BARIS = [["CAB01", 202506, 5, 702], ["CAB02", 202506, 1, 715], ["CAB03", 202505, 1, 1]]


@pytest.mark.parametrize("engine", ["clickhouse", "postgresql"])
def test_sum_stok_adalah_kuantitas_dan_sum_uang_tetap_uang(engine):
    with source_scope({"db_engine": engine}):
        stok = result_column_metadata(SQL, KOLOM)
        uang = result_column_metadata("SELECT SUM(grandtotal) AS nilai FROM srvt_faktur", ["nilai"])
    assert stok["sisa_stok"]["kind"] == "quantity" and stok["sisa_stok"]["aggregation"] == "sum"
    assert uang["nilai"]["kind"] == "money"


@pytest.mark.parametrize("teks, diterima", [
    ("CAB02 punya sisa stok terbesar 715 unit.", True),
    ("Sisa stok per cabang berkisar 1 sampai 715 unit.", True),
    ("CAB02 punya sisa stok terbesar 999 unit.", False),          # angka yang tidak ada tetap ditolak
])
def test_penjelasan_yang_menyebut_nilai_stok_dari_hasil_diterima(teks, diterima):
    bukti = {}
    with source_scope({"db_engine": "clickhouse"}):
        _ringkasan_vanna_sdk_aman("Berapa total sisa stok part semua cabang pada periode terakhir?", teks, BARIS, 3,
                                  columns=KOLOM, sql=SQL, diagnostics=bukti, _evidence_only=True)
    assert (bukti["decision"] == "accepted") is diterima, bukti.get("reason")


def test_sum_kolom_tak_dikenal_dengan_alias_uang_tidak_dijadikan_kuantitas():
    # Kolom di luar MONEY_FIELDS bisa tetap uang (alias omzet/nilai); penyajian uang lama bergantung pada itu.
    with source_scope({"db_engine": "postgresql"}):
        m = result_column_metadata("SELECT SUM(jhakhir) AS omzet_total, SUM(nilai_x) AS nilai FROM t", ["omzet_total", "nilai"])
    assert all(v.get("kind") != "quantity" for v in m.values())

