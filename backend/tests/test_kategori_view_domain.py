"""Tes klasifikasi pemecahan kategori view/* (tanpa database)."""
from app.services.kategori_view_domain import domain, jalur_baru


def test_awalan_modul_menentukan_domain():
    assert domain("srv_pembayaranuangmuka") == "service"
    assert domain("untt_penjualan") == "unit"
    assert domain("acctm_interfacejournal") == "keuangan"
    assert domain("vw_laporanmutasistock") == "stok"


def test_kata_kunci_dipakai_bila_awalan_tidak_jelas():
    assert domain("cari_daftarumurpiutangsemuajenis") == "keuangan"
    assert domain("vw_errorloghpmdrive") == "sistem"
    assert domain("Buyer") == "umum"


def test_jalur_baru_menambahkan_domain_dan_subjek():
    assert jalur_baru("view/cari", "cari_daftarumurpiutangsemuajenis") == \
        "view/cari/keuangan/piutang"
    assert jalur_baru("view/cetak", "srv_vw_cetak_batalanorderasuransipurnajual") == \
        "view/cetak/service/asuransi-klaim"
    assert jalur_baru("view/cari", "untt_penjualanfakturpajakasuransi") == \
        "view/cari/unit/penjualan"


def test_objek_tanpa_ciri_masuk_umum_lain():
    # Subjek umum dipakai bila ada penanda; sisanya masuk "lain".
    assert jalur_baru("view/helper", "Buyer") == "view/helper/umum/lain"
    assert jalur_baru("view/layar", "vw_errorloghpmdrive") == "view/layar/sistem"