"""Kalender kanonik (Fase 1.3): grain dan filter tahun dibaca dari AST, sama di semua dialek."""
import pytest

from app.services.database_source import source_scope
from app.services.kalender_ast import (
    batas_tanggal, bentuk_kalender, bentuk_kalender_kolom, grain_ekspresi, literal_tanggal, sama_dengan_tahun,
)
from app.services.result_shape_guard import purchase_semantics_error
from app.services.sql_analysis import parse_analysis

pytestmark = pytest.mark.contract


def _ekspresi(engine, teks):
    with source_scope({"db_engine": engine}):
        return parse_analysis(f"SELECT {teks} FROM t").expressions[0]


def _where(engine, teks):
    with source_scope({"db_engine": engine}):
        return parse_analysis(f"SELECT 1 FROM t p WHERE {teks}").args["where"].this


@pytest.mark.parametrize("engine,teks", [
    ("postgresql", "EXTRACT(MONTH FROM tanggal)"), ("postgresql", "DATE_PART('month', tanggal)"),
    ("mysql", "MONTH(tanggal)"), ("sqlserver", "MONTH(tanggal)"), ("sqlserver", "DATEPART(mm, tanggal)"),
    ("clickhouse", "toMonth(tanggal)"),
])
def test_nomor_bulan_adalah_ekstrak_bulan(engine, teks):
    assert bentuk_kalender(_ekspresi(engine, teks)) == {("ekstrak", "month")}


@pytest.mark.parametrize("engine,teks", [
    ("postgresql", "DATE_TRUNC('month', tanggal)"), ("postgresql", "TO_CHAR(tanggal, 'YYYY-MM')"),
    ("mysql", "DATE_FORMAT(tanggal, '%Y-%m')"), ("sqlserver", "DATETRUNC(month, tanggal)"),
    ("clickhouse", "toStartOfMonth(tanggal)"), ("clickhouse", "toYYYYMM(tanggal)"),
])
def test_awal_bulan_adalah_potong_bulan(engine, teks):
    assert bentuk_kalender(_ekspresi(engine, teks)) == {("potong", "month")}


def test_grain_lain_dan_bukan_kalender():
    assert grain_ekspresi(_ekspresi("clickhouse", "toStartOfQuarter(tanggal)")) == {"quarter"}
    assert grain_ekspresi(_ekspresi("postgresql", "SUM(hjakhir)")) == set()


def test_kolom_sumber_dilaporkan_tanpa_cast_dan_pembungkus():
    assert bentuk_kalender_kolom(_ekspresi("sqlserver", "MONTH(CAST(w.tanggal AS DATE))")) == {
        ("ekstrak", "month", "w", "tanggal")}


@pytest.mark.parametrize("engine,teks", [
    ("postgresql", "EXTRACT(YEAR FROM p.tanggal) = 2025"), ("postgresql", "2025 = EXTRACT(YEAR FROM p.tanggal)"),
    ("mysql", "YEAR(p.tanggal) = 2025"), ("sqlserver", "YEAR(p.tanggal) = 2025"),
    ("sqlserver", "DATEPART(year, p.tanggal) = 2025"), ("clickhouse", "toYear(p.tanggal) = 2025"),
    ("postgresql", "DATE_TRUNC('year', p.tanggal) = '2025-01-01'"),
])
def test_filter_tahun_dikenali(engine, teks):
    assert sama_dengan_tahun(_where(engine, teks), "2025")


@pytest.mark.parametrize("teks", ["YEAR(p.tanggal) = 2024", "MONTH(p.tanggal) = 2025", "YEAR(p.tanggal) > 2025"])
def test_filter_tahun_lain_tidak_dikenali(teks):
    assert not sama_dengan_tahun(_where("mysql", teks), "2025")


@pytest.mark.parametrize("engine,teks,harapan", [
    ("postgresql", "p.tanggal >= '2025-01-01'", ("gte", "p", "tanggal", "2025-01-01")),
    ("postgresql", "p.tanggal < DATE '2026-01-01'", ("lt", "p", "tanggal", "2026-01-01")),
    ("sqlserver", "p.tanggal < CAST('2026-01-01' AS DATE)", ("lt", "p", "tanggal", "2026-01-01")),
    ("clickhouse", "p.tanggal >= toDate('2025-01-01')", ("gte", "p", "tanggal", "2025-01-01")),
    ("clickhouse", "p.tanggal < toDateTime('2026-01-01 00:00:00')", ("lt", "p", "tanggal", "2026-01-01")),
    ("mysql", "'2025-01-01' <= p.tanggal", ("gte", "p", "tanggal", "2025-01-01")),
])
def test_batas_tanggal(engine, teks, harapan):
    assert batas_tanggal(_where(engine, teks)) == harapan


@pytest.mark.parametrize("teks,harapan", [
    ("2023-01-01", "2023-01-01"), ("2023-01-01 00:00:00", "2023-01-01"), ("2023-01-01T00:00:00", "2023-01-01"),
    ("2023-01-01 00:00:00.000", "2023-01-01"), (" 2023-01-01 ", "2023-01-01"),
    ("2023-01-01 12:00:00", None), ("2023-01-01 00:00:01", None), ("2023", None), ("", None), (None, None),
])
def test_literal_tanggal_hanya_menerima_tengah_malam(teks, harapan):
    assert literal_tanggal(teks) == harapan


@pytest.mark.parametrize("engine", ["postgresql", "mysql", "sqlserver", "clickhouse"])
@pytest.mark.parametrize("bawah,atas,lolos", [
    ("2023-01-01", "2024-01-01", True),
    ("2023-01-01 00:00:00", "2024-01-01 00:00:00", True),
    ("2023-01-01 06:00:00", "2024-01-01 00:00:00", False),
    ("2023-02-01 00:00:00", "2024-01-01 00:00:00", False),
])
def test_periode_pembelian_menerima_batas_tengah_malam(engine, bawah, atas, lolos):
    """Audit LCL_CH_02: model ClickHouse menulis batas '2023-01-01 00:00:00'; itu sama dengan tanggal 2023-01-01."""
    sql = ("SELECT EXTRACT(YEAR FROM tglinvoice) AS tahun, COUNT(*) AS jumlah FROM untt_pembelian "
           f"WHERE tglinvoice >= '{bawah}' AND tglinvoice < '{atas}' AND batal = false AND retur = false "
           "GROUP BY 1")
    with source_scope({"db_engine": engine}):
        hasil = purchase_semantics_error(sql, "Pembelian tahun 2023")
    assert (hasil is None) is lolos, hasil


def test_todatetime64_literal_dengan_presisi_menjadi_cast():
    """Eval LCL_CH_02: toDateTime64('2023-01-01 00:00:00', 3) adalah batas literal, bukan ekspresi asing."""
    with source_scope({"db_engine": "clickhouse"}):
        sql = ("SELECT COUNT(nomor) AS n FROM UntT_Pembelian WHERE tglinvoice >= toDateTime64('2023-01-01 00:00:00', 3) "
               "AND tglinvoice < toDateTime64('2024-01-01 00:00:00', 3) AND batal = false AND Retur = false")
        assert purchase_semantics_error(sql, "Berapa jumlah transaksi pembelian unit tahun 2023?") is None
        pohon = parse_analysis("SELECT 1 FROM t WHERE d >= toDateTime64('2023-01-01 00:00:00', 3, 'Asia/Jakarta')")
        assert "toDateTime64" in pohon.sql("clickhouse")  # argumen zona waktu tidak diratakan
