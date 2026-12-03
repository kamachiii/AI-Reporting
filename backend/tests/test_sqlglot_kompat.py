"""Review 3.2: kontrak kompatibilitas sqlglot 30 (dari 26) untuk gerbang SQL dan bukti jawaban.

Perbedaan sqlglot 30 yang menggeser makna tanpa galat dikunci di sini (lihat `app/services/sqlglot_kompat.py` dan
`app/services/native_sql_dialect.py`). Diferensial verifier pada 2606 SQL audit (PROGRES §3gu) dipakai untuk
menemukan perbedaan; tes ini menjaga supaya perbedaan itu tidak kembali.
"""
from __future__ import annotations

import pytest
import sqlglot
from sqlglot import exp

import app  # noqa: F401  (memasang normalisasi parser)
from app.services.database_source import source_scope
from app.services.native_sql_dialect import FUNGSI_TETAP_ANONIM, parser_dialect, render_dialect
from app.services.sql_guard import verify_sql
from app.services.sqlglot_kompat import fungsi_peringkat, lineage, normalkan_negasi

pytestmark = pytest.mark.contract

SKEMA = {"tables": {
    "untt_penjualan": {"columns": [{"name": c, "type": t} for c, t in [
        ("nomor", "text"), ("tanggal", "date"), ("hjakhir", "numeric"), ("batal", "boolean"), ("nama", "text")]]},
    "untt_pembelian": {"columns": [{"name": c, "type": t} for c, t in [("nomor", "text"), ("hpunit", "numeric")]]},
}}
ENGINE = {"postgres": "postgresql", "mysql": "mysql", "tsql": "sqlserver", "clickhouse": "clickhouse"}


def test_versi_sqlglot_yang_dikunci_adalah_major_30():
    assert sqlglot.__version__.split(".")[0] == "30"


@pytest.mark.parametrize("teks,kelas", [
    ("a IS NOT NULL", exp.Is), ("a NOT LIKE 'x'", exp.Like), ("a NOT ILIKE 'x'", exp.ILike)])
def test_negasi_predikat_selalu_berbentuk_not_seperti_sqlglot_26(teks, kelas):
    where = sqlglot.parse_one(f"SELECT 1 FROM t WHERE {teks}", read="postgres").args["where"].this
    assert isinstance(where, exp.Not) and isinstance(where.this, kelas)
    assert not where.this.args.get("negate")
    assert isinstance(sqlglot.parse_one(teks), exp.Not)
    assert isinstance(exp.condition(teks), exp.Not)


def test_negasi_dirender_sama_dengan_sql_final_lama():
    sql = "SELECT 1 FROM t WHERE a IS NOT NULL AND b NOT LIKE 'x' AND c NOT ILIKE 'y'"
    assert sqlglot.parse_one(sql, read="postgres").sql(dialect="postgres") == (
        "SELECT 1 FROM t WHERE NOT a IS NULL AND NOT b LIKE 'x' AND NOT c ILIKE 'y'")


def test_normalkan_negasi_idempoten_dan_menangani_akar():
    node = exp.Like(this=exp.column("a"), expression=exp.Literal.string("x"), negate=True)
    hasil = normalkan_negasi(node)
    assert isinstance(hasil, exp.Not) and not hasil.this.args.get("negate")
    assert normalkan_negasi(hasil) is hasil


def test_not_ilike_tasklist_tidak_dianggap_filter_paket():
    """Tanpa normalisasi, `NOT ILIKE '%20K%'` lolos sebagai pembatas paket 20K (dibuktikan di PROGRES §3gu)."""
    from app.services.result_shape_guard import validate_vanna_result_shape
    q = "bandingkan total kunjungan servis paket 20K tahun 2024"
    sql = ("SELECT COUNT(DISTINCT w.nomor) AS kunjungan FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo=w.nomor "
           "WHERE NOT w.batal AND w.tanggal>='2024-01-01' AND w.tanggal<'2025-01-01' "
           "AND d.nama_tasklist ILIKE '%20K%'")
    assert validate_vanna_result_shape(sql, q) is None
    assert validate_vanna_result_shape(sql.replace("ILIKE", "NOT ILIKE"), q)


def test_lineage_tanpa_skema_dan_alias_group_by_order_by():
    pohon = sqlglot.parse_one("SELECT EXTRACT(YEAR FROM tanggal) AS tahun, COUNT(nomor) AS n FROM untt_penjualan "
                              "GROUP BY tahun ORDER BY tahun", read="clickhouse")
    daun = [(n.name, type(n.expression).__name__) for n in lineage("n", pohon, dialect="clickhouse").walk()]
    assert ("untt_penjualan.nomor", "Table") in daun


def test_lineage_dengan_sources_tetap_mencapai_tabel_fisik():
    pohon = sqlglot.parse_one("WITH a AS (SELECT nomor AS model, SUM(hpunit) AS amount FROM untt_pembelian "
                              "GROUP BY nomor) SELECT model, SUM(amount) AS score FROM a GROUP BY model "
                              "ORDER BY score DESC", read="postgres")
    sumber = {c.alias: c.this for c in pohon.find_all(exp.CTE)}
    daun = [(n.name, type(n.expression).__name__)
            for n in lineage("score", pohon, sources=sumber, dialect="postgres").walk()]
    assert ("untt_pembelian.hpunit", "Table") in daun


@pytest.mark.parametrize("dialek,sql,nama", [
    ("tsql", "SELECT TOP 10 [nama] AS m FROM dbo.models", "models.nama"),
    ("mysql", "SELECT m.`nama` AS m FROM fixture.models m", "m.nama"),
    ("postgres", 'SELECT m."Nama" AS m FROM public.models m', 'm."Nama"'),
])
def test_nama_node_lineage_tanpa_quote_berlebih(dialek, sql, nama):
    pohon = sqlglot.parse_one(sql, read=dialek)
    assert [n.name for n in lineage("m", pohon, dialect=dialek).walk()][-1] == nama


@pytest.mark.parametrize("sql,harapan", [
    ("SELECT ROW_NUMBER() OVER (ORDER BY a) FROM t", "row_number"),
    ("SELECT RANK() OVER (ORDER BY a) FROM t", "rank"),
    ("SELECT DENSE_RANK() OVER (ORDER BY a) FROM t", "dense_rank"),
    ("SELECT RANK(a) OVER (ORDER BY a) FROM t", None),
])
def test_fungsi_peringkat_dikenali_lintas_versi(sql, harapan):
    window = sqlglot.parse_one(sql, read="postgres").selects[0]
    assert fungsi_peringkat(window.this) == harapan
    assert fungsi_peringkat(exp.Anonymous(this="RANK", expressions=[])) == "rank"


@pytest.mark.parametrize("dialek", sorted(FUNGSI_TETAP_ANONIM))
def test_fungsi_baru_sqlglot_30_tetap_anonim_di_dialek_platform(dialek):
    for nama in FUNGSI_TETAP_ANONIM[dialek]:
        pohon = sqlglot.parse_one(f"SELECT {nama.lower()}(a, b) FROM t",
                                  read=parser_dialect(dialek, engine=ENGINE[dialek]))
        assert isinstance(pohon.selects[0], exp.Anonymous), (dialek, nama)


def test_ejaan_fungsi_clickhouse_dipertahankan_saat_render():
    d = parser_dialect("clickhouse", engine="clickhouse")
    sql = "SELECT toStartOfMonth(tanggal) AS b FROM t"
    assert sqlglot.parse_one(sql, read=d).sql(dialect=render_dialect("clickhouse", engine="clickhouse")) == sql


@pytest.mark.parametrize("sql,lolos", [
    ("SELECT RANK() OVER (ORDER BY hjakhir) AS r FROM untt_penjualan", True),
    ("SELECT DENSE_RANK() OVER (ORDER BY hjakhir) AS r FROM untt_penjualan", True),
    ("SELECT RANK(hjakhir) OVER (ORDER BY hjakhir) AS r FROM untt_penjualan", False),
    ("SELECT replace(nama, ' ', '-') FROM untt_penjualan", True),
    ("SELECT btrim(nama) FROM untt_penjualan", True),
    ("SELECT make_date(2025, 1, 1) FROM untt_penjualan", False),
    ("SELECT NTILE(4) OVER (ORDER BY hjakhir) FROM untt_penjualan", False),
    ("SELECT pg_sleep(1) FROM untt_penjualan", False),
])
def test_kosakata_profil_tidak_berubah_karena_parser_baru(sql, lolos):
    with source_scope({"db_engine": "postgresql"}):
        assert verify_sql(sql, SKEMA)["ok"] is lolos, sql


def test_round_avg_postgres_dirender_dengan_cast_decimal():
    """Satu-satunya perubahan teks SQL final pada diferensial audit; baris hasil dibuktikan identik (§3gu)."""
    with source_scope({"db_engine": "postgresql"}):
        v = verify_sql("SELECT ROUND(AVG(hjakhir), 0) AS r FROM untt_penjualan", SKEMA)
    assert v["ok"] and "ROUND(CAST(AVG(hjakhir) AS DECIMAL), 0)" in v["detail"]["final_sql"]
