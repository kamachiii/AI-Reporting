"""Kalimat jawaban deterministik yang natural dan hanya memuat data terverifikasi."""
import sys
from pathlib import Path

import pytest

from app.services.jawaban_natural import (
    kalimat_puncak, kalimat_rincian_bulanan, kalimat_satu_baris, kalimat_skalar,
    label_kolom, periode_kalimat)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "poc_vanna"))
from demo_config import (  # noqa: E402
    jawaban_agregat_satu_baris, jawaban_agregat_scalar, jawaban_rincian_bulanan)


# --- periode -------------------------------------------------------------------

@pytest.mark.parametrize("pertanyaan,harapan", [
    ("Berapa jumlah unit terjual tahun 2025?", "tahun 2025"),
    ("Berapa jumlah unit terjual pada Januari 2025?", "bulan Januari 2025"),
    ("Berapa total omzet penjualan unit bulan Desember 2024?", "bulan Desember 2024"),
    ("berapa omzet juni 2025", "bulan Juni 2025"),
    ("Bandingkan penjualan 2023 dengan 2024", None),
    ("Berapa unit terjual pada Januari 2025 dan Maret 2025?", None),
    ("Berapa unit terjual bulan ini?", None),
    ("Berapa jumlah unit terjual?", None),
    ("", None),
    (None, None),
])
def test_periode_dari_pertanyaan(pertanyaan, harapan):
    assert periode_kalimat(pertanyaan) == harapan


def test_periode_dari_spesifikasi_bila_lanjutan_tidak_menyebutnya():
    assert periode_kalimat("Dan berapa jumlah unitnya?", {"periods": ["2025"]}) == "tahun 2025"
    assert periode_kalimat("Dan berapa jumlah unitnya?", {"periods": ["2024", "2025"]}) is None
    assert periode_kalimat("Dan berapa jumlah unitnya?", {"periods": []}) is None


def test_teks_pertanyaan_didahulukan_atas_spesifikasi():
    assert periode_kalimat("Bagaimana dengan tahun 2024?", {"periods": ["2025"]}) == "tahun 2024"


# --- kalimat -------------------------------------------------------------------

def test_label_kolom():
    assert label_kolom("jumlah_unit") == "jumlah unit"
    assert label_kolom("Total_Omzet") == "total omzet"
    assert label_kolom("1bad") == "hasil" and label_kolom("") == "hasil" and label_kolom(None) == "hasil"


def test_kalimat_skalar_jumlah_dan_uang():
    assert kalimat_skalar("unit terjual", "350", False, "tahun 2025") == "Unit terjual tahun 2025: 350."
    assert kalimat_skalar("total omzet", "31.920.000.000", True, "bulan Desember 2024") == \
        "Total omzet bulan Desember 2024: Rp 31.920.000.000."
    assert kalimat_skalar("jumlah wo", "13.313", False, None) == "Jumlah wo: 13.313."


def test_kalimat_satu_baris():
    assert kalimat_satu_baris([("unit terjual", "350", False), ("total omzet", "69.825.000.000", True)],
                              "tahun 2025") == "Tahun 2025: unit terjual 350; total omzet Rp 69.825.000.000."
    assert kalimat_satu_baris([("unit terjual", "350", False)], None) == "Unit terjual 350."


def test_kalimat_puncak_dan_rincian_bulanan():
    assert kalimat_puncak("unit terjual", "160", "Desember") == "Unit terjual tertinggi pada Desember: 160."
    assert kalimat_rincian_bulanan(12, "tahun 2024", ["A."]) == "Rincian per bulan tahun 2024 (12 bulan). A."
    assert kalimat_rincian_bulanan(11, None, []) == "Rincian per bulan (11 bulan)."


def test_kalimat_tidak_memuat_angka_selain_nilai_hasil_dan_periode():
    teks = kalimat_skalar("total omzet", "69.825.000.000", True, "tahun 2025")
    import re
    angka = re.findall(r"\d+(?:\.\d{3})*", teks)
    assert angka == ["2025", "69.825.000.000"]


# --- mode natural pada pembuat kalimat -------------------------------------------

def _eksekusi(sql, kolom, nilai_teks, n_baris=1, cuplikan=None, baris=None):
    return [{"sql": sql, "kolom": kolom, "n_baris": n_baris, "nilai_agregat_teks": nilai_teks,
             "cuplikan": cuplikan or [], "baris": baris or []}]


def test_skalar_natural_menandai_uang_dan_jumlah_dari_sumber_kolom():
    verdict = [{"ok": True}]
    jumlah = jawaban_agregat_scalar(
        _eksekusi("SELECT COUNT(nomor) AS jumlah_unit FROM untt_penjualan", ["jumlah_unit"], "350"),
        verdict, True, natural=True, pertanyaan="Berapa jumlah unit terjual tahun 2025?")
    assert jumlah == "Jumlah unit tahun 2025: 350."
    omzet = jawaban_agregat_scalar(
        _eksekusi("SELECT COALESCE(SUM(hjakhir),0) AS total_omzet FROM untt_penjualan",
                  ["total_omzet"], "69825000000"),
        verdict, True, natural=True, pertanyaan="Berapa total omzet penjualan unit tahun 2025?")
    assert omzet == "Total omzet tahun 2025: Rp 69.825.000.000."


def test_skalar_bentuk_lama_tetap_bila_natural_mati():
    hasil = jawaban_agregat_scalar(
        _eksekusi("SELECT COUNT(nomor) AS jumlah_unit FROM untt_penjualan", ["jumlah_unit"], "350"),
        [{"ok": True}], True)
    assert hasil == "Hasil agregat: jumlah unit = 350."


def test_skalar_natural_tanpa_periode_tetap_wajar_dan_tidak_menebak():
    hasil = jawaban_agregat_scalar(
        _eksekusi("SELECT COUNT(nomor) AS jumlah_wo FROM srvt_wo", ["jumlah_wo"], "13313"),
        [{"ok": True}], True, natural=True, pertanyaan="Berapa jumlah WO sekarang?")
    assert hasil == "Jumlah WO: 13.313."


def test_satu_baris_natural():
    sql = ("SELECT COUNT(p.nomor) AS unit_terjual, SUM(p.hjakhir) AS total_omzet "
           "FROM untt_penjualan p")
    hasil = jawaban_agregat_satu_baris(
        _eksekusi(sql, ["unit_terjual", "total_omzet"], None,
                  cuplikan=[{"unit_terjual": 350, "total_omzet": 69825000000}]),
        [{"ok": True}], True, natural=True, pertanyaan="Unit dan omzet tahun 2025")
    assert hasil == "Tahun 2025: unit terjual 350; total omzet Rp 69.825.000.000."


def test_satu_baris_bentuk_lama_tetap_bila_natural_mati():
    sql = "SELECT COUNT(p.nomor) AS unit_terjual, SUM(p.hjakhir) AS total_omzet FROM untt_penjualan p"
    hasil = jawaban_agregat_satu_baris(
        _eksekusi(sql, ["unit_terjual", "total_omzet"], None,
                  cuplikan=[{"unit_terjual": 350, "total_omzet": 69825000000}]),
        [{"ok": True}], True)
    assert hasil.startswith("Hasil agregat: unit terjual = 350")


# --- singkatan, rata-rata, dan pembulatan tampilan ---------------------------------

def test_singkatan_dan_rata_rata_pada_label():
    assert label_kolom("jumlah_wo") == "jumlah WO"
    assert label_kolom("total_ppn") == "total PPN"
    assert label_kolom("rata_rata_faktur") == "rata-rata faktur"
    assert label_kolom("jumlah_pelanggan") == "jumlah pelanggan"


def test_rapikan_angka():
    from app.services.jawaban_natural import rapikan_angka
    assert rapikan_angka("350") == ("350", False)
    assert rapikan_angka("1.234,5") == ("1.234,5", False)
    assert rapikan_angka("1.234,56") == ("1.234,56", False)
    assert rapikan_angka("1.101.706,937734997744") == ("1.101.706,94", True)
    assert rapikan_angka("0,005") == ("0,01", True)
    assert rapikan_angka("-2.500,999") == ("-2.501,00", True)
    assert rapikan_angka("bukan angka,123") == ("bukan angka,123", False)


def test_rata_rata_berpecahan_panjang_dibulatkan_dengan_tanda_sekitar():
    teks = kalimat_skalar(label_kolom("rata_rata_faktur"), "1.101.706,937734997744", True, "tahun 2025")
    assert teks == "Rata-rata faktur tahun 2025: sekitar Rp 1.101.706,94."


def test_angka_bulat_tidak_pernah_diberi_tanda_sekitar():
    assert "sekitar" not in kalimat_skalar("jumlah unit", "350", False, "tahun 2025")
    assert "sekitar" not in kalimat_skalar("total omzet", "69.825.000.000", True, None)
