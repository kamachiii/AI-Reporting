"""Tahap 3 (10 Des 2026): angka dari dataset katalog wajib lewat tanya_katalog, dengan satu pintu keluar."""
import pytest

from app.core.config import settings
from app.services import jawaban_katalog
from app.services.katalog_tanya import TanyaKatalogArgs, susun_sql, wajib_lewat_tanya

from tests.test_katalog_tanya import _katalog

pytestmark = pytest.mark.contract

AGREGAT = ("SELECT EXTRACT(MONTH FROM tanggal) AS bulan, SUM(hjakhir) AS omzet FROM untt_penjualan "
           "WHERE COALESCE(batal, FALSE) = FALSE GROUP BY 1 ORDER BY omzet DESC LIMIT 1")


@pytest.fixture(autouse=True)
def _flag(monkeypatch):
    monkeypatch.setattr(settings, "katalog_tanya_enabled", True)


def _cek(sql, timing=None, tool="run_sql", peran="answer"):
    return wajib_lewat_tanya(sql, _katalog("postgresql"), timing if timing is not None else {}, "postgres",
                             tool, peran)


def test_agregat_sql_bebas_dari_tabel_dataset_ditolak_dengan_arahan():
    alasan = _cek(AGREGAT)
    assert alasan and "tanya_katalog" in alasan and "penjualan_unit_valid" in alasan


@pytest.mark.parametrize("sql", [
    "SELECT nomor, tanggal, hjakhir FROM untt_penjualan ORDER BY tanggal DESC LIMIT 5",        # daftar baris
    "SELECT SUM(p.hjakhir) FROM untt_penjualan p JOIN glbm_customer c ON c.kode = p.kode_customer",  # JOIN
    "WITH t AS (SELECT SUM(hjakhir) AS s FROM untt_penjualan) SELECT s FROM t",                 # CTE
    "SELECT SUM(nilai) FROM srvt_faktur",                                                        # bukan dataset
])
def test_bentuk_yang_tidak_bisa_disusun_tetap_boleh(sql):
    assert _cek(sql) is None


def test_pengecualian_pendukung_tool_lain_dan_flag_mati(monkeypatch):
    assert _cek(AGREGAT, peran="supporting") is None
    assert _cek(AGREGAT, tool="diagnose_previous_result") is None
    monkeypatch.setattr(settings, "katalog_tanya_enabled", False)
    assert _cek(AGREGAT) is None


def test_pintu_keluar_setelah_penyusun_menyatakan_di_luar_cakupan():
    assert _cek(AGREGAT, {"_tanya_katalog_di_luar": True}) is None


def test_sql_susunan_tanya_katalog_sendiri_tidak_ditolak():
    katalog = _katalog("postgresql")
    args = TanyaKatalogArgs(dataset="penjualan_unit_valid", metrik=["omzet"], dimensi=["bulan"])
    sql = susun_sql(args, katalog, "postgres")
    timing: dict = {}
    jawaban_katalog.catat(timing, sql, args, katalog)
    assert _cek(sql, timing) is None and _cek(sql) is not None
