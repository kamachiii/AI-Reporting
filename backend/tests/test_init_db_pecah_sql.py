"""Splitter migrasi: titik koma di literal, identifier, komentar, dan dollar-quote tidak memecah statement.

Dulu init_db memakai split(";") sehingga migrasi 036 (titik koma di literal COMMENT) gagal pada instalasi baru.
"""
from pathlib import Path

import pytest

from init_db import pecah_sql


def test_titik_koma_di_literal_tidak_memecah():
    sql = "COMMENT ON COLUMN t.c IS 'a; b';\nSELECT 1;"
    assert pecah_sql(sql) == ["COMMENT ON COLUMN t.c IS 'a; b'", "SELECT 1"]


def test_kutip_ganda_escape_dan_identifier():
    sql = "SELECT 'it''s; ok', \"kol;om\" FROM x; SELECT 2"
    assert pecah_sql(sql) == ["SELECT 'it''s; ok', \"kol;om\" FROM x", "SELECT 2"]


def test_komentar_baris_dan_blok():
    sql = "-- catatan; bukan statement\nSELECT 1; /* blok; juga */ SELECT 2;"
    assert pecah_sql(sql) == ["-- catatan; bukan statement\nSELECT 1", "/* blok; juga */ SELECT 2"]


def test_dollar_quote_dan_parameter():
    sql = "DO $$ BEGIN PERFORM 1; END $$;\nCREATE FUNCTION f() RETURNS int AS $fn$ SELECT 1; $fn$ LANGUAGE sql;\nSELECT $1"
    hasil = pecah_sql(sql)
    assert len(hasil) == 3 and hasil[0].endswith("END $$") and hasil[2] == "SELECT $1"


def test_komentar_saja_dibuang():
    assert pecah_sql("-- hanya komentar\n;\n  ;SELECT 1") == ["SELECT 1"]


@pytest.mark.parametrize("berkas", sorted((Path(__file__).resolve().parents[1] / "sql" / "migrations").glob("0*.sql")),
                         ids=lambda p: p.name)
def test_setiap_migrasi_terpecah_tanpa_literal_terbuka(berkas):
    for stmt in pecah_sql(berkas.read_text(encoding="utf-8").replace("\r\n", "\n")):
        tanpa_komentar = "\n".join(b for b in stmt.splitlines() if not b.lstrip().startswith("--"))
        assert tanpa_komentar.count("'") % 2 == 0, (berkas.name, stmt[:120])


def test_checksum_migrasi_sama_untuk_crlf_dan_lf_tetapi_beda_untuk_isi():
    """Review 3.1: checkout Windows (CRLF) dan CI Linux (LF) menghasilkan checksum yang sama."""
    from init_db import checksum_migrasi
    assert checksum_migrasi("SELECT 1;\r\nSELECT 2;\r\n") == checksum_migrasi("SELECT 1;\nSELECT 2;\n")
    assert checksum_migrasi("SELECT 1;\n") != checksum_migrasi("SELECT 2;\n")
