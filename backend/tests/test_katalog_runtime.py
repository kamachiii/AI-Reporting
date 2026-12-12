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


def test_dataset_dibaca_mencatat_dataset_yang_tabel_sumbernya_dibaca(katalog):
    sql = "SELECT SUM(p.hjakhir) FROM untt_penjualan p WHERE COALESCE(p.batal, FALSE) = FALSE"
    assert kr.dataset_dibaca(sql, katalog, "postgres") == [
        {"dataset_id": 1, "kode": "penjualan_unit_valid", "versi": 3}]
    assert kr.dataset_dibaca("SELECT nama FROM untm_salesman", katalog, "postgres") == []
    assert kr.dataset_dibaca("SELECT FROM (", katalog, "postgres") == []
    assert kr.dataset_dibaca(sql, {}, "postgres") == []


def test_teks_prompt_memuat_metrik_filter_dan_kosong_bila_tanpa_katalog(katalog):
    """Pendekatan B: prompt memakai kosakata fisik yang sama dengan skema dan gerbang, tanpa `FROM <kode_dataset>`."""
    teks = kr.teks_prompt(katalog)
    assert "Penjualan unit valid (penjualan_unit_valid)" in teks and "Omzet: `SUM(hjakhir) AS omzet`" in teks
    assert "sumber: untt_penjualan p" in teks and "satu unit terjual" in teks and "sinonim: penjualan rupiah" in teks
    assert "syarat wajib: COALESCE(batal, FALSE) = FALSE AND COALESCE(retur, FALSE) = FALSE" in teks
    assert "FROM <kode_dataset>" not in teks and "kolom:" not in teks
    assert kr.teks_prompt({}) == ""


def test_teks_prompt_mengikuti_dialek_untuk_syarat_wajib(katalog):
    assert "COALESCE(batal, 0) = 0" in kr.teks_prompt(katalog, "clickhouse")


def test_teks_prompt_dibatasi_total_karakter_dan_menyebut_dataset_terlewat(katalog, monkeypatch):
    satu = next(iter(katalog.values()))
    banyak = {f"ds_{i}": {**satu, "kode": f"ds_{i}", "deskripsi": "x" * 300} for i in range(12)}
    utuh = kr.teks_prompt(banyak)
    monkeypatch.setattr(kr, "MAKS_KARAKTER_PROMPT", len(utuh) // 2)
    teks = kr.teks_prompt(banyak)
    assert len(teks) <= len(utuh) // 2 + 200
    assert "(ds_0):" in teks and "(ds_11):" not in teks
    terlewat = sum(1 for i in range(12) if f"(ds_{i}):" not in teks)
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
    assert alasan and "Tambahkan ke WHERE: " in alasan and "untt_penjualan" in alasan
    assert "COALESCE(retur, FALSE) = FALSE" in alasan


@pytest.mark.parametrize("sql", [
    "SELECT SUM(p.hjakhir) FROM untt_penjualan p WHERE p.batal IS NOT TRUE AND NOT COALESCE(p.retur, FALSE)",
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


def test_tolakan_hanya_menyebut_syarat_yang_belum_ada(katalog):
    alasan = kr.periksa_tabel_sumber(
        "SELECT SUM(p.hjakhir) FROM untt_penjualan p WHERE COALESCE(p.batal, FALSE) = FALSE", katalog, "postgres")
    assert alasan.endswith("Tambahkan ke WHERE: COALESCE(retur, FALSE) = FALSE.")


def test_prompt_katalog_mengarahkan_pertanyaan_baris_dibuang_ke_kondisi_kebalikan(katalog):
    teks = kr.teks_prompt(katalog)
    assert "memakai kondisi kebalikannya, mis. `batal = TRUE`, tanpa syarat wajib itu" in teks
    # Eval #1049 kasus #86: daftar 5 faktur terbesar ditulis SUM(grandtotal) GROUP BY nomor lalu ditolak.
    assert "Daftar atau rincian baris (mis. 5 faktur terbesar) menampilkan kolom fisik per baris tanpa SUM/COUNT" in teks
    # Eval #1060 kasus #84: Januari 2024 vs 2025 dipecah jadi dua SQL tanpa kolom periode, hanya satu dipilih.
    assert "Perbandingan beberapa periode ditulis dalam satu SQL dengan kolom periode" in teks


def test_gerbang_tidak_aktif_tanpa_katalog():
    assert kr.periksa_tabel_sumber("SELECT SUM(hjakhir) FROM untt_penjualan", {}, "postgres") is None


def test_teks_prompt_dataset_join_memakai_nama_kolom_fisik():
    kat = _muat_role([_ds_join()], [_m()], SKEMA_BENTROK)
    ds = next(iter(kat.values()))
    assert kr.ekspresi_fisik("COUNT(DISTINCT s_kode)", ds, "postgres") == "COUNT(DISTINCT kode)"
    assert kr.ekspresi_fisik("SUM(hjakhir)", ds, "postgres") == "SUM(hjakhir)"


def test_teks_prompt_menulis_tanggal_dan_dimensi_dengan_nama_fisik(katalog):
    teks = kr.teks_prompt(katalog)
    assert "tanggal: tanggal" in teks and "dimensi: kode_salesman (Salesman)" in teks


def test_ekspresi_fisik_yang_tidak_terbaca_dikembalikan_utuh():
    ds = {"kolom_fisik": {"s_kode": "kode"}}
    assert kr.ekspresi_fisik("SUM(", ds, "postgres") == "SUM("


def test_ekspresi_fisik_memakai_huruf_kolom_fisik_di_sumber_peka_huruf():
    """LCL_CH_02: prompt menulis SUM(grandtotal) padahal kolom ClickHouse-nya GrandTotal (kolom tidak ditemukan)."""
    ds = {"kolom_fisik": {"grandtotal": "GrandTotal", "stockawal": "StockAwal", "masuk": "Masuk", "keluar": "Keluar"}}
    assert kr.ekspresi_fisik("SUM(grandtotal)", ds, "clickhouse") == "SUM(GrandTotal)"
    assert kr.ekspresi_fisik("SUM(stockawal + masuk - keluar)", ds, "clickhouse") == "SUM(StockAwal + Masuk - Keluar)"
    assert kr.ekspresi_fisik("SUM(hjakhir)", {"kolom_fisik": {"hjakhir": "hjakhir"}}, "clickhouse") == "SUM(hjakhir)"


def test_syarat_bukan_benar_tidak_dipenuhi_bentuk_yang_membuang_null(katalog):
    """`batal = FALSE` membuang baris NULL, padahal definisi menghitung NULL sebagai tidak batal."""
    sql = "SELECT SUM(p.hjakhir) FROM untt_penjualan p WHERE p.batal = FALSE AND COALESCE(p.retur, FALSE) = FALSE"
    assert kr.periksa_tabel_sumber(sql, katalog, "postgres").endswith(
        "Tambahkan ke WHERE: COALESCE(batal, FALSE) = FALSE.")


@pytest.mark.parametrize("kondisi", ["p.batal IS NOT TRUE", "NOT COALESCE(p.batal, FALSE)",
                                     "p.batal IS DISTINCT FROM TRUE", "COALESCE(p.batal, FALSE) <> TRUE"])
def test_bentuk_setara_bukan_benar_diterima(katalog, kondisi):
    sql = f"SELECT SUM(p.hjakhir) FROM untt_penjualan p WHERE {kondisi} AND COALESCE(p.retur, FALSE) = FALSE"
    assert kr.periksa_tabel_sumber(sql, katalog, "postgres") is None


def test_dataset_dibaca_lewat_join_dicatat_sekali(katalog):
    sql = ("SELECT s.nama, SUM(p.hjakhir) FROM untt_penjualan p JOIN untm_salesman s ON s.kode = p.kode_salesman "
           "JOIN untt_penjualan q ON q.nomor = p.nomor GROUP BY s.nama")
    assert [d["kode"] for d in kr.dataset_dibaca(sql, katalog, "postgres")] == ["penjualan_unit_valid"]


def test_agen_tidak_lagi_menulis_ulang_sql_model():
    import inspect

    from app.services.agen import vanna_agen
    sumber = inspect.getsource(vanna_agen._verifikasi_argumen_sql)
    assert "perluas_rujukan" not in sumber and "args.sql = sql" not in sumber
    assert "dataset_dibaca(sql, katalog_runtime, current_dialect())" in sumber
    assert "teks_prompt_katalog(katalog_runtime or {}, current_dialect())" in inspect.getsource(vanna_agen.bangun_agent)


def test_tanpa_syarat_wajib_tabel_sumber_bebas_dibaca():
    kat = _muat([_ds(filter_wajib="[]")], [_m()])
    assert kr.periksa_tabel_sumber("SELECT SUM(hjakhir) FROM untt_penjualan", kat, "postgres") is None
    assert "syarat wajib" not in kr.teks_prompt(kat).split("Topik di luar katalog")[1]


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
    utama = "".join(inspect.getsource(f) for f in (  # giliran dipecah per tahap (12 Des 2026)
        vanna_engine._jalankan_mode_vanna_sdk, vanna_engine._proses_giliran_vanna, vanna_engine._jalankan_fanout_vanna, vanna_engine._panggil_agent_tunggal, vanna_engine._jawab_hasil_tunggal, vanna_engine._catat_gagal_giliran_vanna))
    assert "_muat_konteks_runtime(\n        core_pool, tenant, schema, merged_kb, full_schema, kb_forbidden, dibatasi_role)" in utama
