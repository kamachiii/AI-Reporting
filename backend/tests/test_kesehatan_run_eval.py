"""Penilaian kesehatan run eval: kapan akurasi boleh dipercaya.

Angka diambil dari 9 run nyata (PROGRES 3fj): run bersih punya kegagalan generasi <= 13%,
run terkontaminasi gangguan provider >= 37% atau banyak kegagalan layanan AI.
"""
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
