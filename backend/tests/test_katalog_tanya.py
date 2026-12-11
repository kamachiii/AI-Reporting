"""Rancangan C (prototipe): tanya_katalog menyusun SQL satu tabel dari katalog, dan batas cakupannya dikunci di sini.

Bila tes batas di bawah perlu dilonggarkan (JOIN master, CTE, periode terakhir, dsb.), itu keputusan rancangan,
bukan perbaikan tes: lihat docs/RANCANGAN-LAPISAN-SEMANTIK.md (risiko membangun ulang sql_composer).
"""
import asyncio

import pytest
import sqlglot
from sqlglot import exp

from app.services import katalog_runtime as kr
from app.services.database_source import source_scope
from app.services.katalog_tanya import DiLuarCakupan, TanyaKatalogArgs, ke_run_sql, susun_sql
from app.services.result_shape_guard import validate_requested_result_shape
from app.services.sql_guard import verify_sql

pytestmark = pytest.mark.contract

SUMBER = {
    "postgresql": ("postgres", "untt_penjualan", "retur"),
    "mysql": ("mysql", "UntT_Penjualan", "Retur"),
    "sqlserver": ("tsql", "UntT_Penjualan", "Retur"),
    "clickhouse": ("clickhouse", "UntT_Penjualan", "Retur"),
}
ENGINE = list(SUMBER)


class _PoolPalsu:
    def __init__(self, dataset, metrik):
        self.dataset, self.metrik = dataset, metrik

    async def fetchval(self, sql, *a):
        return True

    async def fetchrow(self, sql, *a):
        return {"jumlah_dataset": 1, "ubah_dataset": "t1", "jumlah_metrik": 3, "ubah_metrik": "t1"}

    async def fetch(self, sql, *a):
        return self.dataset if "FROM dataset" in sql else self.metrik


def _skema(engine):
    _, tabel, retur = SUMBER[engine]
    return {"db_engine": engine, "tables": {tabel: {"columns": [
        {"name": c} for c in ("nomor", "tanggal", "hjakhir", "batal", retur, "kode_salesman")]}}}


def _katalog(engine):
    dialek, tabel, retur = SUMBER[engine]
    dataset = {"id": 1, "kode": "penjualan_unit_valid", "nama": "Penjualan unit valid", "deskripsi": "",
               "sumber_sql_from": f"{tabel} p", "kolom_tanggal": "tanggal", "grain": "satu unit terjual",
               "filter_wajib": ('[{"kolom": "batal", "operator": "bukan_benar"}, '
                                f'{{"kolom": "{retur.lower()}", "operator": "bukan_benar"}}]'),
               "dimensi": '[{"kolom": "kode_salesman", "label": "Salesman"}]', "versi": 1}
    metrik = [{"id": 9, "dataset_id": 1, "kode": "omzet", "nama": "Omzet", "sinonim": "[]", "deskripsi": "",
               "ekspresi": "SUM(hjakhir)", "aditif": True, "satuan": "rupiah", "versi": 1},
              {"id": 10, "dataset_id": 1, "kode": "jumlah_unit", "nama": "Jumlah unit", "sinonim": "[]",
               "deskripsi": "", "ekspresi": "COUNT(nomor)", "aditif": True, "satuan": "unit", "versi": 1},
              {"id": 11, "dataset_id": 1, "kode": "unit_berharga", "nama": "Unit berharga", "sinonim": "[]",
               "deskripsi": "", "ekspresi": "COUNT(CASE WHEN hjakhir > 0 THEN nomor END)", "aditif": True,
               "satuan": "unit", "versi": 1}]
    kr.kosongkan_cache_katalog()
    with source_scope({"db_engine": engine}):
        return asyncio.run(kr.muat_katalog_runtime(_PoolPalsu([dataset], metrik), 17,
                                                   _skema(engine)["tables"], dialek))


@pytest.fixture(autouse=True)
def _cache_bersih():
    kr.kosongkan_cache_katalog()
    yield
    kr.kosongkan_cache_katalog()


def _susun(engine, **kw):
    dialek = SUMBER[engine][0]
    katalog = _katalog(engine)
    with source_scope({"db_engine": engine}):
        return susun_sql(TanyaKatalogArgs(dataset="penjualan_unit_valid", **kw), katalog, dialek), katalog


@pytest.mark.parametrize("engine", ENGINE)
def test_per_bulan_lolos_verifier_dan_semua_gerbang_makna(engine):
    dialek = SUMBER[engine][0]
    sql, katalog = _susun(engine, metrik=["omzet", "jumlah_unit"], dimensi=["bulan"],
                          dari="2025-01-01", sampai="2026-01-01")
    with source_scope({"db_engine": engine}):
        assert verify_sql(sql, _skema(engine))["ok"], sql
        assert kr.periksa_tabel_sumber(sql, katalog, dialek) is None, sql
        assert validate_requested_result_shape(sql, "omzet dan jumlah unit per bulan tahun 2025") is None, sql
    pohon = sqlglot.parse_one(sql, read=dialek)
    assert [p.alias for p in pohon.expressions] == ["tahun", "bulan", "omzet", "jumlah_unit"]  # bulan + tahun
    assert "'2025-01-01'" in sql and "'2026-01-01'" in sql


@pytest.mark.parametrize("engine", ENGINE)
def test_ranking_dimensi_dataset_dengan_filter_nilai_berkutip(engine):
    sql, _ = _susun(engine, metrik=["omzet"], dimensi=["kode_salesman"], urut="omzet", batas=5,
                    filter=[{"dimensi": "kode_salesman", "nilai": ["S'01", "S02"]}])
    with source_scope({"db_engine": engine}):
        assert verify_sql(sql, _skema(engine))["ok"], sql
    assert "'S''01'" in sql  # literal di-escape sqlglot, bukan disambung teks


@pytest.mark.parametrize("kw, pesan", [
    ({"metrik": ["laba"]}, "tidak ada di dataset"),
    ({"metrik": ["omzet"], "dimensi": ["nama_salesman"]}, "run_sql"),          # nama dari master = JOIN
    ({"metrik": ["omzet"], "filter": [{"dimensi": "batal", "nilai": [1]}]}, "run_sql"),  # kebalikan syarat wajib
    ({"metrik": ["omzet"], "dari": "2025-13-01"}, "bukan tanggal"),
    ({"metrik": ["omzet"], "dari": "2026-01-01", "sampai": "2025-01-01"}, "sebelum"),
    ({"metrik": ["omzet"], "dimensi": ["tahun"], "urut": "hjakhir"}, "urut harus"),
    ({"metrik": ["omzet"], "urut": "omzet", "batas": 1}, "tanpa dimensi"),  # satu baris bukan peringkat
])
def test_batas_cakupan_ditolak_dengan_arah_perbaikan(kw, pesan):
    with pytest.raises(DiLuarCakupan, match=pesan):
        _susun("postgresql", **kw)


def test_dataset_lain_dan_dataset_multi_tabel_ditolak():
    katalog = _katalog("postgresql")
    with pytest.raises(DiLuarCakupan, match="tidak ada di katalog"):
        susun_sql(TanyaKatalogArgs(dataset="faktur", metrik=["omzet"]), katalog, "postgres")
    ds = katalog["penjualan_unit_valid"]
    gabung = {"x": {**ds, "tabel_sumber": ["untt_penjualan", "glbm_customer"]}}
    with pytest.raises(DiLuarCakupan, match="lebih dari satu tabel"):
        susun_sql(TanyaKatalogArgs(dataset="x", metrik=["omzet"]), gabung, "postgres")


@pytest.mark.parametrize("engine", ENGINE)
@pytest.mark.parametrize("kw", [
    {"metrik": ["omzet"]},
    {"metrik": ["omzet", "jumlah_unit"], "dimensi": ["tahun", "kode_salesman"], "urut": "jumlah_unit", "batas": 3},
    {"metrik": ["jumlah_unit"], "dimensi": ["bulan"], "dari": "2024-01-01", "sampai": "2026-01-01"},
])
def test_keluaran_selalu_satu_tabel_tanpa_join_cte_subquery_window_case(engine, kw):
    sql, _ = _susun(engine, **kw)
    pohon = sqlglot.parse_one(sql, read=SUMBER[engine][0])
    assert not pohon.find(exp.Join, exp.CTE, exp.Subquery, exp.Window, exp.Case, exp.Union), sql
    assert len(list(pohon.find_all(exp.Table))) == 1


@pytest.mark.parametrize("engine", ENGINE)
def test_case_hanya_dari_metrik_disahkan_dan_lolos_verifier(engine):
    # LCL_CH_02 #97: spk_batal memakai CASE; pagar lama menolaknya dan model jatuh ke run_sql.
    sql, _ = _susun(engine, metrik=["unit_berharga"], dimensi=["tahun"])
    with source_scope({"db_engine": engine}):
        assert verify_sql(sql, _skema(engine))["ok"], sql
    assert len(list(sqlglot.parse_one(sql, read=SUMBER[engine][0]).find_all(exp.Case))) == 1


def test_ke_run_sql_mengalihkan_ke_run_sql_atau_memberi_alasan():
    from types import SimpleNamespace

    class Panggilan(SimpleNamespace):
        def model_copy(self, update):
            return Panggilan(**{**vars(self), **update})

    katalog = _katalog("postgresql")
    with source_scope({"db_engine": "postgresql"}):
        baru, alasan = ke_run_sql(Panggilan(id="c1", name="tanya_katalog", arguments={
            "dataset": "penjualan_unit_valid", "metrik": ["omzet"]}), katalog, "postgres")
        assert alasan is None and baru.name == "run_sql" and baru.id == "c1"
        assert baru.arguments["result_role"] == "answer" and "SUM(hjakhir)" in baru.arguments["sql"]
        kosong, alasan = ke_run_sql(Panggilan(id="c2", name="tanya_katalog", arguments={
            "dataset": "penjualan_unit_valid", "metrik": ["omzet"], "sql": "SELECT 1"}), katalog, "postgres")
        assert kosong is None and "tidak valid" in alasan


@pytest.mark.parametrize("engine", ENGINE)
def test_total_tanpa_dimensi_memakai_coalesce_nol_dan_lolos_verifier(engine):
    # Asap #1109 kasus 88: SUM tahun tanpa data = NULL membatalkan jawaban cepat; per kelompok tidak perlu.
    sql, katalog = _susun(engine, metrik=["omzet", "jumlah_unit"], dari="2030-01-01", sampai="2031-01-01")
    pohon = sqlglot.parse_one(sql, read=SUMBER[engine][0])
    assert isinstance(pohon.expressions[0].this, exp.Coalesce) and not isinstance(pohon.expressions[1].this, exp.Coalesce)
    with source_scope({"db_engine": engine}):
        assert verify_sql(sql, _skema(engine))["ok"], sql
        assert kr.periksa_tabel_sumber(sql, katalog, SUMBER[engine][0]) is None, sql
    per_tahun, _ = _susun(engine, metrik=["omzet"], dimensi=["tahun"])
    assert "COALESCE(SUM" not in per_tahun.upper().replace(" ", "")



@pytest.mark.parametrize("periode, pesan", [
    ([("2025-01-01", "2025-04-01"), ("2025-07-01", "2025-10-01")], "per bulan penuh"),
    ([("2024-12-01", "2025-02-01"), ("2025-12-01", "2026-02-01")], "satu tahun kalender"),
    ([("2024-01-01", "2024-03-01"), ("2024-02-01", "2024-04-01")], "tumpang tindih"),
])
def test_periode_banding_di_luar_cakupan(periode, pesan):
    with pytest.raises(DiLuarCakupan, match=pesan):
        _susun("postgresql", metrik=["omzet"], periode=[{"dari": a, "sampai": b} for a, b in periode])


@pytest.mark.parametrize("engine", ENGINE)
def test_periode_banding_lolos_verifier_semua_engine(engine):
    sql, _ = _susun(engine, metrik=["omzet"], periode=[{"dari": "2024-01-01", "sampai": "2024-02-01"},
                                                       {"dari": "2025-01-01", "sampai": "2025-02-01"}])
    with source_scope({"db_engine": engine}):
        assert verify_sql(sql, _skema(engine))["ok"], sql



@pytest.mark.parametrize("engine", ENGINE)
def test_kebalikan_syarat_mengikuti_golden_dan_lolos_verifier(engine):
    # Golden TST_01 kasus 28/37/91: yang dibatalkan = tanda batal benar, tanpa tanda bukan-benar lain.
    sql, _ = _susun(engine, metrik=["jumlah_unit"], kebalikan=["batal"], dimensi=["tahun"], urut="jumlah_unit",
                    batas=1)
    pohon = sqlglot.parse_one(sql, read=SUMBER[engine][0])
    teks = sql.lower()
    assert "retur" not in teks and "jumlah_unit_batal" in teks
    assert pohon.args["order"].expressions[0].this.name == "jumlah_unit_batal"
    with source_scope({"db_engine": engine}):
        assert verify_sql(sql, _skema(engine))["ok"], sql


def test_kebalikan_hanya_untuk_tanda_syarat_wajib():
    with pytest.raises(DiLuarCakupan, match="kebalikan hanya untuk tanda"):
        _susun("postgresql", metrik=["omzet"], kebalikan=["kode_salesman"])


class _Panggilan:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def model_copy(self, update):
        return _Panggilan(**{**self.__dict__, **update})


def test_skema_model_hanya_menawarkan_nama_dari_katalog_role():
    # Asap #1339 kasus 45: nama teks bebas ('penjualan unit', 'omzet') ditolak lima kali; kini pilihan tertutup.
    import json

    from app.services.katalog_tanya import buat_tool, skema_argumen

    katalog = _katalog("postgresql")
    skema = skema_argumen(katalog)
    prop = skema["properties"]
    assert prop["dataset"]["enum"] == ["penjualan_unit_valid"]
    assert prop["metrik"]["items"]["enum"] == ["jumlah_unit", "omzet", "unit_berharga"]
    assert prop["dimensi"]["items"]["enum"] == ["bulan", "kode_salesman", "tahun"]
    assert set(prop["urut"]["enum"]) == {"jumlah_unit", "omzet", "unit_berharga", "bulan", "kode_salesman", "tahun"}
    assert prop["kebalikan"]["items"]["enum"] == ["batal", "retur"]
    assert skema["$defs"]["FilterKatalog"]["properties"]["dimensi"]["enum"] == ["kode_salesman"]
    assert "dari" not in prop and "sampai" not in prop  # rentang hanya lewat periode: tidak bisa diisi keduanya
    json.dumps(skema)
    assert buat_tool(katalog).get_schema().parameters == skema
    assert TanyaKatalogArgs.model_json_schema()["properties"]["dataset"].get("enum") is None  # model dasar tetap


def test_satu_periode_sama_dengan_rentang_dari_sampai():
    katalog = _katalog("postgresql")
    with source_scope({"db_engine": "postgresql"}):
        lewat_periode, alasan = ke_run_sql(_Panggilan(id="c1", name="tanya_katalog", arguments={
            "dataset": "penjualan_unit_valid", "metrik": ["omzet"],
            "periode": [{"dari": "2025-01-01", "sampai": "2026-01-01"}]}), katalog, "postgres")
        assert alasan is None, alasan
        lewat_rentang, _ = ke_run_sql(_Panggilan(id="c2", name="tanya_katalog", arguments={
            "dataset": "penjualan_unit_valid", "metrik": ["omzet"], "dari": "2025-01-01", "sampai": "2026-01-01"}),
            katalog, "postgres")
    assert lewat_periode.arguments["sql"] == lewat_rentang.arguments["sql"]


def test_periode_dari_model_tidak_ditimpa_rentang_dari_teks():
    # Penyebab "Isi periode atau dari/sampai, bukan keduanya" di kasus 45: lengkapi menambah dari/sampai dari teks.
    katalog = _katalog("postgresql")
    spec = {"resolved_question": "Berapa jumlah unit terjual tahun 2025?"}
    with source_scope({"db_engine": "postgresql"}):
        baru, alasan = ke_run_sql(_Panggilan(id="c1", name="tanya_katalog", arguments={
            "dataset": "penjualan_unit_valid", "metrik": ["jumlah_unit"],
            "periode": [{"dari": "2025-01-01", "sampai": "2026-01-01"}]}), katalog, "postgres", spec=spec)
    assert alasan is None, alasan
    assert "'2025-01-01'" in baru.arguments["sql"] and "'2026-01-01'" in baru.arguments["sql"]


@pytest.mark.parametrize("isian, dari, sampai", [
    ({"tahun": 2024}, "2024-01-01", "2025-01-01"),
    ({"tahun": 2024, "bulan": 12}, "2024-12-01", "2025-01-01"),
    ({"tahun": 2024, "bulan": 2}, "2024-02-01", "2024-03-01"),
    ({"dari": "2024-01-01", "sampai_tanggal": "2024-12-31"}, "2024-01-01", "2025-01-01"),  # akhir inklusif
])
def test_periode_satuan_kalender_dihitung_aplikasi(isian, dari, sampai):
    # Batas eksklusif tulisan model meleset sehari (sampai 2024-12-31 untuk tahun 2024) di beberapa run.
    from app.services.katalog_tanya import PeriodeKatalog
    p = PeriodeKatalog(**isian)
    assert (p.dari, p.sampai) == (dari, sampai)
    assert PeriodeKatalog.model_validate(p.model_dump()) == p  # validasi ulang (lengkapi) tidak menolak


@pytest.mark.parametrize("isian", [{"tahun": 2024, "dari": "2024-01-01"}, {"bulan": 3}, {"dari": "2024-01-01"}, {}])
def test_periode_tidak_lengkap_atau_ganda_ditolak_sebagai_isian(isian):
    with source_scope({"db_engine": "postgresql"}):
        baru, alasan = ke_run_sql(_Panggilan(id="c1", name="tanya_katalog", arguments={
            "dataset": "penjualan_unit_valid", "metrik": ["omzet"], "periode": [isian]}),
            _katalog("postgresql"), "postgres")
    assert baru is None and alasan.startswith("Argumen tanya_katalog tidak valid")  # bukan pintu keluar


def test_skema_model_tidak_menawarkan_batas_eksklusif():
    from app.services.katalog_tanya import skema_argumen
    periode = skema_argumen(_katalog("postgresql"))["$defs"]["PeriodeKatalog"]["properties"]
    assert set(periode) == {"tahun", "bulan", "dari", "sampai_tanggal"}


def test_tahun_dari_model_sama_dengan_acuan_rentang():
    with source_scope({"db_engine": "postgresql"}):
        lewat_tahun, _ = ke_run_sql(_Panggilan(id="c1", name="tanya_katalog", arguments={
            "dataset": "penjualan_unit_valid", "metrik": ["omzet"], "periode": [{"tahun": 2024}]}),
            _katalog("postgresql"), "postgres")
        lewat_rentang, _ = ke_run_sql(_Panggilan(id="c2", name="tanya_katalog", arguments={
            "dataset": "penjualan_unit_valid", "metrik": ["omzet"], "dari": "2024-01-01", "sampai": "2025-01-01"}),
            _katalog("postgresql"), "postgres")
    assert lewat_tahun.arguments["sql"] == lewat_rentang.arguments["sql"]
