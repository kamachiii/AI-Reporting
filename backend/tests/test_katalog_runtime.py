"""Kontrak katalog runtime (fase 4): rujukan dataset diperluas dengan filter wajib sebelum verifier.

Yang dijaga:
- SQL tanpa rujukan dataset tidak disentuh sama sekali (tidak di-render ulang).
- Rujukan `FROM <kode>` menjadi subquery berisi filter wajib; alias pengguna dipertahankan.
- CTE bernama sama dan nama berkualifikasi skema dianggap objek lain, bukan dataset.
- Muat katalog memakai skema efektif: dataset dengan kolom/filter di luar izin dilewati utuh, hanya metrik
  disahkan yang ditawarkan, dan dataset tanpa metrik disahkan tidak muncul.
"""
import asyncio

import pytest
import sqlglot

from app.services import katalog_runtime as kr

pytestmark = pytest.mark.contract

SKEMA = {
    "untt_penjualan": {"columns": [{"name": n} for n in
                                   ("nomor", "tanggal", "hjakhir", "batal", "retur", "kode_salesman")]},
    "untm_salesman": {"columns": [{"name": "kode"}, {"name": "nama"}]},
}


class PoolPalsu:
    def __init__(self, dataset, metrik, ubah="t1"):
        self.dataset, self.metrik, self.kueri, self.ubah = dataset, metrik, [], ubah

    async def fetchval(self, sql, *a):
        return True

    async def fetchrow(self, sql, *a):
        # Tanda versi katalog (review 3.17): jumlah baris dan waktu ubah terakhir.
        return {"jumlah_dataset": len(self.dataset), "ubah_dataset": self.ubah,
                "jumlah_metrik": len(self.metrik), "ubah_metrik": self.ubah}

    async def fetch(self, sql, *a):
        self.kueri.append(sql)
        if "FROM dataset" in sql:
            return self.dataset
        ids = set(a[0])
        return [m for m in self.metrik if m["dataset_id"] in ids]


@pytest.fixture(autouse=True)
def cache_bersih():
    kr.kosongkan_cache_katalog()
    yield
    kr.kosongkan_cache_katalog()


def _ds(**ubah):
    d = {"id": 1, "kode": "penjualan_unit_valid", "nama": "Penjualan unit valid", "deskripsi": "",
         "sumber_sql_from": "untt_penjualan p", "kolom_tanggal": "tanggal", "grain": "satu unit terjual",
         "filter_wajib": '[{"kolom": "batal", "operator": "bukan_benar"}, {"kolom": "retur", "operator": "bukan_benar"}]',
         "dimensi": '[{"kolom": "kode_salesman", "label": "Salesman"}]', "versi": 3}
    d.update(ubah)
    return d


def _m(**ubah):
    m = {"id": 9, "dataset_id": 1, "kode": "omzet", "nama": "Omzet", "sinonim": '["penjualan rupiah"]',
         "deskripsi": "", "ekspresi": "SUM(hjakhir)", "aditif": True, "satuan": "rupiah", "versi": 2}
    m.update(ubah)
    return m


def _muat(dataset, metrik, skema=SKEMA):
    return asyncio.run(kr.muat_katalog_runtime(PoolPalsu(dataset, metrik), 17, skema, "postgres"))


def test_muat_hanya_dataset_dengan_metrik_disahkan_dan_sql_berfilter():
    kat = _muat([_ds(), _ds(id=2, kode="tanpa_metrik")], [_m()])
    assert list(kat) == ["penjualan_unit_valid"]
    d = kat["penjualan_unit_valid"]
    assert "COALESCE(ds.batal, FALSE) = FALSE" in d["sql"] and "COALESCE(ds.retur, FALSE) = FALSE" in d["sql"]
    assert [m["kode"] for m in d["metrik"]] == ["omzet"] and d["metrik"][0]["versi"] == 2


def test_kueri_metrik_hanya_status_disahkan_dan_aktif():
    pool = PoolPalsu([_ds()], [_m()])
    asyncio.run(kr.muat_katalog_runtime(pool, 17, SKEMA, "postgres"))
    assert "status = 'disahkan'" in pool.kueri[1] and "aktif" in pool.kueri[1]


def test_dataset_di_luar_skema_efektif_dilewati_utuh():
    # Role tidak boleh melihat kolom `retur`: filter wajib tidak bisa diterapkan, dataset tidak ditawarkan.
    skema = {"untt_penjualan": {"columns": [{"name": n} for n in ("nomor", "tanggal", "hjakhir", "batal",
                                                                    "kode_salesman")]}}
    assert _muat([_ds()], [_m()], skema) == {}


def test_proyeksi_dataset_hanya_kolom_skema_efektif():
    skema = {"untt_penjualan": {"columns": [{"name": n} for n in ("nomor", "tanggal", "hjakhir", "batal",
                                                                    "retur", "kode_salesman")]}}
    d = _muat([_ds()], [_m()], skema)["penjualan_unit_valid"]
    assert "hjunit" not in d["sql"] and set(d["kolom"]) == {"nomor", "tanggal", "hjakhir", "batal", "retur",
                                                            "kode_salesman"}


def test_metrik_dengan_kolom_di_luar_izin_dilewati():
    kat = _muat([_ds()], [_m(), _m(id=10, kode="harga_unit", ekspresi="SUM(hjunit)")])
    assert [m["kode"] for m in kat["penjualan_unit_valid"]["metrik"]] == ["omzet"]


def test_tanpa_sumber_atau_skema_katalog_kosong():
    assert asyncio.run(kr.muat_katalog_runtime(PoolPalsu([], []), None, SKEMA, "postgres")) == {}
    assert asyncio.run(kr.muat_katalog_runtime(PoolPalsu([], []), 17, {}, "postgres")) == {}


@pytest.fixture
def katalog():
    return _muat([_ds()], [_m()])


def test_sql_tanpa_rujukan_dataset_dikembalikan_utuh(katalog):
    sql = "select   sum(hjakhir) from untt_penjualan where batal = false"
    assert kr.perluas_rujukan(sql, katalog, "postgres") == (sql, [])


def test_rujukan_dataset_diperluas_dengan_filter_wajib_dan_alias(katalog):
    sql = ("SELECT EXTRACT(YEAR FROM d.tanggal) AS thn, SUM(d.hjakhir) AS omzet FROM penjualan_unit_valid d "
           "WHERE d.tanggal >= '2025-01-01' GROUP BY 1")
    baru, dipakai = kr.perluas_rujukan(sql, katalog, "postgres")
    assert dipakai == [{"dataset_id": 1, "kode": "penjualan_unit_valid", "versi": 3}]
    assert "penjualan_unit_valid" not in baru.lower()
    assert "COALESCE(ds.batal, FALSE) = FALSE" in baru and ") AS d" in baru
    tabel = {t.name for t in sqlglot.parse_one(baru, read="postgres").find_all(sqlglot.exp.Table)}
    assert tabel == {"untt_penjualan"}


def test_rujukan_tanpa_alias_memakai_kode_sebagai_alias(katalog):
    baru, _ = kr.perluas_rujukan("SELECT COUNT(nomor) FROM penjualan_unit_valid", katalog, "postgres")
    assert baru.endswith(") AS penjualan_unit_valid")


def test_cte_bernama_sama_dan_nama_berskema_tidak_diperluas(katalog):
    cte = ("WITH penjualan_unit_valid AS (SELECT 1 AS x) SELECT x FROM penjualan_unit_valid")
    assert kr.perluas_rujukan(cte, katalog, "postgres") == (cte, [])
    berskema = "SELECT 1 FROM public.penjualan_unit_valid"
    assert kr.perluas_rujukan(berskema, katalog, "postgres") == (berskema, [])


def test_join_dataset_dengan_tabel_fisik_dan_sql_rusak(katalog):
    baru, dipakai = kr.perluas_rujukan(
        "SELECT s.nama, SUM(d.hjakhir) FROM penjualan_unit_valid d JOIN untm_salesman s "
        "ON s.kode = d.kode_salesman GROUP BY s.nama", katalog, "postgres")
    assert len(dipakai) == 1 and "JOIN untm_salesman AS s" in baru
    rusak = "SELECT FROM penjualan_unit_valid WHERE ("
    assert kr.perluas_rujukan(rusak, katalog, "postgres") == (rusak, [])


def test_teks_prompt_memuat_metrik_filter_dan_kosong_bila_tanpa_katalog(katalog):
    teks = kr.teks_prompt(katalog)
    assert "penjualan_unit_valid" in teks and "Omzet: `SUM(hjakhir) AS omzet`" in teks
    assert "Kode metrik BUKAN kolom" in teks
    assert "batal bukan TRUE" in teks and "satu unit terjual" in teks and "sinonim: penjualan rupiah" in teks
    # request_interpretation divalidasi terhadap skema fisik: prompt menyebut sumber fisik dan melarang kode dataset.
    assert "sumber fisik: untt_penjualan p" in teks and "request_interpretation tetap memakai tabel/kolom fisik" in teks
    assert kr.teks_prompt({}) == ""


def test_teks_prompt_dibatasi_total_karakter_dan_menyebut_dataset_terlewat(katalog, monkeypatch):
    satu = next(iter(katalog.values()))
    banyak = {f"ds_{i}": {**satu, "kode": f"ds_{i}", "deskripsi": "x" * 300} for i in range(12)}
    utuh = kr.teks_prompt(banyak)
    monkeypatch.setattr(kr, "MAKS_KARAKTER_PROMPT", len(utuh) // 2)
    teks = kr.teks_prompt(banyak)
    assert len(teks) <= len(utuh) // 2 + 200
    assert "* ds_0:" in teks and "* ds_11:" not in teks
    terlewat = sum(1 for i in range(12) if f"* ds_{i}:" not in teks)
    assert f"{terlewat} dataset lain tidak dimuat" in teks
    # Di bawah batas, prompt tidak berubah: tidak ada catatan terlewat.
    monkeypatch.setattr(kr, "MAKS_KARAKTER_PROMPT", 10 ** 6)
    assert kr.teks_prompt(banyak) == utuh and "tidak dimuat" not in utuh


# --- Review 3.17: cache katalog per versi ---------------------------------------------------------------------

def _hitung_fetch(pool):
    return sum(1 for q in pool.kueri)


def test_katalog_sama_dibaca_dari_cache_tanpa_query_dan_validasi_ulang():
    pool = PoolPalsu([_ds()], [_m()])
    pertama = asyncio.run(kr.muat_katalog_runtime(pool, 17, SKEMA, "postgres"))
    kedua = asyncio.run(kr.muat_katalog_runtime(pool, 17, SKEMA, "postgres"))
    assert pertama == kedua and _hitung_fetch(pool) == 2  # dataset + metrik hanya sekali
    kedua["penjualan_unit_valid"]["metrik"].clear()  # salinan: pemanggil tidak bisa merusak cache
    assert asyncio.run(kr.muat_katalog_runtime(pool, 17, SKEMA, "postgres"))["penjualan_unit_valid"]["metrik"]


def test_perubahan_katalog_admin_langsung_berlaku():
    pool = PoolPalsu([_ds()], [_m()])
    asyncio.run(kr.muat_katalog_runtime(pool, 17, SKEMA, "postgres"))
    pool.metrik, pool.ubah = [_m(ekspresi="SUM(hjakhir) / 2")], "t2"  # admin mengubah metrik
    kat = asyncio.run(kr.muat_katalog_runtime(pool, 17, SKEMA, "postgres"))
    assert kat["penjualan_unit_valid"]["metrik"][0]["ekspresi"] == "SUM(hjakhir) / 2"
    pool.dataset, pool.metrik = [], []  # admin menghapus dataset: jumlah berubah
    assert asyncio.run(kr.muat_katalog_runtime(pool, 17, SKEMA, "postgres")) == {}


def test_skema_efektif_berbeda_tidak_berbagi_cache():
    pool = PoolPalsu([_ds()], [_m()])
    assert asyncio.run(kr.muat_katalog_runtime(pool, 17, SKEMA, "postgres"))
    tanpa_retur = {"untt_penjualan": {"columns": [{"name": n} for n in ("nomor", "tanggal", "hjakhir", "batal",
                                                                        "kode_salesman")]}}
    assert asyncio.run(kr.muat_katalog_runtime(pool, 17, tanpa_retur, "postgres")) == {}
    assert asyncio.run(kr.muat_katalog_runtime(pool, 18, SKEMA, "postgres"))  # sumber lain dihitung sendiri
    assert _hitung_fetch(pool) == 6


def test_cache_katalog_dibatasi(monkeypatch):
    monkeypatch.setattr(kr, "MAKS_CACHE_KATALOG", 2)
    pool = PoolPalsu([_ds()], [_m()])
    for sumber in (1, 2, 3):
        asyncio.run(kr.muat_katalog_runtime(pool, sumber, SKEMA, "postgres"))
    assert len(kr._cache_katalog) == 2


def test_gagal_membaca_tanda_versi_tidak_menyimpan_cache():
    class PoolRusak(PoolPalsu):
        async def fetchrow(self, sql, *a):
            raise RuntimeError("koneksi putus")
    assert asyncio.run(kr.muat_katalog_runtime(PoolRusak([_ds()], [_m()]), 17, SKEMA, "postgres")) == {}
    assert not kr._cache_katalog
