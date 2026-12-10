"""Tiga pesan tolakan paling sering (korpus TST_01, 66 dari 82 yang buram) kini menyebut perbaikan konkret."""
import pytest

from app.services import pesan_gerbang as pg
from app.services.database_source import source_scope
from app.services.mutu_pesan_gerbang import bisa_ditindaklanjuti

SQL = "SELECT SUM(hpunit) FROM untt_pembelian WHERE tglinvoice >= '2024-01-01'"
FUNGSI_TAHUN = {"postgresql": "EXTRACT(YEAR FROM tglinvoice)", "clickhouse": "toYear(tglinvoice)",
                "mysql": "YEAR(tglinvoice)", "sqlserver": "YEAR(tglinvoice)"}


@pytest.mark.parametrize("engine", list(FUNGSI_TAHUN))
def test_pesan_bisa_ditindaklanjuti_dan_memakai_dialek_sumber(engine):
    with source_scope({"db_engine": engine}):
        pesan = [pg.ranking_belum_diterapkan(5), pg.perbandingan_tahun(["2024", "2025"], SQL), pg.dimensi_bulan(SQL)]
    # Pertanyaan tanpa angka: subjek konkret harus datang dari pesan itu sendiri.
    assert all(bisa_ditindaklanjuti(p, SQL, "bandingkan pembelian") for p in pesan), pesan
    assert FUNGSI_TAHUN[engine] in pesan[1] and FUNGSI_TAHUN[engine] in pesan[2]
    assert pesan[0].startswith("Ranking 5 yang diminta belum diterapkan")  # audit mencocokkan awal kalimat
    assert ("TOP 5" if engine == "sqlserver" else "LIMIT 5") in pesan[0]


def test_tanpa_kolom_tanggal_memakai_nama_umum():
    with source_scope({"db_engine": "postgresql"}):
        assert "EXTRACT(MONTH FROM tanggal)" in pg.dimensi_bulan("SELECT COUNT(*) FROM srvt_wo")
