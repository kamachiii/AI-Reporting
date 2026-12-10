"""'yang <flag>' berarti saring, bukan kelompokkan per flag (eval TST_01 kasus 44, run #1109)."""
import pytest

from app.services.database_source import source_scope
from app.services.gerbang_flag import flag_dikelompokkan_error

TANYA = "Berapa jumlah tipe kendaraan yang aktif?"


@pytest.mark.parametrize("engine", ["postgresql", "clickhouse"])
@pytest.mark.parametrize("sql, ditolak", [
    ("SELECT aktif, COUNT(*) AS jumlah_tipe FROM untm_tipe GROUP BY aktif ORDER BY aktif", True),  # run #1109
    ("SELECT COUNT(kode) AS jumlah_tipe FROM untm_tipe WHERE COALESCE(aktif, FALSE)", False),     # acuan
    ("SELECT aktif, COUNT(*) FROM untm_tipe WHERE aktif = TRUE GROUP BY aktif", False),            # disaring
    ("SELECT COUNT(*) FILTER (WHERE aktif) AS aktif, COUNT(*) AS semua FROM untm_tipe", False),    # tanpa GROUP BY
    ("SELECT kode_model, COUNT(*) FROM untm_tipe WHERE aktif GROUP BY kode_model", False),
])
def test_kelompok_per_flag_yang_diminta_ditolak(engine, sql, ditolak):
    with source_scope({"db_engine": engine}):
        assert bool(flag_dikelompokkan_error(sql, TANYA)) is ditolak


@pytest.mark.parametrize("tanya", [
    "Berapa jumlah tipe kendaraan yang aktif dan yang tidak aktif?",
    "Bandingkan tipe kendaraan yang aktif dengan yang nonaktif",
    "Berapa jumlah tipe kendaraan per status aktif?",
    "Tampilkan jumlah tipe kendaraan",
])
def test_perbandingan_status_atau_tanpa_frasa_yang_tidak_ditolak(tanya):
    with source_scope({"db_engine": "postgresql"}):
        assert flag_dikelompokkan_error("SELECT aktif, COUNT(*) FROM untm_tipe GROUP BY aktif", tanya) is None


def test_pesan_menyebut_kolom_fisik_untuk_diperbaiki():
    with source_scope({"db_engine": "clickhouse"}):
        pesan = flag_dikelompokkan_error("SELECT Aktif, count() FROM UntM_Tipe GROUP BY Aktif", TANYA)
    assert "WHERE pada kolom Aktif" in pesan


def test_pesan_lolos_kriteria_bisa_ditindaklanjuti():
    from app.services.mutu_pesan_gerbang import bisa_ditindaklanjuti
    sql = "SELECT aktif, COUNT(*) FROM untm_tipe GROUP BY aktif"
    with source_scope({"db_engine": "postgresql"}):
        assert bisa_ditindaklanjuti(flag_dikelompokkan_error(sql, TANYA), sql, TANYA)
