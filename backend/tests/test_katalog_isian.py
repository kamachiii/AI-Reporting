"""Isian tanya_katalog dilengkapi dari maksud teks (10 Des 2026, run #1176).

Model mengulang isian yang sama tujuh kali untuk "Bulan apa work order servis paling banyak pada tahun 2025?":
urut tanpa dimensi bulan, tanpa batas, tanpa awal periode. Yang sudah pasti dari kata-kata pengguna kini diisi
aplikasi, bukan diserahkan ke model.
"""
import pytest

from app.services.katalog_isian import lengkapi
from app.services.katalog_tanya import MAKS_DIMENSI, TanyaKatalogArgs, susun_sql
from app.services.vanna_context import request_context

from tests.test_katalog_tanya import _katalog

pytestmark = pytest.mark.contract


def _isi(tanya, **kw):
    args = TanyaKatalogArgs(dataset="penjualan_unit_valid", **kw)
    return lengkapi(args, request_context(tanya, tanya), MAKS_DIMENSI)


def test_bulan_apa_tertinggi_dilengkapi_dimensi_batas_dan_periode():
    # Isian persis seperti model di run #1176: urut tanpa dimensi, tanpa batas, hanya akhir periode.
    args, catatan = _isi("Bulan apa omzet penjualan unit tertinggi pada tahun 2025?",
                         metrik=["omzet"], urut="omzet", sampai="2026-01-01")
    assert args.dimensi == ["bulan"] and args.batas == 1 and args.menurun is True
    assert (args.dari, args.sampai) == ("2025-01-01", "2026-01-01")
    assert catatan
    sql = susun_sql(args, _katalog("postgresql"), "postgres")
    assert "GROUP BY" in sql and sql.rstrip().endswith("LIMIT 1") and "'2025-01-01'" in sql


def test_paling_sedikit_mengurutkan_naik_dan_mengisi_urut():
    args, _ = _isi("Bulan apa penjualan unit paling sedikit pada tahun 2024?", metrik=["jumlah_unit"])
    assert (args.dimensi, args.urut, args.menurun, args.batas) == (["bulan"], "jumlah_unit", False, 1)


def test_tahun_berapa_atas_rentang_mengganti_batas_model():
    args, catatan = _isi("Tahun berapa omzet penjualan unit tertinggi antara 2019 sampai 2025?",
                         metrik=["omzet"], dimensi=["tahun"], urut="omzet", batas=7)
    assert (args.batas, args.dari, args.sampai) == (1, "2019-01-01", "2026-01-01")
    assert "batas 7 -> 1" in catatan


def test_jumlah_eksplisit_dan_isian_model_yang_sudah_ada_dihormati():
    args, _ = _isi("Tampilkan 3 bulan dengan omzet tertinggi tahun 2025", metrik=["omzet"], dimensi=["bulan"],
                   dari="2025-03-01", sampai="2025-07-01")
    assert args.batas == 3 and (args.dari, args.sampai) == ("2025-03-01", "2025-07-01")


@pytest.mark.parametrize("tanya", [
    "Berapa omzet penjualan unit sejak 2020?",         # batas terbuka, bukan satu tahun penuh
    "Berapa omzet penjualan unit Juni 2025?",          # bulan: bentuknya bukan setahun
    "Bandingkan omzet penjualan unit 2024 dan 2025",   # perbandingan dua tahun
    "Berapa omzet penjualan unit?",
])
def test_periode_yang_tidak_tunggal_tidak_diisi(tanya):
    args, _ = _isi(tanya, metrik=["omzet"])
    assert (args.dari, args.sampai) == (None, None)


def test_bukan_ranking_tidak_menyentuh_batas_dan_dimensi():
    args, catatan = _isi("Berapa omzet penjualan unit per bulan tahun 2025?", metrik=["omzet"], dimensi=["bulan"])
    assert args.batas is None and args.urut is None and args.dimensi == ["bulan"]
    assert catatan == ["dari 2025-01-01", "sampai 2026-01-01"]


def test_tanpa_konteks_isian_tidak_berubah():
    args = TanyaKatalogArgs(dataset="penjualan_unit_valid", metrik=["omzet"])
    assert lengkapi(args, None, MAKS_DIMENSI) == (args, [])


def test_per_tahun_dilengkapi_dimensi_tahun_dan_rentang():
    # Run #1191 kasus 79: model mengirim urut tanpa dimensi empat kali untuk "per tahun".
    args, catatan = _isi("Tampilkan omzet penjualan unit per tahun dari 2021 sampai 2025",
                         metrik=["omzet"], urut="omzet")
    assert args.dimensi == ["tahun"] and args.batas is None
    assert (args.dari, args.sampai) == ("2021-01-01", "2026-01-01")
    assert "dimensi +tahun" in catatan
    sql = susun_sql(args, _katalog("postgresql"), "postgres")
    assert "GROUP BY" in sql


def test_urut_kolom_waktu_pada_ranking_diganti_metrik():
    # Run #1210 kasus 81: panggilan kedua model mengurutkan menurut bulan.
    args, catatan = _isi("Bulan apa penjualan unit paling sedikit pada tahun 2024?", metrik=["jumlah_unit"],
                         dimensi=["bulan"], urut="bulan", batas=1)
    assert (args.urut, args.menurun) == ("jumlah_unit", False)
    assert "urut bulan -> jumlah_unit" in catatan


def test_filter_tahun_menjadi_periode():
    # Run #1210 kasus 27: model mengisi filter tahun = 2025, penyusun hanya menerima filter dimensi dataset.
    args, catatan = _isi("Bulan apa omzet penjualan unit tertinggi pada tahun 2025?", metrik=["omzet"],
                         filter=[{"dimensi": "tahun", "nilai": [2025]}])
    assert args.filter == [] and (args.dari, args.sampai) == ("2025-01-01", "2026-01-01")
    assert args.dimensi == ["bulan"] and args.batas == 1
    assert "'2025-01-01'" in susun_sql(args, _katalog("postgresql"), "postgres")


def test_filter_tahun_tidak_berurutan_menjadi_periode_banding():
    args, _ = _isi("Bandingkan omzet penjualan unit 2021 dan 2023", metrik=["omzet"],
                   filter=[{"dimensi": "tahun", "nilai": [2021, 2023]}])
    assert args.filter == [] and [(p.dari, p.sampai) for p in args.periode] == [
        ("2021-01-01", "2022-01-01"), ("2023-01-01", "2024-01-01")]


@pytest.mark.parametrize("tanya, periode", [
    ("Bandingkan omzet penjualan unit Januari 2024 dengan Januari 2025",
     [("2024-01-01", "2024-02-01"), ("2025-01-01", "2025-02-01")]),
    ("Bandingkan omzet Maret dan Juni 2025", [("2025-03-01", "2025-04-01"), ("2025-06-01", "2025-07-01")]),
    ("Bandingkan omzet 2021 vs 2023", [("2021-01-01", "2022-01-01"), ("2023-01-01", "2024-01-01")]),
])
def test_periode_banding_dibaca_dari_teks_menggantikan_rentang_model(tanya, periode):
    # Asap #1233 kasus 84: model mengisi satu rentang Januari 2024 - Februari 2025 (13 bulan).
    args, catatan = _isi(tanya, metrik=["omzet"], dari="2024-01-01", sampai="2025-02-01")
    assert [(p.dari, p.sampai) for p in args.periode] == periode and (args.dari, args.sampai) == (None, None)
    sql = susun_sql(args, _katalog("postgresql"), "postgres")
    assert " OR " in sql and "GROUP BY" in sql


@pytest.mark.parametrize("tanya", [
    "Bandingkan jumlah work order servis tahun 2024 dengan 2025",   # bersebelahan: satu rentang
    "Omzet dari Januari 2024 sampai Maret 2025",                     # rentang, bukan perbandingan
    "Bandingkan Januari dengan Februari",                            # tanpa tahun
])
def test_bukan_periode_banding(tanya):
    args, _ = _isi(tanya, metrik=["omzet"])
    assert args.periode == []



@pytest.mark.parametrize("tanya, kolom", [
    ("Berapa jumlah work order servis yang dibatalkan tahun 2025?", "batal"),
    ("Kalau yang dibatalkan berapa?", "batal"),
    ("Berapa unit yang diretur tahun 2024?", "retur"),
    ("Berapa omzet penjualan unit tanpa yang batal tahun 2025?", None),
    ("Omzet selain transaksi yang diretur tahun 2025", None),
    ("Berapa omzet penjualan unit tahun 2025?", None),
])
def test_pertanyaan_tentang_baris_yang_dibuang(tanya, kolom):
    from app.services.katalog_isian import baris_dibuang_diminta
    ds = _katalog("postgresql")["penjualan_unit_valid"]
    assert baris_dibuang_diminta(request_context(tanya, tanya), ds) == kolom


def test_tanya_katalog_menghitung_yang_dibatalkan_dengan_kebalikan_syarat():
    # Asap #1233: dulu populasi sah dihitung diam-diam; lalu ditolak ke run_sql; kini kebalikan dibaca dari teks.
    from app.services.katalog_tanya import ke_run_sql

    class Panggilan:
        name, arguments = "tanya_katalog", {"dataset": "penjualan_unit_valid", "metrik": ["jumlah_unit"]}

        def model_copy(self, update):
            return type("P", (), update)()

    tanya = "Berapa jumlah unit yang dibatalkan tahun 2025?"
    catatan: list = []
    baru, alasan = ke_run_sql(Panggilan(), _katalog("postgresql"), "postgres", request_context(tanya, tanya), catatan)
    assert alasan is None and "kebalikan batal" in catatan
    sql = baru.arguments["sql"]
    assert "COALESCE(batal, FALSE) = TRUE" in sql and "retur" not in sql and "jumlah_unit_batal" in sql
