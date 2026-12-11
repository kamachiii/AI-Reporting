"""Jawaban disusun aplikasi dari hasil tanya_katalog (10 Des 2026, run #1191).

Hasil pertama ranking sudah benar, tetapi model dipanggil lagi lalu berkeliaran. Jawaban dari isian menutup giliran
di hasil yang benar; bentuk di luar cakupan mengembalikan None supaya jalur lama berlaku.
"""
import pytest

from app.services import jawaban_katalog as jk
from app.services.katalog_tanya import TanyaKatalogArgs, susun_sql

from tests.test_katalog_tanya import _katalog

pytestmark = pytest.mark.contract


def _siapkan(**kw):
    katalog = _katalog("postgresql")
    for m in katalog["penjualan_unit_valid"]["metrik"]:
        m.setdefault("satuan", {"omzet": "rupiah", "jumlah_unit": "unit"}.get(m["kode"]))
    args = TanyaKatalogArgs(dataset="penjualan_unit_valid", **kw)
    sql = susun_sql(args, katalog, "postgres")
    timing: dict = {}
    jk.catat(timing, sql, args, katalog)
    return timing, sql


def _hasil(sql, baris):
    return {"sql": sql, "kolom": list(baris[0]), "n_baris": len(baris), "baris": baris, "meta": False}


def test_ranking_satu_bulan():
    timing, sql = _siapkan(metrik=["omzet"], dimensi=["bulan"], urut="omzet", batas=1,
                           dari="2025-01-01", sampai="2026-01-01")
    teks = jk.dari_hasil(timing, _hasil(sql, [{"tahun": 2025, "bulan": 3, "omzet": "1234567.00"}]))
    assert teks == "Bulan dengan omzet tertinggi pada tahun 2025 adalah Maret 2025: omzet Rp 1.234.567."


def test_ranking_terendah_dan_beberapa_baris():
    timing, sql = _siapkan(metrik=["jumlah_unit"], dimensi=["bulan"], urut="jumlah_unit", batas=2, menurun=False,
                           dari="2024-01-01", sampai="2025-01-01")
    teks = jk.dari_hasil(timing, _hasil(sql, [{"tahun": 2024, "bulan": 2, "jumlah_unit": 10},
                                              {"tahun": 2024, "bulan": 7, "jumlah_unit": 12}]))
    assert teks == ("2 bulan dengan jumlah unit terendah pada tahun 2024:\n"
                    "1. Februari 2024: jumlah unit 10 unit\n2. Juli 2024: jumlah unit 12 unit")


def test_ranking_tahun_atas_rentang():
    timing, sql = _siapkan(metrik=["omzet"], dimensi=["tahun"], urut="omzet", batas=1,
                           dari="2019-01-01", sampai="2026-01-01")
    teks = jk.dari_hasil(timing, _hasil(sql, [{"tahun": 2023, "omzet": 5}]))
    assert teks == "Tahun dengan omzet tertinggi pada tahun 2019–2025 adalah 2023: omzet Rp 5."


def test_rekap_diurutkan_menurut_metrik():
    timing, sql = _siapkan(metrik=["omzet"], dimensi=["tahun"], urut="omzet")
    teks = jk.dari_hasil(timing, _hasil(sql, [{"tahun": 2022, "omzet": 20}, {"tahun": 2021, "omzet": 10}]))
    assert teks == "Omzet per tahun, diurutkan dari omzet tertinggi:\n- 2022: omzet Rp 20\n- 2021: omzet Rp 10"


def test_rekap_per_tahun():
    timing, sql = _siapkan(metrik=["omzet", "jumlah_unit"], dimensi=["tahun"], dari="2021-01-01", sampai="2023-01-01")
    teks = jk.dari_hasil(timing, _hasil(sql, [{"tahun": 2021, "omzet": 10, "jumlah_unit": 1},
                                              {"tahun": 2022, "omzet": 20, "jumlah_unit": 2}]))
    assert teks == ("Omzet dan jumlah unit per tahun pada tahun 2021–2022:\n"
                    "- 2021: omzet Rp 10, jumlah unit 1 unit\n- 2022: omzet Rp 20, jumlah unit 2 unit")


@pytest.mark.parametrize("kw, baris", [
    ({"metrik": ["omzet"]}, [{"omzet": 10}]),                                          # tanpa dimensi: jalur lama
    ({"metrik": ["omzet"], "dimensi": ["kode_salesman"]}, [{"kode_salesman": "S1", "omzet": 1}]),  # kode, bukan nama
    ({"metrik": ["omzet"], "dimensi": ["tahun"], "batas": 2}, [{"tahun": 2024, "omzet": 1}]),  # batas tanpa urut
])
def test_bentuk_di_luar_cakupan_tidak_dijawab(kw, baris):
    timing, sql = _siapkan(**kw)
    assert jk.dari_hasil(timing, _hasil(sql, baris)) is None


def test_hasil_bukan_dari_tanya_katalog_atau_tidak_lengkap():
    timing, sql = _siapkan(metrik=["omzet"], dimensi=["tahun"])
    baris = [{"tahun": 2024, "omzet": 1}]
    assert jk.dari_hasil(timing, _hasil(sql + " LIMIT 5", baris)) is None    # SQL lain
    assert jk.dari_hasil({}, _hasil(sql, baris)) is None
    terpotong = {**_hasil(sql, baris), "n_baris": 40, "baris": None, "cuplikan": baris}
    assert jk.dari_hasil(timing, terpotong) is None                          # tidak semua baris tersedia
    assert jk.dari_hasil(timing, _hasil(sql, [{"tahun": 2024, "omzet": None}])) is None
    assert jk.dari_hasil(timing, _hasil(sql, [{"tahun": 2024, "omzet": 1, "lain": 2}])) is None


def test_batas_tampilan_verifier_dikenali_bila_hasil_tidak_terpotong():
    # Verifier menambah LIMIT 500 pada SQL tanpa batas; SQL itulah yang direkam sebagai hasil.
    timing, sql = _siapkan(metrik=["omzet"], dimensi=["tahun"], dari="2021-01-01", sampai="2023-01-01")
    baris = [{"tahun": 2021, "omzet": 10}, {"tahun": 2022, "omzet": 20}]
    assert jk.dari_hasil(timing, _hasil(sql + " LIMIT 500", baris)).startswith("Omzet per tahun")
    assert jk.dari_hasil(timing, _hasil(sql + " LIMIT 2", baris)) is None    # bukan batas tampilan verifier
    timing, sql = _siapkan(metrik=["omzet"], dimensi=["tahun"], urut="omzet", batas=1)
    assert jk.dari_hasil(timing, _hasil(sql + " LIMIT 500", baris[:1])) is None  # batas isian sudah ada di SQL



def test_perbandingan_bulan_beda_tahun_berlabel_bulan():
    timing, sql = _siapkan(metrik=["omzet"], periode=[{"dari": "2024-01-01", "sampai": "2024-02-01"},
                                                      {"dari": "2025-01-01", "sampai": "2025-02-01"}])
    teks = jk.dari_hasil(timing, _hasil(sql, [{"tahun": 2024, "omzet": 10}, {"tahun": 2025, "omzet": 12}]))
    assert teks == "Perbandingan omzet:\n- Januari 2024: omzet Rp 10\n- Januari 2025: omzet Rp 12"



def test_kebalikan_syarat_diberi_label_yang_dibatalkan():
    timing, sql = _siapkan(metrik=["jumlah_unit"], kebalikan=["batal"], dimensi=["bulan"], urut="jumlah_unit",
                           batas=1, dari="2025-01-01", sampai="2026-01-01")
    teks = jk.dari_hasil(timing, _hasil(sql, [{"tahun": 2025, "bulan": 4, "jumlah_unit_batal": 3}]))
    assert teks == ("Bulan dengan jumlah unit yang dibatalkan tertinggi pada tahun 2025 adalah April 2025: "
                    "jumlah unit yang dibatalkan 3 unit.")


def test_jalur_jawaban_untuk_audit_admin():
    timing, sql = _siapkan(metrik=["omzet"], dimensi=["tahun"])
    st = {k: v for k, v in timing.items() if not k.startswith("_")}  # yang tersimpan di audit
    assert jk.jalur_jawaban(sql + " LIMIT 500", st) == "katalog"
    assert jk.jalur_jawaban("SELECT COUNT(*) FROM untt_penjualan", st) == "di_luar_katalog"
    assert jk.jalur_jawaban(sql + "\n\nSELECT 1", st) == "di_luar_katalog"
    assert jk.jalur_jawaban("", st) is None and jk.jalur_jawaban("SELECT 1", {}) == "di_luar_katalog"


def test_sidik_katalog_lolos_penyaring_audit():
    from app.services.vanna_audit import _waktu_tahap_audit_aman
    timing, sql = _siapkan(metrik=["omzet"], dimensi=["tahun"])
    timing["tanya_katalog"] = 1
    st = _waktu_tahap_audit_aman({"durasi_tahap": timing})
    assert jk.jalur_jawaban(sql + " LIMIT 500", st) == "katalog"
    assert "_hasil_tanya_katalog" not in st
