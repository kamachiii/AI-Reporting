"""Tes langsung dua pengaman katalog runtime yang sebelumnya hanya teruji lewat `muat_katalog_runtime`.

- `_batasi_ke_role`: dataset yang memakai tabel/kolom di luar izin role ditolak utuh; kolom yang tidak dipakai
  definisi hanya dibuang dari proyeksi. Kebocoran di sini berarti role melihat kolom yang tidak diizinkan.
- `periksa_kontradiksi_dataset`: syarat yang memilih baris yang sudah dibuang filter wajib dataset (hasil pasti 0)
  ditolak; syarat lain tidak.
"""
import pytest
import sqlglot

from app.services import katalog_definisi as kd
from app.services import katalog_runtime as kr

pytestmark = pytest.mark.contract

SKEMA = {
    "untt_penjualan": {"columns": [{"name": n} for n in
                                   ("nomor", "tanggal", "hjakhir", "batal", "retur", "kode_salesman", "hjpokok")]},
    "untm_salesman": {"columns": [{"name": "kode"}, {"name": "nama"}]},
}
FILTER_FLAG = [{"kolom": "batal", "operator": "bukan_benar"}, {"kolom": "retur", "operator": "bukan_benar"}]


def _definisi(sumber="untt_penjualan p", filter_wajib=None, dimensi=None, kolom_tanggal="tanggal"):
    data = {"kode": "penjualan_unit_valid", "nama": "Penjualan unit valid", "grain": "satu unit terjual",
            "sumber_sql_from": sumber, "kolom_tanggal": kolom_tanggal,
            "filter_wajib": FILTER_FLAG if filter_wajib is None else filter_wajib, "dimensi": dimensi or []}
    return kd.periksa_dataset(data, kr.katalog_dari_skema(SKEMA), "postgres")


def _terlihat(**tabel):
    return {t: set(k) for t, k in tabel.items()}


SEMUA_PENJUALAN = ("nomor", "tanggal", "hjakhir", "batal", "retur", "kode_salesman", "hjpokok")


# --- _batasi_ke_role ---------------------------------------------------------------------------------------

def test_role_melihat_semua_kolom_proyeksi_utuh():
    hasil = kr._batasi_ke_role(_definisi(), _terlihat(untt_penjualan=SEMUA_PENJUALAN), "postgres")
    assert {k["nama"] for k in hasil["_kolom"]} == set(SEMUA_PENJUALAN)


def test_kolom_tidak_dipakai_definisi_dibuang_dari_proyeksi():
    terlihat = _terlihat(untt_penjualan=[k for k in SEMUA_PENJUALAN if k != "hjpokok"])
    hasil = kr._batasi_ke_role(_definisi(), terlihat, "postgres")
    assert "hjpokok" not in {k["nama"] for k in hasil["_kolom"]}
    # Definisi asli tidak diubah di tempat (dipakai ulang untuk role lain).
    assert "hjpokok" in {k["nama"] for k in _definisi()["_kolom"]}


def test_tabel_sumber_di_luar_izin_role_ditolak():
    with pytest.raises(kd.DefinisiTidakValid, match="di luar izin role"):
        kr._batasi_ke_role(_definisi(), _terlihat(untm_salesman=("kode", "nama")), "postgres")


@pytest.mark.parametrize("kolom_hilang", ["batal", "retur", "tanggal"])
def test_kolom_filter_atau_tanggal_di_luar_izin_ditolak_utuh(kolom_hilang):
    terlihat = _terlihat(untt_penjualan=[k for k in SEMUA_PENJUALAN if k != kolom_hilang])
    with pytest.raises(kd.DefinisiTidakValid, match=kolom_hilang):
        kr._batasi_ke_role(_definisi(), terlihat, "postgres")


def test_kolom_dimensi_di_luar_izin_ditolak_utuh():
    definisi = _definisi(dimensi=[{"kolom": "kode_salesman", "label": "Salesman"}])
    terlihat = _terlihat(untt_penjualan=[k for k in SEMUA_PENJUALAN if k != "kode_salesman"])
    with pytest.raises(kd.DefinisiTidakValid, match="kode_salesman"):
        kr._batasi_ke_role(definisi, terlihat, "postgres")


def test_kolom_join_di_luar_izin_ditolak_walau_tidak_diproyeksikan():
    definisi = _definisi(sumber="untt_penjualan p JOIN untm_salesman s ON s.kode = p.kode_salesman")
    terlihat = _terlihat(untt_penjualan=[k for k in SEMUA_PENJUALAN if k != "kode_salesman"],
                         untm_salesman=("kode", "nama"))
    with pytest.raises(kd.DefinisiTidakValid, match="JOIN"):
        kr._batasi_ke_role(definisi, terlihat, "postgres")


# --- periksa_kontradiksi_dataset ---------------------------------------------------------------------------

KATALOG = {"penjualan_unit_valid": {
    "filter_wajib": FILTER_FLAG + [{"kolom": "tanggal", "operator": "is_not_null"}],
    "kolom_fisik": {"batal": "batal", "retur": "retur"}, "tabel_sumber": ["untt_penjualan"],
}}


def _periksa(sql):
    return kr.periksa_kontradiksi_dataset(sqlglot.parse_one(sql, read="postgres"), KATALOG, "postgres")


@pytest.mark.parametrize("sql", [
    "SELECT COUNT(*) FROM penjualan_unit_valid d WHERE d.retur = TRUE",
    "SELECT COUNT(*) FROM penjualan_unit_valid d WHERE d.tanggal >= '2025-01-01' AND d.batal IS TRUE",
    "SELECT COUNT(*) FROM penjualan_unit_valid WHERE batal",
])
def test_memilih_baris_flag_dari_dataset_ditolak_dengan_arahan_tabel_fisik(sql):
    alasan = _periksa(sql)
    assert alasan and "penjualan_unit_valid" in alasan and "untt_penjualan" in alasan and "= TRUE" in alasan


@pytest.mark.parametrize("sql", [
    "SELECT COUNT(*) FROM penjualan_unit_valid d WHERE d.batal = FALSE",
    "SELECT COUNT(*) FROM penjualan_unit_valid d WHERE d.retur IS NOT TRUE",
    # Filter non-flag (is_not_null) bukan penanda baris tidak valid.
    "SELECT COUNT(*) FROM penjualan_unit_valid d WHERE d.tanggal IS NULL",
    # Nama berkualifikasi skema atau ber-quote adalah objek fisik, bukan dataset.
    "SELECT COUNT(*) FROM public.penjualan_unit_valid d WHERE d.batal = TRUE",
    'SELECT COUNT(*) FROM "penjualan_unit_valid" d WHERE d.batal = TRUE',
    # Tabel fisik sumber boleh memilih baris batal.
    "SELECT COUNT(*) FROM untt_penjualan p WHERE p.batal = TRUE",
])
def test_syarat_yang_tidak_bertentangan_tidak_ditolak(sql):
    assert _periksa(sql) is None
