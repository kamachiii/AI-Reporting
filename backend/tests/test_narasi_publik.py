"""Teks narasi untuk role tanpa hak SQL tidak memuat potongan SQL (nama tabel, kolom, rumus).

Kalimat uji disalin dari narasi AI nyata (pesan 14646 dan 14640) dan dari pola yang
tidak boleh ikut terpotong.
"""
import pytest

from app.routers.chat import _mask_sql_if_needed
from app.services.narasi_publik import CADANGAN, saring_narasi_respons, saring_teks_sql

KALIMAT_BOCOR = (
    "Total omzet penjualan unit tahun 2025 adalah Rp69.825.000.000 dari 350 unit, dihitung dari "
    "SUM(untt_penjualan.hjakhir) dengan filter transaksi valid (batal = false dan retur = false) "
    "pada tanggal penjualan 1 Januari-31 Desember 2025."
)


def test_klausa_bermuatan_kode_dipotong_angka_hasil_tetap():
    teks = saring_teks_sql(KALIMAT_BOCOR)
    assert teks == "Total omzet penjualan unit tahun 2025 adalah Rp69.825.000.000 dari 350 unit."
    for bocor in ("SUM(", "untt_penjualan", "hjakhir", "batal", "retur"):
        assert bocor not in teks


def test_kalimat_kedua_dengan_tabel_di_awal_dibuang_kalimat_pertama_tetap():
    teks = saring_teks_sql("Totalnya 350 unit pada tahun 2025. untt_penjualan menunjukkan angka itu.")
    assert teks == "Totalnya 350 unit pada tahun 2025."


def test_semua_kalimat_berkode_menjadi_teks_cadangan():
    assert saring_teks_sql("untt_penjualan.hjakhir dijumlahkan.") == CADANGAN


@pytest.mark.parametrize("teks", [
    "Jumlah work order tahun 2025: 13.313.",
    "Total omzet tahun 2025: Rp 69.825.000.000.",
    "Perbandingan penjualan: unit terjual: 1.032 pada 2023 vs 952 pada 2024 (turun 7,8%).",
    "Batas limit kuota tercapai pada 10.5 persen, lihat tabel.",
    "Rata-rata faktur tahun 2025: sekitar Rp 1.101.706,94.",
    "Penjualan naik dari 100 menjadi 120 unit (kenaikan 20%) pada bulan Juni 2025.",
])
def test_kalimat_biasa_tidak_berubah(teks):
    assert saring_teks_sql(teks) == teks


def test_bukan_string_atau_kosong_dikembalikan_apa_adanya():
    assert saring_teks_sql(None) is None and saring_teks_sql("") == "" and saring_teks_sql(5) == 5


def test_respons_menyaring_kunci_narasi_termasuk_tabs_dan_tidak_mengubah_lainnya():
    asli = {"ringkasan": KALIMAT_BOCOR, "rows": [[1]], "columns": ["a"],
            "tabs": [{"ringkasan": "Isi tab pakai batal = false.", "rows": [[2]]}]}
    hasil = saring_narasi_respons(asli)
    assert "untt_penjualan" not in hasil["ringkasan"] and hasil["rows"] == [[1]]
    assert "batal" not in hasil["tabs"][0]["ringkasan"] and hasil["tabs"][0]["rows"] == [[2]]
    assert "untt_penjualan" in asli["ringkasan"]  # input tidak dimutasi


def test_role_tanpa_hak_sql_disaring_admin_tidak():
    respons = {"ringkasan": KALIMAT_BOCOR, "sql": "SELECT 1", "tabs": [], "rows": [], "columns": []}
    user_biasa = {"role": "user"}
    user_admin = {"role": "admin"}
    publik = _mask_sql_if_needed(dict(respons), user_biasa)
    assert "untt_penjualan" not in publik["ringkasan"] and publik["sql"] != "SELECT 1"
    penuh = _mask_sql_if_needed(dict(respons), user_admin)
    assert penuh["ringkasan"] == KALIMAT_BOCOR and penuh["sql"] == "SELECT 1"


def test_singkatan_sd_tidak_dikira_kode_dan_kalimat_tidak_terpotong():
    teks = "Ringkasan sesuai cakupan laporan: Pembelian Unit [2024-01-01 s.d. sebelum 2024-02-01]: 0 unit mobil."
    assert saring_teks_sql(teks) == teks


def test_susunan_markdown_dipertahankan_dan_baris_berkode_dibuang():
    teks = ("Berikut hasilnya untuk 2025.\n\n"
            "| jumlah_unit | omzet |\n|---|---|\n| 5 | Rp 350 |\n\n"
            "- Sumber: `untt_penjualan`, filter batal = false.\n"
            "- Angka ini mencakup Januari sampai Maret saja.")
    hasil = saring_teks_sql(teks)
    assert hasil == ("Berikut hasilnya untuk 2025.\n\n"
                     "- Angka ini mencakup Januari sampai Maret saja.")


def test_tabel_markdown_tanpa_kode_dipertahankan():
    teks = "Hasil:\n| Bulan | Unit |\n|---|---|\n| Januari | 5 |\nCatatan dari untt_penjualan."
    assert saring_teks_sql(teks) == "Hasil:\n| Bulan | Unit |\n|---|---|\n| Januari | 5 |"


def test_klarifikasi_tanpa_tabel_tidak_diganti_cadangan_tabel():
    from app.services.narasi_publik import saring_narasi_respons
    respons = {'source': 'conversational', 'conversation_kind': 'clarification', 'rows': [], 'columns': [],
               'ringkasan': 'Laba dihitung dari SUM(untt_penjualan.hjakhir) atau total_laba_kotor?',
               'pending_clarification': {'missing_information': 'Dasar perhitungan laba unit yang dipakai'}}
    hasil = saring_narasi_respons(respons)['ringkasan']
    assert 'tabel' not in hasil.lower()
    assert 'Dasar perhitungan laba unit yang dipakai' in hasil
    assert 'untt_penjualan' not in hasil and 'SUM(' not in hasil


def test_klarifikasi_tanpa_informasi_kurang_memakai_cadangan_umum_bukan_tabel():
    from app.services.narasi_publik import saring_narasi_respons, CADANGAN_KLARIFIKASI
    respons = {'source': 'conversational', 'rows': [], 'ringkasan': 'Pakai total_laba_kotor atau total_laba_bersih?'}
    assert saring_narasi_respons(respons)['ringkasan'] == CADANGAN_KLARIFIKASI


def test_jawaban_bertabel_tetap_memakai_cadangan_tabel():
    from app.services.narasi_publik import saring_narasi_respons, CADANGAN
    respons = {'source': 'vanna', 'rows': [[1]], 'ringkasan': 'Dihitung dari SUM(untt_penjualan.hjakhir)'}
    assert saring_narasi_respons(respons)['ringkasan'] == CADANGAN
