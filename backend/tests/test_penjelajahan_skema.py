"""Tolakan penjelajahan skema memuat skema role (asap #1322/#1330); verifier tetap menolak."""
import pytest

from app.services.penjelajahan_skema import balasan
from app.services.sql_guard import verify_sql

pytestmark = pytest.mark.contract

SKEMA = {"tables": {
    "untt_penjualan": {"columns": [{"name": "nomor"}, {"name": "tanggal"}, {"name": "hjakhir"}, {"name": "batal"}]},
    "untt_pembelian": {"columns": [{"name": "nomor"}, {"name": "hpunit"}]},
    "glbm_rahasia": {"columns": [{"name": "gaji"}]},
}}

# SQL persis dari audit 20360 dan 20355.
KOLOM = "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'untt_penjualan' ORDER BY ordinal_position"
TABEL = ("SELECT table_schema, table_name FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog',"
         "'information_schema') AND (table_name ILIKE '%penjualan%' OR table_name ILIKE '%jual%') ORDER BY 1, 2")


def test_verifier_tetap_menolak_katalog_sistem():
    assert not verify_sql(KOLOM, SKEMA)["ok"]


def test_daftar_kolom_tabel_yang_dicari():
    teks = balasan(KOLOM, SKEMA)
    assert "Kolom untt_penjualan: nomor, tanggal, hjakhir, batal." in teks and "tidak perlu" in teks


def test_pencarian_tabel_mengembalikan_tabel_diizinkan_yang_cocok():
    teks = balasan(TABEL, SKEMA)
    assert "Tabel diizinkan yang cocok: untt_penjualan." in teks and "pembelian" not in teks


def test_tabel_dilarang_kb_tidak_terpampang():
    sql = "SELECT column_name FROM information_schema.columns WHERE table_name = 'glbm_rahasia'"
    teks = balasan(sql, SKEMA, kb_forbidden=["glbm_rahasia"])
    assert "gaji" not in teks and "tidak ada di skema yang diizinkan" in teks
    assert "glbm_rahasia" not in balasan("SELECT * FROM information_schema.tables", SKEMA, ["glbm_rahasia"])


def test_bukan_penjelajahan_tidak_menambah_apa_pun():
    assert balasan("SELECT SUM(hjakhir) FROM untt_penjualan", SKEMA) is None
