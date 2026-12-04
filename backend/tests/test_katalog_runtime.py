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


# ---------------------------------------------------------------------------
# Review 1.17: celah katalog sebelum flag dinyalakan (CR-H7, CR-H8, CR-M9).
# ---------------------------------------------------------------------------
SKEMA_BENTROK = {
    "untt_penjualan": {"columns": [{"name": n} for n in
                                   ("nomor", "kode", "tanggal", "hjakhir", "batal", "retur", "kode_salesman")]},
    "untm_salesman": {"columns": [{"name": "kode"}, {"name": "nama"}]},
}


def _skema_tanpa(tabel, kolom):
    salin = {t: {"columns": [dict(c) for c in info["columns"]]} for t, info in SKEMA_BENTROK.items()}
    salin[tabel]["columns"] = [c for c in salin[tabel]["columns"] if c["name"] != kolom]
    return salin


def _ds_join(**ubah):
    return _ds(sumber_sql_from="untt_penjualan p JOIN untm_salesman s ON s.kode = p.kode_salesman", **ubah)


def _muat_role(dataset, metrik, skema_role, skema_penuh=SKEMA_BENTROK):
    return asyncio.run(kr.muat_katalog_runtime(PoolPalsu(dataset, metrik), 17, skema_role, "postgres",
                                               skema_penuh=skema_penuh))


def test_nama_kolom_dataset_tidak_bergeser_saat_role_tidak_melihat_kolom_bentrok():
    # Skema penuh: p.kode -> "kode", s.kode -> "s_kode". Role tidak melihat p.kode (tidak dipakai definisi).
    # Dulu nama dihitung dari skema role sehingga s.kode menjadi "kode". Kini nama tetap, kolom tersembunyi dibuang.
    d = _muat_role([_ds_join()], [_m()], _skema_tanpa("untt_penjualan", "kode"))["penjualan_unit_valid"]
    assert "s_kode" in d["kolom"] and "kode" not in d["kolom"]
    assert "s.kode AS s_kode" in d["sql"] and "p.kode AS kode" not in d["sql"]


def test_filter_pada_kolom_bentrok_yang_tidak_terlihat_role_membuang_dataset_utuh():
    # Filter wajib memakai "kode" (= p.kode). Dulu, tanpa p.kode, "kode" menempel ke s.kode tanpa galat.
    ds = _ds_join(filter_wajib='[{"kolom": "kode", "operator": "is_not_null"}]')
    assert _muat_role([ds], [_m()], _skema_tanpa("untt_penjualan", "kode")) == {}
    assert "penjualan_unit_valid" in _muat_role([ds], [_m()], SKEMA_BENTROK)


def test_kolom_join_tidak_terlihat_role_membuang_dataset_utuh():
    assert _muat_role([_ds_join()], [_m()], _skema_tanpa("untm_salesman", "kode")) == {}


def test_kolom_tanggal_atau_dimensi_tidak_terlihat_membuang_dataset_utuh():
    assert _muat_role([_ds_join()], [_m()], _skema_tanpa("untt_penjualan", "tanggal")) == {}
    assert _muat_role([_ds_join()], [_m()], _skema_tanpa("untt_penjualan", "kode_salesman")) == {}


@pytest.mark.parametrize("sql", [
    "SELECT SUM(hjakhir) FROM untt_penjualan",
    "SELECT SUM(p.hjakhir) AS omzet FROM untt_penjualan p WHERE p.tanggal >= '2025-01-01'",
    "SELECT SUM(hjakhir) FROM public.untt_penjualan WHERE COALESCE(batal, FALSE) = FALSE",
    "WITH x AS (SELECT hjakhir FROM untt_penjualan) SELECT SUM(hjakhir) FROM x",
    "SELECT SUM(p.hjakhir) FROM untt_penjualan p WHERE batal = FALSE AND retur = FALSE",
])
def test_gerbang_menolak_kolom_metrik_dari_tabel_sumber_tanpa_filter_wajib(katalog, sql):
    alasan = kr.periksa_tabel_sumber(sql, katalog, "postgres")
    assert alasan and "FROM penjualan_unit_valid" in alasan and "untt_penjualan" in alasan


@pytest.mark.parametrize("sql", [
    "SELECT SUM(d.hjakhir) FROM penjualan_unit_valid d",
    "SELECT SUM(p.hjakhir) FROM untt_penjualan p "
    "WHERE COALESCE(p.batal, FALSE) = FALSE AND (COALESCE(p.retur, FALSE) = FALSE) AND p.tanggal >= '2025-01-01'",
    "SELECT COUNT(nomor) FROM untt_penjualan",
    "SELECT nama FROM untm_salesman",
    "SELECT FROM untt_penjualan WHERE (",
])
def test_gerbang_mengizinkan_lewat_dataset_filter_lengkap_atau_bukan_kolom_metrik(katalog, sql):
    assert kr.periksa_tabel_sumber(sql, katalog, "postgres") is None


@pytest.mark.parametrize("kondisi", [
    "p.batal = TRUE", "p.batal IS TRUE", "COALESCE(p.batal, FALSE) = TRUE", "p.retur = TRUE", "TRUE = p.batal"])
def test_gerbang_mengizinkan_pertanyaan_tentang_baris_yang_dibuang_dataset(katalog, kondisi):
    # Eval asap run #618: "jumlah work order yang dibatalkan" ditolak berulang sampai batas iterasi karena gerbang
    # memaksa lewat dataset yang justru membuang baris batal.
    sql = f"SELECT SUM(p.hjakhir) FROM untt_penjualan p WHERE {kondisi} AND p.tanggal >= '2025-01-01'"
    assert kr.periksa_tabel_sumber(sql, katalog, "postgres") is None


@pytest.mark.parametrize("sql", [
    "SELECT SUM(p.hjakhir) FROM untt_penjualan p WHERE p.batal = TRUE OR p.tanggal >= '2025-01-01'",
    "SELECT SUM(p.hjakhir) FROM untt_penjualan p WHERE p.batal IS NOT TRUE",
    "SELECT SUM(CASE WHEN p.batal THEN 0 ELSE p.hjakhir END) FROM untt_penjualan p",
])
def test_pilihan_baris_batal_yang_tidak_tegas_tetap_ditolak(katalog, sql):
    assert kr.periksa_tabel_sumber(sql, katalog, "postgres")


@pytest.mark.parametrize("sql", [
    # Eval run #733 kasus 37: dataset sudah membuang baris batal, jadi hasilnya selalu 0.
    "SELECT COUNT(d.nomor) FROM penjualan_unit_valid d WHERE d.batal IS TRUE AND d.tanggal >= '2025-01-01'",
    "SELECT COUNT(*) FROM penjualan_unit_valid WHERE batal = TRUE",
    "SELECT COUNT(*) FROM penjualan_unit_valid d WHERE COALESCE(d.retur, FALSE) = TRUE",
    "SELECT COUNT(*) FROM (SELECT * FROM penjualan_unit_valid d WHERE d.batal) x",
    "SELECT COUNT(*) FROM untm_salesman s JOIN penjualan_unit_valid d ON d.kode_salesman = s.kode AND d.batal = TRUE",
])
def test_gerbang_menolak_memilih_baris_yang_sudah_dibuang_dataset(katalog, sql):
    alasan = kr.periksa_tabel_sumber(sql, katalog, "postgres")
    assert alasan and "nol baris" in alasan and "untt_penjualan" in alasan


@pytest.mark.parametrize("sql", [
    "SELECT COUNT(*) FROM penjualan_unit_valid d WHERE d.batal = FALSE",
    "SELECT COUNT(*) FROM penjualan_unit_valid d WHERE d.batal IS NOT TRUE",
    "SELECT COUNT(*) FROM penjualan_unit_valid d WHERE d.batal = TRUE OR d.tanggal >= '2025-01-01'",
    # Kolom batal milik tabel lain di join, bukan kolom dataset.
    "SELECT COUNT(*) FROM penjualan_unit_valid d JOIN srvt_wo w ON w.nomor = d.nomor WHERE w.batal = TRUE",
    # Tanpa alias saat ada dua sumber: tidak pasti milik dataset, tidak ditolak oleh gerbang ini.
    "SELECT COUNT(*) FROM penjualan_unit_valid d JOIN srvt_wo w ON w.nomor = d.nomor WHERE batal = TRUE",
    # CTE bernama sama dengan dataset adalah objek lain.
    "WITH penjualan_unit_valid AS (SELECT * FROM x) SELECT COUNT(*) FROM penjualan_unit_valid WHERE batal = TRUE",
])
def test_syarat_yang_tidak_pasti_bertentangan_tidak_ditolak_gerbang_kontradiksi(katalog, sql):
    alasan = kr.periksa_tabel_sumber(sql, katalog, "postgres")
    assert not alasan or "nol baris" not in alasan


def test_prompt_katalog_mengarahkan_pertanyaan_baris_dibuang_ke_tabel_fisik(katalog):
    teks = kr.teks_prompt(katalog)
    assert "tidak memuat baris X = TRUE" in teks and "bukan dari dataset" in teks


def test_gerbang_tidak_aktif_tanpa_katalog():
    assert kr.periksa_tabel_sumber("SELECT SUM(hjakhir) FROM untt_penjualan", {}, "postgres") is None


def test_teks_prompt_mendaftar_kolom_dataset_termasuk_kolom_berawalan_alias():
    kat = _muat_role([_ds_join()], [_m()], SKEMA_BENTROK)
    teks = kr.teks_prompt(kat)
    assert "  kolom: nomor, kode, tanggal, hjakhir, batal, retur, kode_salesman, s_kode, nama" in teks


def test_teks_prompt_membatasi_jumlah_kolom(monkeypatch):
    monkeypatch.setattr(kr, "MAKS_KOLOM_PROMPT", 3)
    teks = kr.teks_prompt(_muat([_ds()], [_m()]))
    assert "  kolom: nomor, tanggal, hjakhir (+3 lainnya)" in teks


def test_alias_kolom_dan_quote_alias_dipertahankan(katalog):
    baru, dipakai = kr.perluas_rujukan(
        "SELECT a FROM penjualan_unit_valid AS d(a, b, c, e, f, g)", katalog, "postgres")
    assert dipakai and baru.endswith(") AS d(a, b, c, e, f, g)")
    baru, _ = kr.perluas_rujukan('SELECT "D".hjakhir FROM penjualan_unit_valid AS "D"', katalog, "postgres")
    assert baru.endswith(') AS "D"')


def test_identifier_berquote_tidak_diperluas(katalog):
    sql = 'SELECT 1 FROM "penjualan_unit_valid"'
    assert kr.perluas_rujukan(sql, katalog, "postgres") == (sql, [])


def test_gagal_muat_dicatat_ke_state_dan_audit_permintaan():
    from unittest.mock import AsyncMock

    from app.services import chat_pipeline
    from app.services.chat_deadline import request_state

    class PoolRusak(PoolPalsu):
        async def fetchrow(self, sql, *a):
            raise RuntimeError("koneksi putus")

    state = {}
    token = request_state.set(state)
    try:
        assert asyncio.run(kr.muat_katalog_runtime(PoolRusak([_ds()], [_m()]), 17, SKEMA, "postgres")) == {}
        assert state["katalog_runtime"] == {"status": "gagal_muat", "db_connection_id": 17, "galat": "RuntimeError"}
        pool = type("P", (), {"execute": AsyncMock(), "fetchval": AsyncMock(return_value=5)})()
        asyncio.run(chat_pipeline.tulis_audit(pool, user_id=1, branch_code="TST_01", prompt_text="q",
                                              ai_json_filter={"mode": "uji"}, generated_sql=None,
                                              execution_time_ms=1, status="success", error_message=None))
        import json
        tersimpan = json.loads(pool.execute.await_args.args[4])
        assert tersimpan["katalog_runtime"]["status"] == "gagal_muat" and tersimpan["mode"] == "uji"
    finally:
        request_state.reset(token)


def test_muat_berhasil_dan_dari_cache_mencatat_status():
    from app.services.chat_deadline import request_state

    state = {}
    token = request_state.set(state)
    try:
        _muat([_ds()], [_m()])
        assert state["katalog_runtime"] == {"status": "dimuat", "db_connection_id": 17, "dataset": 1}
        _muat([_ds()], [_m()])
        assert state["katalog_runtime"]["cache"] is True
    finally:
        request_state.reset(token)


def test_agen_memanggil_gerbang_pada_sql_model_dan_engine_mengirim_skema_penuh():
    import inspect

    from app.services import vanna_engine
    from app.services.agen import vanna_agen

    # Review 4.1 tahap 6a: badan transform_args pindah ke `_verifikasi_argumen_sql`; bangun_agent tetap memanggilnya.
    agen = inspect.getsource(vanna_agen._verifikasi_argumen_sql)
    assert "periksa_tabel_sumber(sql_model, katalog_runtime, current_dialect())" in agen
    assert "'gate':'katalog'" in agen
    assert "return await _verifikasi_argumen_sql(" in inspect.getsource(vanna_agen.bangun_agent)
    # Review 4.1: pemuatan katalog pindah ke tahap `_muat_konteks_runtime`; fungsi utama tetap memanggilnya.
    engine = inspect.getsource(vanna_engine._muat_konteks_runtime)
    assert "skema_penuh=((full_schema or {}).get('tables') if dibatasi_role else None)" in engine
    utama = inspect.getsource(vanna_engine._jalankan_mode_vanna_sdk)
    assert "_muat_konteks_runtime(\n            core_pool, tenant, schema, merged_kb, full_schema, kb_forbidden, dibatasi_role)" in utama
