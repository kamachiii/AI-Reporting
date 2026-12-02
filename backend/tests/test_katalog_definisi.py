"""Kontrak validasi katalog data (fase 3): hanya definisi terstruktur yang aman yang lolos.

Definisi ini kelak menjadi SQL yang dijalankan di tenant (fase 4), jadi penolakan di sini
adalah lapis pertama: tanpa subquery/fungsi bebas/WHERE di sumber, kolom harus ada di katalog,
metrik wajib agregat dan sifat aditifnya jujur. Verifier keamanan tetap lapis berikutnya.
"""
import pytest

from app.services import katalog_definisi as kd
from app.services.katalog_definisi import DefinisiTidakValid

pytestmark = pytest.mark.contract

KATALOG = {
    "untt_penjualan": {"nama": "untt_penjualan", "tipe": "tabel",
                       "kolom": ["nomor", "tanggal", "hjakhir", "batal", "retur", "kode_salesman"]},
    "untm_salesman": {"nama": "untm_salesman", "tipe": "tabel", "kolom": ["kode", "nama", "batal"]},
    "vw_detailprofit": {"nama": "vw_detailprofit", "tipe": "view", "kolom": ["thn", "labaunit"]},
}


def _dataset(**ubah):
    data = {"kode": "penjualan_unit_valid", "nama": "Penjualan unit valid", "grain": "satu unit terjual",
            "sumber_sql_from": "untt_penjualan p", "filter_wajib": [], "kolom_tanggal": "tanggal",
            "dimensi": []}
    data.update(ubah)
    return kd.periksa_dataset(data, KATALOG, "postgres")


@pytest.mark.parametrize("sumber", [
    "untt_penjualan p WHERE p.batal = false",
    "(SELECT * FROM untt_penjualan) x",
    "untt_penjualan p; DROP TABLE untt_penjualan",
    "untt_penjualan p -- komentar",
    "untt_penjualan p RIGHT JOIN untm_salesman s ON s.kode = p.kode_salesman",
    "untt_penjualan p CROSS JOIN untm_salesman s",
    "untt_penjualan p JOIN untm_salesman s ON lower(s.kode) = p.kode_salesman",
    "untt_penjualan p JOIN untm_salesman s ON s.kode > p.kode_salesman",
    "untt_penjualan p JOIN untm_salesman s USING (kode)",
    "untt_penjualan p JOIN untm_salesman s",
    "tabel_tidak_ada t",
    "untt_penjualan p JOIN untm_salesman p ON p.kode = p.nomor",
    "untt_penjualan p JOIN untm_salesman s ON s.kode = p.kolom_hantu",
    "untt_penjualan p GROUP BY p.nomor",
    "untt_penjualan p UNION SELECT 1",
    "",
])
def test_sumber_dataset_berbahaya_atau_tidak_dikenal_ditolak(sumber):
    with pytest.raises(DefinisiTidakValid):
        kd.periksa_sumber(sumber, KATALOG, "postgres")


def test_sumber_join_sah_dan_awalan_from_diterima():
    hasil = kd.periksa_sumber(
        "FROM untt_penjualan p LEFT JOIN untm_salesman s ON s.kode = p.kode_salesman AND s.batal = FALSE",
        KATALOG, "postgres")
    assert [t["alias"] for t in hasil["tabel"]] == ["p", "s"]
    assert not hasil["sql"].lower().startswith("from")


def test_kolom_dataset_unik_dan_bentrok_diberi_awalan_alias():
    hasil = kd.periksa_sumber("untt_penjualan p JOIN untm_salesman s ON s.kode = p.kode_salesman",
                              KATALOG, "postgres")
    nama = [k["nama"] for k in kd.kolom_dataset(hasil)]
    assert len(nama) == len(set(nama))
    assert "batal" in nama and "s_batal" in nama and "kode" in nama


def test_kode_dataset_tidak_boleh_sama_dengan_tabel_dan_harus_identifier():
    with pytest.raises(DefinisiTidakValid):
        _dataset(kode="untt_penjualan")
    for kode in ("Penjualan", "1abc", "a", "pen-jualan", "x" * 61):
        with pytest.raises(DefinisiTidakValid):
            _dataset(kode=kode)


def test_filter_wajib_bukan_benar_mempertahankan_null():
    d = _dataset(filter_wajib=[{"kolom": "batal", "operator": "bukan_benar"},
                               {"kolom": "kode_salesman", "operator": "in", "nilai": ["S1", "S2"]}])
    sql = kd.susun_sql_dataset(d, "postgres")
    assert "COALESCE(ds.batal, FALSE) = FALSE" in sql
    assert "ds.kode_salesman IN ('S1', 'S2')" in sql
    tsql = kd.susun_sql_dataset(
        kd.periksa_dataset({**_dataset(), "filter_wajib": [{"kolom": "batal", "operator": "bukan_benar"}]},
                           KATALOG, "tsql"), "tsql")
    assert "COALESCE(ds.batal, 0) = 0" in tsql


@pytest.mark.parametrize("f", [
    {"kolom": "hantu", "operator": "="  , "nilai": 1},
    {"kolom": "batal", "operator": "like", "nilai": "x"},
    {"kolom": "batal", "operator": "=", "nilai": None},
    {"kolom": "batal", "operator": "in", "nilai": []},
    {"kolom": "batal", "operator": "in", "nilai": [None]},
    {"kolom": "batal", "operator": "=", "nilai": {"x": 1}},
    {"kolom": "batal", "operator": "=", "nilai": "x" * 201},
])
def test_filter_tidak_sah_ditolak(f):
    with pytest.raises(DefinisiTidakValid):
        _dataset(filter_wajib=[f])


def test_nilai_filter_teks_di_quote_bukan_disisipkan():
    d = _dataset(filter_wajib=[{"kolom": "kode_salesman", "operator": "=", "nilai": "x' OR '1'='1"}])
    sql = kd.susun_sql_dataset(d, "postgres")
    assert "'x'' OR ''1''=''1'" in sql


def test_kolom_tanggal_dan_dimensi_harus_kolom_dataset():
    with pytest.raises(DefinisiTidakValid):
        _dataset(kolom_tanggal="tgl_hantu")
    with pytest.raises(DefinisiTidakValid):
        _dataset(dimensi=[{"kolom": "nomor"}, {"kolom": "NOMOR"}])
    d = _dataset(kolom_tanggal="TANGGAL", dimensi=[{"kolom": "kode_salesman", "label": "Salesman"}])
    assert d["kolom_tanggal"] == "tanggal" and d["dimensi"][0]["label"] == "Salesman"


def _metrik(ekspresi, aditif=True, **ubah):
    kolom = _dataset()["_kolom"]
    data = {"kode": "omzet", "nama": "Omzet", "satuan": "rupiah", "aditif": aditif, "ekspresi": ekspresi}
    data.update(ubah)
    return kd.periksa_metrik(data, kolom, "postgres")


@pytest.mark.parametrize("ekspresi", [
    "hjakhir",
    "SUM(hjakhir) OVER ()",
    "SUM((SELECT 1))",
    "pg_sleep(5) + SUM(hjakhir)",
    "SUM(hjakhir) AS omzet",
    "SUM(kolom_hantu)",
    "SUM(x.hjakhir)",
    "SUM(SUM(hjakhir))",
    "SUM(hjakhir); DELETE FROM untt_penjualan",
    "SUM(hjakhir) -- x",
    "SUM(hjakhir), COUNT(*)",
])
def test_ekspresi_metrik_tidak_sah_ditolak(ekspresi):
    with pytest.raises(DefinisiTidakValid):
        _metrik(ekspresi, aditif=False)


@pytest.mark.parametrize("ekspresi", [
    "AVG(hjakhir)", "COUNT(DISTINCT nomor)", "MAX(hjakhir)",
    "SUM(hjakhir) / COUNT(*)", "SUM(hjakhir) * SUM(hjakhir)", "100 / SUM(hjakhir)",
])
def test_ekspresi_tidak_aditif_tidak_boleh_ditandai_aditif(ekspresi):
    with pytest.raises(DefinisiTidakValid):
        _metrik(ekspresi, aditif=True)
    assert _metrik(ekspresi, aditif=False)["aditif"] is False


@pytest.mark.parametrize("ekspresi", [
    "SUM(hjakhir)", "COUNT(*)", "SUM(hjakhir) - SUM(COALESCE(hjakhir, 0))", "SUM(hjakhir) / 1000",
    "SUM(CASE WHEN batal THEN 0 ELSE hjakhir END)",
])
def test_ekspresi_aditif_sah(ekspresi):
    assert _metrik(ekspresi)["aditif"] is True


def test_metrik_ternormalisasi_dan_sql_pratinjau():
    m = _metrik("sum(HJAKHIR)", sinonim=["Omzet", " omzet ", "penjualan"])
    assert m["ekspresi"] == "SUM(hjakhir)" and m["sinonim"] == ["omzet", "penjualan"]
    d = _dataset(filter_wajib=[{"kolom": "batal", "operator": "bukan_benar"}])
    sql = kd.susun_sql_metrik(kd.susun_sql_dataset(d, "postgres"), m, "postgres")
    assert sql.startswith("SELECT SUM(hjakhir) AS omzet FROM (SELECT * FROM (SELECT")
    assert sql.endswith("WHERE COALESCE(ds.batal, FALSE) = FALSE) AS ds")


def test_satuan_dan_aditif_wajib():
    with pytest.raises(DefinisiTidakValid):
        _metrik("SUM(hjakhir)", satuan="dolar")
    with pytest.raises(DefinisiTidakValid):
        _metrik("SUM(hjakhir)", aditif=None)
