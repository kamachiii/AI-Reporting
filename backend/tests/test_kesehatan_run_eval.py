"""Penilaian kesehatan run eval: kapan akurasi boleh dipercaya.

Angka diambil dari 9 run nyata (PROGRES 3fj): run bersih punya kegagalan generasi <= 13%,
run terkontaminasi gangguan provider >= 37% atau banyak kegagalan layanan AI.
"""
import pytest

from app.services.eval_runner import nilai_kesehatan_run

OK = {"status": "persis"}
TEKNIS = {"status": "gagal", "alasan": "Layanan AI gagal memproses permintaan."}
KUOTA = {"status": "gagal", "alasan": "Sisa anggaran estimasi USD belum cukup untuk mengamankan panggilan AI berikutnya."}
PILIH = {"status": "gagal", "alasan": "AI menjalankan query, tetapi belum memilih hasil utama untuk jawaban ini."}
GILIRAN = {"status": "gagal", "alasan": "Giliran awal gagal (VannaOutputError): Berapa jumlah unit?"}
SALAH = {"status": "pelanggaran", "alasan": "Vanna menghasilkan SQL yang ditolak verifier."}


def _run(**jumlah):
    detail = []
    for kasus, n in jumlah.items():
        detail += [{"persis": OK, "teknis": TEKNIS, "kuota": KUOTA, "pilih": PILIH,
                    "giliran": GILIRAN, "salah": SALAH}[kasus]] * n
    return detail


def test_run_bersih_sah():
    # Seperti A1: 3 'belum memilih', 4 verifier, 29 lulus dari 38.
    h = nilai_kesehatan_run(_run(persis=29, pilih=3, salah=6))
    assert h["status"] == "sah" and h["teknis"] == 0 and h["generasi"] == 3


def test_banyak_kegagalan_layanan_tidak_sah():
    # Seperti A3: 22 dari 38 gagal karena layanan AI.
    assert nilai_kesehatan_run(_run(persis=9, teknis=22, salah=7))["status"] == "tidak_sah"


def test_kuota_habis_dihitung_teknis():
    assert nilai_kesehatan_run(_run(kuota=38))["status"] == "tidak_sah"


def test_satu_kegagalan_teknis_hanya_perhatian():
    h = nilai_kesehatan_run(_run(persis=36, teknis=1, salah=1))
    assert h["status"] == "perhatian" and h["teknis"] == 1


def test_banyak_kegagalan_generasi_diragukan():
    # Seperti B3: 10 'belum memilih' + 5 'giliran awal gagal' dari 38, tanpa gangguan teknis.
    h = nilai_kesehatan_run(_run(persis=18, pilih=10, giliran=5, salah=5))
    assert h["status"] == "diragukan" and h["generasi"] == 15


def test_batas_generasi_run_bersih_c1_tetap_sah():
    # Seperti C1: 3 'belum memilih' + 2 'giliran awal' = 13%.
    assert nilai_kesehatan_run(_run(persis=30, pilih=3, giliran=2, salah=3))["status"] == "sah"


def test_kasus_lulus_tidak_dihitung_dan_daftar_kosong_sah():
    assert nilai_kesehatan_run(_run(persis=38))["status"] == "sah"
    assert nilai_kesehatan_run([])["status"] == "sah"


def test_teknis_didahulukan_atas_generasi():
    assert nilai_kesehatan_run(_run(persis=10, teknis=5, pilih=23))["status"] == "tidak_sah"


# --- run kecil: ambang berbasis jumlah kasus, bukan persentase ---------------------------------

@pytest.mark.parametrize("n,teknis_batas,generasi_batas", [
    (1, 2, 3), (5, 2, 3), (10, 2, 3), (15, 2, 3),   # lantai mutlak berlaku pada run kecil
    (20, 2, 4), (38, 4, 8), (50, 5, 10),            # run besar: persentase dibulatkan ke atas
])
def test_batas_jumlah_kasus_mengikuti_ukuran_run(n, teknis_batas, generasi_batas):
    h = nilai_kesehatan_run(_run(persis=n))
    assert (h["batas_teknis"], h["batas_generasi"]) == (teknis_batas, generasi_batas)


def test_run_38_kasus_setara_aturan_persentase_lama():
    # Aturan lama: teknis >= 10% (4 dari 38) dan generasi >= 20% (8 dari 38).
    assert nilai_kesehatan_run(_run(persis=34, teknis=4))["status"] == "tidak_sah"
    assert nilai_kesehatan_run(_run(persis=35, teknis=3))["status"] == "perhatian"
    assert nilai_kesehatan_run(_run(persis=30, pilih=8))["status"] == "diragukan"
    assert nilai_kesehatan_run(_run(persis=31, pilih=7))["status"] == "sah"


def test_run_5_kasus_dua_gagal_generasi_tidak_lagi_diragukan():
    # Kasus run #118: 3/5 lulus, 2 'belum memilih hasil utama' = hanya dua kejadian acak.
    assert nilai_kesehatan_run(_run(persis=3, pilih=2))["status"] == "sah"


def test_run_kecil_diragukan_bila_minimal_tiga_gagal_generasi():
    assert nilai_kesehatan_run(_run(persis=2, pilih=3))["status"] == "diragukan"
    assert nilai_kesehatan_run(_run(persis=1, pilih=2, giliran=2))["status"] == "diragukan"
    assert nilai_kesehatan_run(_run(persis=3, pilih=2))["status"] == "sah"


def test_run_kecil_satu_gagal_teknis_hanya_perhatian_dua_tidak_sah():
    assert nilai_kesehatan_run(_run(persis=4, teknis=1))["status"] == "perhatian"
    assert nilai_kesehatan_run(_run(persis=3, teknis=2))["status"] == "tidak_sah"


@pytest.mark.parametrize("n", [1, 2, 3, 5])
def test_semua_kasus_gagal_teknis_selalu_tidak_sah_berapa_pun_ukurannya(n):
    assert nilai_kesehatan_run(_run(teknis=n))["status"] == "tidak_sah"


def test_pembulatan_tanpa_galat_pecahan():
    # 10% dari 30 harus tepat 3 (bukan 4 akibat 0.1 * 30 = 3.0000000000000004).
    assert nilai_kesehatan_run(_run(persis=30))["batas_teknis"] == 3
    assert nilai_kesehatan_run(_run(persis=30))["batas_generasi"] == 6


# --- Review 3.20: latensi ---------------------------------------------------------------------------------------

def _waktu(kasus, detik):
    return {**kasus, "durasi_s": detik}


def test_run_lambat_diragukan_walau_semua_lulus(monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "chat_request_timeout_seconds", 300)
    detail = [_waktu(OK, 70)] * 12 + [_waktu(OK, 5)] * 38  # 12 dari 50 lambat (>= 60 detik), ambang 10
    h = nilai_kesehatan_run(detail)
    assert h["status"] == "diragukan" and h["penyebab"] == ["latensi"]
    assert h["lambat"] == 12 and h["batas_lambat"] == 10 and h["ambang_lambat_detik"] == 60
    assert h["median_durasi_s"] == 5


def test_beberapa_kasus_lambat_tidak_menggeser_status(monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "chat_request_timeout_seconds", 300)
    # Run lama terlambat yang tercatat (59 kasus, maksimum 37,6 detik) tetap sah; dua kasus lambat juga tidak cukup.
    assert nilai_kesehatan_run([_waktu(OK, 37.6)] + [_waktu(OK, 6)] * 58)["status"] == "sah"
    assert nilai_kesehatan_run([_waktu(OK, 90)] * 2 + [_waktu(OK, 6)] * 57)["status"] == "sah"


def test_lambat_menurunkan_perhatian_tetapi_tidak_menaikkan_tidak_sah(monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "chat_request_timeout_seconds", 300)
    perhatian = [_waktu(TEKNIS, 80)] + [_waktu(OK, 80)] * 3 + [_waktu(OK, 5)] * 16
    h = nilai_kesehatan_run(perhatian)
    assert h["status"] == "diragukan" and h["penyebab"] == ["teknis", "latensi"]
    tidak_sah = [_waktu(TEKNIS, 80)] * 10 + [_waktu(OK, 5)] * 10
    assert nilai_kesehatan_run(tidak_sah)["status"] == "tidak_sah"


def test_ambang_lambat_mengikuti_budget_chat(monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "chat_request_timeout_seconds", 120)
    detail = [_waktu(OK, 30)] * 3 + [_waktu(OK, 5)] * 7  # 30 detik = 25% dari budget 120
    h = nilai_kesehatan_run(detail)
    assert h["ambang_lambat_detik"] == 24 and h["status"] == "diragukan"


def test_kasus_tanpa_durasi_tidak_dihitung_lambat():
    h = nilai_kesehatan_run(_run(persis=10))
    assert h["lambat"] == 0 and h["median_durasi_s"] is None and h["status"] == "sah"
