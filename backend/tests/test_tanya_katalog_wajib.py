"""Tahap 3 (10 Des 2026): angka dari dataset katalog wajib lewat tanya_katalog, dengan satu pintu keluar."""
import pytest

from app.core.config import settings
from app.services import jawaban_katalog
from app.services.katalog_tanya import TanyaKatalogArgs, susun_sql, wajib_lewat_tanya

from tests.test_katalog_tanya import _katalog

pytestmark = pytest.mark.contract

AGREGAT = ("SELECT EXTRACT(MONTH FROM tanggal) AS bulan, SUM(hjakhir) AS omzet FROM untt_penjualan "
           "WHERE COALESCE(batal, FALSE) = FALSE AND COALESCE(retur, FALSE) = FALSE "
           "AND tanggal >= '2025-01-01' AND tanggal < '2026-01-01' GROUP BY 1 ORDER BY omzet DESC LIMIT 1")
SAH = "COALESCE(batal, FALSE) = FALSE AND COALESCE(retur, FALSE) = FALSE"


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
    # Asap #1233: kebalikan syarat wajib ("yang dibatalkan") bukan populasi dataset.
    "SELECT COUNT(nomor) FROM untt_penjualan WHERE COALESCE(batal, FALSE) = TRUE AND tanggal >= '2025-01-01'",
    f"SELECT SUM(hjakhir) FROM untt_penjualan WHERE COALESCE(batal, FALSE) = FALSE",            # syarat tidak lengkap
    # Asap #1233: Januari 2024 vs Januari 2025, periode tak bersebelahan.
    f"SELECT EXTRACT(YEAR FROM tanggal), SUM(hjakhir) FROM untt_penjualan WHERE {SAH} AND ((tanggal >= '2024-01-01' "
    "AND tanggal < '2024-02-01') OR (tanggal >= '2025-01-01' AND tanggal < '2025-02-01')) GROUP BY 1",
    f"SELECT SUM(hjakhir) FROM untt_penjualan WHERE {SAH} AND EXTRACT(MONTH FROM tanggal) = 1",  # bukan rentang
    f"SELECT SUM(hjakhir) FROM untt_penjualan WHERE {SAH} AND hjakhir > 100000000",              # filter kolom lain
    f"SELECT nomor, SUM(hjakhir) FROM untt_penjualan WHERE {SAH} GROUP BY nomor",                # kelompok bukan dimensi
    # Kolom agregat yang bukan satu metrik katalog utuh: penyusun tidak bisa menulisnya, jadi pengalihan membuangnya.
    f"SELECT SUM(hjakhir) / NULLIF(COUNT(nomor), 0) AS rata FROM untt_penjualan WHERE {SAH}",   # rasio dua metrik
    f"SELECT SUM(hjakhir) AS omzet, SUM(hjakhir) / COUNT(nomor) AS rata FROM untt_penjualan WHERE {SAH}",
    f"SELECT AVG(hjakhir) FROM untt_penjualan WHERE {SAH}",                                      # agregat lain
    f"SELECT MAX(hjakhir) FROM untt_penjualan WHERE {SAH}",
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


@pytest.mark.parametrize("sql", [
    f"SELECT SUM(hjakhir) AS omzet FROM untt_penjualan WHERE {SAH} AND tanggal BETWEEN '2024-01-01' AND '2024-12-31'",
    f"SELECT kode_salesman, SUM(hjakhir) FROM untt_penjualan WHERE {SAH} AND kode_salesman IN ('S1', 'S2') "
    "GROUP BY kode_salesman",
    f"SELECT EXTRACT(YEAR FROM tanggal) AS tahun, COUNT(nomor) FROM untt_penjualan WHERE "
    "tanggal >= DATE '2021-01-01' AND COALESCE(retur, FALSE) = FALSE AND batal IS NOT TRUE GROUP BY tahun",
])
def test_bentuk_yang_bisa_disusun_ditolak(sql):
    assert _cek(sql) is not None


class _Args:
    def __init__(self, sql):
        self.sql = sql


def _alihkan(sql, tanya=None):
    from app.services.vanna_context import request_context
    timing, args = {}, _Args(sql)
    spec = request_context(tanya, tanya) if tanya else None
    alasan = wajib_lewat_tanya(sql, _katalog("postgresql"), timing, "postgres", "run_sql", "answer", spec, args)
    return alasan, args.sql, timing


def test_sql_bebas_setara_katalog_dialihkan_tanpa_putaran_model():
    # Asap #1322 kasus 16: SQL benar ditolak, model berputar sampai enam panggilan.
    sql = (f"SELECT COUNT(*) AS jumlah_unit, SUM(hjakhir) AS total_omzet FROM untt_penjualan WHERE {SAH} "
           "AND tanggal >= '2025-01-01' AND tanggal < '2026-01-01'")
    alasan, baru, timing = _alihkan(sql)
    assert alasan is None and baru != sql
    assert "COUNT(nomor) AS jumlah_unit" in baru and "COALESCE(SUM(hjakhir), 0) AS omzet" in baru
    assert timing["tanya_katalog_dialihkan"] == 1 and timing["tanya_katalog"] == 1
    assert jawaban_katalog.jalur_jawaban(baru + " LIMIT 500",
                                         {k: v for k, v in timing.items() if not k.startswith("_")}) == "katalog"


def test_ranking_bulanan_dialihkan_dengan_urut_dan_batas():
    alasan, baru, timing = _alihkan(AGREGAT)
    assert alasan is None and "tanya_katalog_dialihkan" in timing
    jejak = next(iter(timing["_hasil_tanya_katalog"].values()))["args"]
    assert (jejak["dimensi"], jejak["urut"], jejak["batas"], jejak["menurun"]) == (["bulan"], "omzet", 1, True)
    assert (jejak["dari"], jejak["sampai"]) == ("2025-01-01", "2026-01-01")


@pytest.mark.parametrize("sql", [
    # Agregat di luar metrik katalog (AVG) tidak lagi ditolak: lihat test_bentuk_yang_tidak_bisa_disusun_tetap_boleh.
    # batas bawah eksklusif tidak punya padanan isian
    f"SELECT SUM(hjakhir) FROM untt_penjualan WHERE {SAH} AND tanggal > '2025-01-01'",
])
def test_yang_tidak_terpetakan_pasti_tetap_ditolak(sql):
    alasan, baru, timing = _alihkan(sql)
    assert alasan and "tanya_katalog" in alasan and baru == sql and "tanya_katalog_dialihkan" not in timing


def test_lte_tanggal_menjadi_batas_eksklusif_hari_berikut():
    from app.services.katalog_tanya import isian_dari_sql
    import sqlglot
    pohon = sqlglot.parse_one(f"SELECT SUM(hjakhir) FROM untt_penjualan WHERE {SAH} AND tanggal BETWEEN "
                              "'2025-01-01' AND '2025-12-31'", read="postgres")
    isian = isian_dari_sql(pohon, "penjualan_unit_valid", _katalog("postgresql")["penjualan_unit_valid"], "postgres")
    assert (isian["dari"], isian["sampai"], isian["metrik"]) == ("2025-01-01", "2026-01-01", ["omzet"])
