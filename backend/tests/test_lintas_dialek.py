"""Jaring tes lintas dialek (Fase 1.1): SQL logis yang sama harus mendapat vonis sama di semua sumber.

Uji manual LCL_CH_02 (2026-12-05) menunjukkan gerbang makna yang lulus di PostgreSQL TST_01 diam-diam tidak
berlaku di ClickHouse karena nama berhuruf campuran (`UntT_Penjualan`, `Retur`) dan fungsi tanggal khas dialek.
Matriks ini menulis satu set pertanyaan + SQL dalam PostgreSQL, MySQL, SQL Server, dan ClickHouse dengan skema
berhuruf campuran (kecuali PostgreSQL yang memakai huruf kecil seperti tenant nyata).

Celah yang ditemukan matriks ini ditutup di Fase 1.2 (kamus nama) dan 1.3 (kalender dan predikat boolean kanonik).
Kasus baru yang belum bisa diperbaiki ditandai `xfail(strict=True)` beserta fasenya.
"""
import asyncio

import pytest

from app.services import katalog_runtime as kr
from app.services.database_source import source_scope
from app.services.kb_corrections import correct_tenant_kb
from app.services.result_shape_guard import transaction_status_error, validate_requested_result_shape
from app.services.vanna_context import runtime_kb_items

pytestmark = pytest.mark.contract


# engine, dialek sqlglot, nama tabel penjualan, nama kolom retur
SUMBER = {
    "postgresql": ("postgres", "untt_penjualan", "retur"),
    "mysql": ("mysql", "UntT_Penjualan", "Retur"),
    "sqlserver": ("tsql", "UntT_Penjualan", "Retur"),
    "clickhouse": ("clickhouse", "UntT_Penjualan", "Retur"),
}
ENGINE = list(SUMBER)

RENTANG_2025 = "tanggal >= '2025-01-01' AND tanggal < '2026-01-01'"

# Ekspresi bulan paling lazim per dialek.
BULAN_EXTRACT = {"postgresql": "EXTRACT(MONTH FROM tanggal)", "mysql": "MONTH(tanggal)",
                 "sqlserver": "MONTH(tanggal)", "clickhouse": "toMonth(tanggal)"}
BULAN_TRUNC = {"postgresql": "DATE_TRUNC('month', tanggal)", "mysql": "DATE_FORMAT(tanggal, '%Y-%m')",
               "sqlserver": "DATETRUNC(month, tanggal)", "clickhouse": "toStartOfMonth(tanggal)"}
TAHUN_SAMA_DENGAN = {"postgresql": "EXTRACT(YEAR FROM tanggal) = 2025", "mysql": "YEAR(tanggal) = 2025",
                     "sqlserver": "YEAR(tanggal) = 2025", "clickhouse": "toYear(tanggal) = 2025"}
TANGGAL_LITERAL = {"postgresql": "CAST('{}' AS DATE)", "mysql": "CAST('{}' AS DATE)",
                   "sqlserver": "CAST('{}' AS DATE)", "clickhouse": "toDate('{}')"}

PERTANYAAN_BULANAN = "omzet penjualan per bulan tahun 2025"


def _skema_penjualan(engine):
    _, tabel, retur = SUMBER[engine]
    return {"db_engine": engine,
            "tables": {tabel: {"columns": [{"name": c} for c in ("nomor", "tanggal", "hjakhir", "batal", retur)]}}}


# --- gerbang transaksi valid --------------------------------------------------------------------------------

@pytest.mark.parametrize("engine", ENGINE)
def test_transaksi_valid_wajib_mengecualikan_semua_flag(engine):
    _, tabel, retur = SUMBER[engine]
    with source_scope({"db_engine": engine}):
        kurang = f"SELECT COUNT(nomor) FROM {tabel} WHERE {RENTANG_2025} AND batal = FALSE"
        lengkap = kurang + f" AND {retur} = FALSE"
        assert transaction_status_error(kurang, "Berapa jumlah penjualan tahun 2025?", _skema_penjualan(engine))
        assert transaction_status_error(lengkap, "Berapa jumlah penjualan tahun 2025?",
                                        _skema_penjualan(engine)) is None


@pytest.mark.parametrize("engine", ENGINE)
@pytest.mark.parametrize("flag,lolos", [
    ("= 0", True), ("<> 1", True), ("= 1", False), ("= 2", False), ("= '0'", False),
])
def test_flag_angka_0_1_setara_boolean(engine, flag, lolos):
    """Eval LCL_CH_02: ClickHouse/MySQL lazim menulis flag sebagai 0/1; batal = 0 sama dengan batal = FALSE."""
    _, tabel, retur = SUMBER[engine]
    with source_scope({"db_engine": engine}):
        sql = f"SELECT COUNT(nomor) FROM {tabel} WHERE {RENTANG_2025} AND batal {flag} AND {retur} {flag}"
        hasil = transaction_status_error(sql, "Berapa jumlah penjualan tahun 2025?", _skema_penjualan(engine))
    assert (hasil is None) is lolos, hasil


@pytest.mark.parametrize("engine", ENGINE)
@pytest.mark.parametrize("flag,lolos", [
    ("COALESCE({k}, 0) = 0", True), ("COALESCE({k}, FALSE) = FALSE", True), ("NOT COALESCE({k}, 0)", True),
    ("COALESCE({k}, 1) = 0", False), ("COALESCE({k}, 2) = 0", False),
])
def test_flag_coalesce_angka_setara_bentuk_katalog(engine, flag, lolos):
    """Chat LCL_CH_02 9 Des 2026: syarat katalog `COALESCE(Batal, 0) = 0` ditolak gerbang intent, lalu `Batal = FALSE`
    ditolak gerbang katalog. Default NULL harus 0/FALSE; default lain tidak menyatakan baris itu valid."""
    _, tabel, retur = SUMBER[engine]
    with source_scope({"db_engine": engine}):
        sql = (f"SELECT COUNT(nomor) FROM {tabel} WHERE {RENTANG_2025} AND {flag.format(k='batal')} "
               f"AND {flag.format(k=retur)}")
        hasil = transaction_status_error(sql, "Berapa jumlah penjualan tahun 2025?", _skema_penjualan(engine))
    assert (hasil is None) is lolos, hasil


@pytest.mark.parametrize("engine", ENGINE)
def test_pesan_transaksi_valid_memakai_nama_fisik_sumber(engine):
    _, tabel, retur = SUMBER[engine]
    with source_scope({"db_engine": engine}):
        sql = f"SELECT COUNT(nomor) FROM {tabel} WHERE {RENTANG_2025} AND batal = FALSE"
        pesan = transaction_status_error(sql, "Berapa jumlah penjualan tahun 2025?", _skema_penjualan(engine))
    assert f"{tabel}.{retur}" in pesan


@pytest.mark.parametrize("engine", ENGINE)
def test_baris_batal_yang_diminta_diterima(engine):
    _, tabel, _ = SUMBER[engine]
    with source_scope({"db_engine": engine}):
        sql = f"SELECT COUNT(nomor) FROM {tabel} WHERE {RENTANG_2025} AND batal = TRUE"
        assert transaction_status_error(sql, "Berapa penjualan yang dibatalkan tahun 2025?",
                                        _skema_penjualan(engine)) is None


# --- dimensi waktu dan filter tahun -------------------------------------------------------------------------

def _bulanan(engine, ekspresi, where=RENTANG_2025):
    _, tabel, _ = SUMBER[engine]
    klausa = f" WHERE {where}" if where else ""
    return f"SELECT {ekspresi} AS bulan, SUM(hjakhir) AS omzet FROM {tabel}{klausa} GROUP BY {ekspresi}"


@pytest.mark.parametrize("engine", ENGINE)
def test_dimensi_bulan_extract_dikenali(engine):
    with source_scope({"db_engine": engine}):
        assert validate_requested_result_shape(_bulanan(engine, BULAN_EXTRACT[engine]), PERTANYAAN_BULANAN) is None


@pytest.mark.parametrize("engine", ENGINE)
def test_dimensi_bulan_potong_tanggal_dikenali(engine):
    with source_scope({"db_engine": engine}):
        assert validate_requested_result_shape(_bulanan(engine, BULAN_TRUNC[engine]), PERTANYAAN_BULANAN) is None


@pytest.mark.parametrize("engine", ENGINE)
def test_bulanan_tanpa_filter_tahun_ditolak(engine):
    with source_scope({"db_engine": engine}):
        assert validate_requested_result_shape(_bulanan(engine, BULAN_TRUNC[engine], where=None),
                                               PERTANYAAN_BULANAN)


@pytest.mark.parametrize("engine", ENGINE)
def test_filter_tahun_dengan_fungsi_tahun_diterima(engine):
    with source_scope({"db_engine": engine}):
        sql = _bulanan(engine, BULAN_EXTRACT[engine], where=TAHUN_SAMA_DENGAN[engine])
        assert validate_requested_result_shape(sql, PERTANYAAN_BULANAN) is None


@pytest.mark.parametrize("engine", ENGINE)
def test_filter_tahun_dengan_literal_tanggal_bertipe_diterima(engine):
    awal, akhir = (TANGGAL_LITERAL[engine].format(t) for t in ("2025-01-01", "2026-01-01"))
    with source_scope({"db_engine": engine}):
        sql = _bulanan(engine, BULAN_EXTRACT[engine], where=f"tanggal >= {awal} AND tanggal < {akhir}")
        assert validate_requested_result_shape(sql, PERTANYAAN_BULANAN) is None


# --- konteks prompt dan koreksi KB --------------------------------------------------------------------------

KOLOM_PEMBELIAN = ("nomor", "tglinvoice", "tanggal", "batal", "retur", "hpunit", "hpdpp", "hpppn")
TABEL_PEMBELIAN = {"postgresql": "untt_pembelian", "mysql": "UntT_Pembelian", "sqlserver": "UntT_Pembelian",
                   "clickhouse": "UntT_Pembelian"}


@pytest.mark.parametrize("engine", ENGINE)
def test_definisi_resmi_masuk_prompt_pada_nama_berhuruf_campuran(engine):
    skema = {"tables": {TABEL_PEMBELIAN[engine]: {"columns": [{"name": c} for c in KOLOM_PEMBELIAN]}}}
    with source_scope({"db_engine": engine}):
        item = runtime_kb_items(skema, {})
    assert any(i["id"].startswith("definition:") and "pembelian unit dealer" in i["id"] for i in item)


@pytest.mark.parametrize("engine", ENGINE)
def test_koreksi_kb_membuang_catatan_kolom_yang_tidak_ada(engine):
    _, tabel, retur = SUMBER[engine]
    with source_scope({"db_engine": engine}):
        hasil = correct_tenant_kb({"catatan_kolom": {"untt_penjualan.hjpokok": "harga pokok"}},
                                  _skema_penjualan(engine))
    assert "untt_penjualan.hjpokok" not in hasil["catatan_kolom"]


# --- katalog runtime ----------------------------------------------------------------------------------------

class _PoolPalsu:
    def __init__(self, dataset, metrik):
        self.dataset, self.metrik = dataset, metrik

    async def fetchval(self, sql, *a):
        return True

    async def fetchrow(self, sql, *a):
        return {"jumlah_dataset": 1, "ubah_dataset": "t1", "jumlah_metrik": 1, "ubah_metrik": "t1"}

    async def fetch(self, sql, *a):
        return self.dataset if "FROM dataset" in sql else self.metrik


def _katalog(engine):
    dialek, tabel, retur = SUMBER[engine]
    dataset = {"id": 1, "kode": "penjualan_unit_valid", "nama": "Penjualan unit valid", "deskripsi": "",
               "sumber_sql_from": f"{tabel} p", "kolom_tanggal": "tanggal", "grain": "satu unit terjual",
               "filter_wajib": ('[{"kolom": "batal", "operator": "bukan_benar"}, '
                                f'{{"kolom": "{retur.lower()}", "operator": "bukan_benar"}}]'),
               "dimensi": "[]", "versi": 1}
    metrik = {"id": 9, "dataset_id": 1, "kode": "omzet", "nama": "Omzet", "sinonim": "[]", "deskripsi": "",
              "ekspresi": "SUM(hjakhir)", "aditif": True, "satuan": "rupiah", "versi": 1}
    kr.kosongkan_cache_katalog()
    with source_scope({"db_engine": engine}):
        return asyncio.run(kr.muat_katalog_runtime(_PoolPalsu([dataset], [metrik]), 17,
                                                   _skema_penjualan(engine)["tables"], dialek))


@pytest.fixture(autouse=True)
def _cache_katalog_bersih():
    kr.kosongkan_cache_katalog()
    yield
    kr.kosongkan_cache_katalog()


@pytest.mark.parametrize("engine", ENGINE)
def test_katalog_dimuat_pada_semua_sumber(engine):
    assert list(_katalog(engine)) == ["penjualan_unit_valid"]


@pytest.mark.parametrize("engine", ENGINE)
def test_tabel_sumber_dataset_tanpa_filter_ditolak(engine):
    dialek, tabel, _ = SUMBER[engine]
    katalog = _katalog(engine)
    with source_scope({"db_engine": engine}):
        assert kr.periksa_tabel_sumber(f"SELECT SUM(hjakhir) FROM {tabel} WHERE batal = FALSE", katalog, dialek)


@pytest.mark.parametrize("engine", ENGINE)
def test_pesan_katalog_memakai_nama_fisik_sumber(engine):
    dialek, tabel, retur = SUMBER[engine]
    katalog = _katalog(engine)
    ds = katalog["penjualan_unit_valid"]
    assert ds["tabel_sumber"] == [tabel]
    assert ds["kolom_fisik"]["retur"] == retur


@pytest.mark.parametrize("engine", ENGINE)
def test_tolakan_katalog_menyebut_syarat_wajib_dengan_nama_fisik_sumber(engine):
    """Pendekatan B: model menambahkan kondisi persis dari tolakan, jadi kolom harus ditulis seperti di sumber."""
    dialek, tabel, retur = SUMBER[engine]
    katalog = _katalog(engine)
    with source_scope({"db_engine": engine}):
        alasan = kr.periksa_tabel_sumber(f"SELECT SUM(p.hjakhir) FROM {tabel} p", katalog, dialek)
        teks = kr.teks_prompt(katalog, dialek)
    assert alasan and f"COALESCE({retur}," in alasan and tabel in alasan
    assert f"COALESCE({retur}," in teks and f"sumber: {tabel} p" in teks


@pytest.mark.parametrize("engine", ENGINE)
def test_syarat_katalog_dengan_identifier_berkutip_dikenali(engine):
    """Eval #1085 kasus #95: `COALESCE(`Batal`, 0) = 0` (backtick, sesuai arahan prompt ClickHouse) ditolak."""
    import sqlglot
    dialek, tabel, _ = SUMBER[engine]
    katalog = _katalog(engine)
    with source_scope({"db_engine": engine}):
        kosong = f"SELECT SUM(p.hjakhir) FROM {tabel} p"
        syarat = kr.periksa_tabel_sumber(kosong, katalog, dialek).split("Tambahkan ke WHERE: ")[1].rstrip(".")
        berkutip = sqlglot.parse_one(f"{kosong} WHERE {syarat}", read=dialek).sql(dialect=dialek, identify=True)
        assert berkutip != f"{kosong} WHERE {syarat}"
        assert kr.periksa_tabel_sumber(berkutip, katalog, dialek) is None, berkutip


@pytest.mark.parametrize("engine", ENGINE)
def test_rujukan_dataset_di_metadata_diterjemahkan_ke_nama_fisik(engine):
    from app.services.vanna_request_state import (
        RequestInterpretation, fisikkan_rujukan_dataset, interpretation_source_error,
    )
    _, tabel, retur = SUMBER[engine]
    katalog = _katalog(engine)
    asli = RequestInterpretation(domain_updates={"penjualan": {
        "fact_source": "penjualan_unit_valid", "date_source": "penjualan_unit_valid.tanggal",
        "metric_sources": {"omzet": {"source": "penjualan_unit_valid.hjakhir", "aggregation": "sum"}}}})
    with source_scope({"db_engine": engine}):
        upd = fisikkan_rujukan_dataset(asli, katalog, _skema_penjualan(engine)).domain_updates["penjualan"]
        assert upd.fact_source == tabel
        assert upd.date_source == f"{tabel}.tanggal"
        assert upd.metric_sources["omzet"].source == f"{tabel}.hjakhir"
        assert interpretation_source_error(fisikkan_rujukan_dataset(asli, katalog, _skema_penjualan(engine)),
                                           _skema_penjualan(engine)) is None


# --- kontrak bulanan fanout ---------------------------------------------------------------------------------

PERIODE_BULAN = {"postgresql": "DATE_TRUNC('month', p.tanggal)", "mysql": "DATE_FORMAT(p.tanggal, '%Y-%m')",
                 "sqlserver": "DATETRUNC(month, p.tanggal)", "clickhouse": "toStartOfMonth(p.tanggal)"}


@pytest.mark.parametrize("engine", ENGINE)
def test_kontrak_penjualan_bulanan_menerima_periode_bulan_semua_dialek(engine):
    from app.services.agen.vanna_agen import validasi_kontrak_sql
    bulan = PERIODE_BULAN[engine]
    sql = (f"SELECT {bulan} AS periode_bulan, COUNT(p.nomor) AS unit_terjual, SUM(p.hjakhir) AS total_omzet "
           f"FROM untt_penjualan p WHERE p.batal = FALSE GROUP BY {bulan}")
    with source_scope({"db_engine": engine}):
        assert validasi_kontrak_sql(sql, "sales_monthly") == {"ok": True, "reason": None}


@pytest.mark.parametrize("engine, sql, lolos", [
    ("clickhouse", "SELECT LokasiCabang AS cabang, SUM(StockAwal + Masuk - Keluar) AS sisa FROM SrvT_StockParts "
                   "WHERE Periode = '202610' GROUP BY LokasiCabang", True),   # run #1086 kasus #98
    ("postgresql", "SELECT lokasicabang, SUM(stockawal + masuk - keluar) AS sisa FROM srvt_stockparts "
                   "WHERE periode = '202610' GROUP BY lokasicabang", True),
    ("clickhouse", "SELECT SUM(StockAwal + Masuk - Keluar) AS sisa FROM SrvT_StockParts WHERE Periode = '202610'", False),
    ("clickhouse", "SELECT Kode_Parts AS cabang, SUM(StockAwal) AS s FROM SrvT_StockParts GROUP BY Kode_Parts", False),
])
def test_lokasi_cabang_stok_memenuhi_dimensi_cabang(engine, sql, lolos):
    from app.services.result_shape_guard import validate_requested_result_shape
    with source_scope({"db_engine": engine}):
        alasan = validate_requested_result_shape(sql, "Berapa sisa stok part per cabang pada periode terakhir?")
    assert (alasan is None) is lolos, alasan
