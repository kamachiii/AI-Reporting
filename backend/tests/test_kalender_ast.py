"""Kalender kanonik (Fase 1.3): grain dan filter tahun dibaca dari AST, sama di semua dialek."""
import pytest

from app.services.database_source import source_scope
from app.services.kalender_ast import (
    batas_tanggal, bentuk_kalender, bentuk_kalender_kolom, grain_ekspresi, sama_dengan_tahun,
)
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
