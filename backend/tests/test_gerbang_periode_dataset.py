"""Review 3.14 lengan B: gerbang periode servis mengikuti filter tahun lewat subquery dataset katalog.

Eval #583/#584 (katalog runtime menyala): model menulis `FROM work_order_valid WHERE tanggal ...`; ekspansi dataset
menaruh `srvt_wo` di subquery dalam, filter tahun di query luar. Gerbang mewajibkan filter di SELECT yang sama
sehingga semua pertanyaan servis bertahun ditolak. Filter di luar subquery lewat-saja kini diterima; subquery yang
mengubah baris atau tanggal (agregat, GROUP BY, LIMIT, JOIN, tanggal turunan) tetap tidak diangkat.
"""
import pytest
import sqlglot
from sqlglot import exp

from app.services import katalog_definisi as kd
from app.services.katalog_runtime import katalog_dari_skema
from app.services.result_shape_guard import validate_vanna_result_shape

pytestmark = pytest.mark.contract

SKEMA = {
    "srvt_wo": {"columns": [{"name": c} for c in ["nomor", "tanggal", "batal", "nopol"]]},
    "srvt_faktur": {"columns": [{"name": c} for c in ["nomor", "tanggal", "batal", "grandtotal"]]},
}


def _katalog():
    hasil = {}
    for kode, sumber in (("work_order_valid", "srvt_wo"), ("faktur_servis_valid", "srvt_faktur")):
        d = kd.periksa_dataset({"kode": kode, "nama": kode, "grain": "satu baris", "sumber_sql_from": sumber,
                                "filter_wajib": [{"kolom": "batal", "operator": "bukan_benar"}]},
                               katalog_dari_skema(SKEMA), "postgres")
        hasil[kode] = {"id": 1, "versi": 1, "sql": kd.susun_sql_dataset(d, "postgres")}
    return hasil


def _perluas(sql, katalog):
    """Bentuk subquery dataset (dulu `perluas_rujukan`; sejak pendekatan B model menulis subquery sendiri)."""
    pohon = sqlglot.parse_one(sql, read="postgres")
    for t in list(pohon.find_all(exp.Table)):
        ds = katalog.get((t.name or "").lower())
        if ds:
            alias = t.args.get("alias") or exp.TableAlias(this=exp.to_identifier(t.name))
            t.replace(exp.Subquery(this=sqlglot.parse_one(ds["sql"], read="postgres"), alias=alias.copy()))
    return pohon.sql(dialect="postgres")


def _gerbang(sql, pertanyaan):
    diperluas = _perluas(sql, _katalog())
    return validate_vanna_result_shape(diperluas, pertanyaan, request_spec=None)


WO = "Berapa jumlah work order servis tahun 2025?"
FAKTUR = "Berapa total nilai faktur servis tahun 2025?"
RENTANG = "tanggal >= '2025-01-01' AND tanggal < '2026-01-01'"


@pytest.mark.parametrize("sql, pertanyaan", [
    (f"SELECT COUNT(w.nomor) FROM work_order_valid w WHERE w.{RENTANG.replace(' AND ', ' AND w.')}", WO),
    (f"SELECT SUM(grandtotal) FROM faktur_servis_valid WHERE {RENTANG}", FAKTUR),
    ("SELECT SUM(f.grandtotal) FROM faktur_servis_valid f WHERE EXTRACT(YEAR FROM f.tanggal) = 2025", FAKTUR),
])
def test_filter_tahun_di_luar_dataset_diterima(sql, pertanyaan):
    assert _gerbang(sql, pertanyaan) is None


@pytest.mark.parametrize("sql, pertanyaan", [
    ("SELECT COUNT(w.nomor) FROM work_order_valid w", WO),
    ("SELECT SUM(grandtotal) FROM faktur_servis_valid WHERE tanggal >= '2024-01-01' AND tanggal < '2025-01-01'",
     FAKTUR),
])
def test_dataset_tanpa_filter_tahun_yang_diminta_tetap_ditolak(sql, pertanyaan):
    assert "harus membatasi tanggal" in (_gerbang(sql, pertanyaan) or "")


@pytest.mark.parametrize("dalam", [
    "SELECT MAX(w.tanggal) AS tanggal, w.nopol FROM srvt_wo w WHERE NOT COALESCE(w.batal, false) GROUP BY w.nopol",
    "SELECT w.tanggal AS tanggal, w.nomor FROM srvt_wo w WHERE NOT COALESCE(w.batal, false) LIMIT 10",
    "SELECT w.tanggal + INTERVAL '1 year' AS tanggal, w.nomor FROM srvt_wo w WHERE NOT COALESCE(w.batal, false)",
])
def test_subquery_yang_mengubah_baris_atau_tanggal_tidak_diangkat(dalam):
    sql = f"SELECT COUNT(x.nomor) FROM ({dalam}) x WHERE x.{RENTANG.replace(' AND ', ' AND x.')}"
    assert "harus membatasi tanggal WO" in (validate_vanna_result_shape(sql, WO, request_spec=None) or "")


def test_filter_langsung_pada_tabel_sumber_tetap_diterima():
    sql = ("SELECT COUNT(w.nomor) FROM srvt_wo w WHERE NOT COALESCE(w.batal, false) "
           f"AND w.{RENTANG.replace(' AND ', ' AND w.')}")
    assert validate_vanna_result_shape(sql, WO, request_spec=None) is None
