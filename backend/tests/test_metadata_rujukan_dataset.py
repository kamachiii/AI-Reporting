"""Rujukan dataset katalog di request_interpretation diterjemahkan ke tabel/kolom fisik sebelum diperiksa.

Eval #699 kasus 86 dan #721 kasus 88 (katalog nyala): model menulis `faktur_servis_valid` di metadata karena SQL-nya
memang `FROM faktur_servis_valid`; pemeriksaan sumber hanya mengenal nama fisik sehingga panggilan ditolak.
"""
import inspect

import pytest

from app.services.vanna_request_state import (
    RequestInterpretation, fisikkan_rujukan_dataset, interpretation_source_error,
)

pytestmark = pytest.mark.contract

SCHEMA = {"tables": {
    "srvt_faktur": {"columns": [{"name": "grandtotal"}, {"name": "tanggal"}, {"name": "nomor"}, {"name": "batal"}]},
    "srvt_wo": {"columns": [{"name": "nomor"}, {"name": "tanggal"}]},
}}
KATALOG = {
    "faktur_servis_valid": {"tabel_sumber": ["srvt_faktur"],
                            "kolom_fisik": {"grandtotal": "grandtotal", "tanggal": "tanggal", "nilai": "grandtotal"}},
    "wo_dan_faktur": {"tabel_sumber": ["srvt_wo", "srvt_faktur"],
                      "kolom_fisik": {"tanggal_wo": "tanggal", "grandtotal": "grandtotal"}},
}


def _interp(**domain):
    return RequestInterpretation(domain_updates={"servis": domain})


def test_rujukan_dataset_diterjemahkan_lalu_lolos_pemeriksaan_sumber():
    asli = _interp(fact_source="faktur_servis_valid", date_source="faktur_servis_valid.tanggal",
                   metric_sources={"nilai": {"source": "faktur_servis_valid.nilai", "aggregation": "sum"}})
    assert interpretation_source_error(asli, SCHEMA)  # perilaku lama: ditolak
    fisik = fisikkan_rujukan_dataset(asli, KATALOG, SCHEMA)
    upd = fisik.domain_updates["servis"]
    assert upd.fact_source == "srvt_faktur"
    assert upd.date_source == "srvt_faktur.tanggal"
    assert upd.metric_sources["nilai"].source == "srvt_faktur.grandtotal"
    assert interpretation_source_error(fisik, SCHEMA) is None
    assert asli.domain_updates["servis"].fact_source == "faktur_servis_valid"  # objek asli tidak diubah


def test_dataset_banyak_tabel_memilih_tabel_pemilik_kolom_atau_membiarkan_bila_ambigu():
    fisik = fisikkan_rujukan_dataset(
        _interp(metric_sources={"nilai": {"source": "wo_dan_faktur.grandtotal"}},
                date_source="wo_dan_faktur.tanggal_wo"), KATALOG, SCHEMA)
    upd = fisik.domain_updates["servis"]
    assert upd.metric_sources["nilai"].source == "srvt_faktur.grandtotal"
    # 'tanggal' ada di dua tabel sumber: ambigu, dibiarkan sehingga tetap ditolak.
    assert upd.date_source == "wo_dan_faktur.tanggal_wo"
    assert interpretation_source_error(fisik, SCHEMA)
    # fact_source untuk dataset dua tabel juga ambigu.
    assert fisikkan_rujukan_dataset(_interp(fact_source="wo_dan_faktur"), KATALOG, SCHEMA) \
        .domain_updates["servis"].fact_source == "wo_dan_faktur"


@pytest.mark.parametrize("sumber", ["faktur_servis_valid.rahasia", "bukan_dataset.grandtotal",
                                    "faktur_servis_valid.grandtotal;DROP TABLE x"])
def test_rujukan_yang_tidak_bisa_diterjemahkan_tetap_ditolak(sumber):
    fisik = fisikkan_rujukan_dataset(_interp(metric_sources={"m": {"source": sumber}}), KATALOG, SCHEMA)
    assert interpretation_source_error(fisik, SCHEMA)


def test_tolakan_menyebut_rujukan_yang_salah():
    """Eval #1025: tolakan tanpa nama rujukan membuat model mengulang kesalahan yang sama tiga kali."""
    galat = interpretation_source_error(_interp(fact_source="srvt_faktur", date_source="ds.tanggal"), SCHEMA)
    assert "'ds.tanggal'" in galat
    galat = interpretation_source_error(
        _interp(metric_sources={"m": {"source": "faktur_servis_valid.nilai_faktur_servis"}}), SCHEMA)
    assert "'faktur_servis_valid.nilai_faktur_servis'" in galat and "kode metrik" in galat


@pytest.mark.parametrize("katalog", [None, {}])
def test_tanpa_katalog_tidak_ada_perubahan(katalog):
    asli = _interp(fact_source="faktur_servis_valid")
    assert fisikkan_rujukan_dataset(asli, katalog, SCHEMA) is asli


def test_agen_menerjemahkan_sebelum_pemeriksaan_sumber_bila_katalog_aktif():
    from app.services.agen import vanna_agen
    teks = inspect.getsource(vanna_agen)
    assert teks.index("fisikkan_rujukan_dataset(interpretation,katalog_runtime") < \
        teks.index("source_error=interpretation_source_error(interpretation,penghubung.schema_config")


SKEMA_CH = {"tables": {
    "SrvT_Faktur": {"columns": [{"name": "GrandTotal"}, {"name": "Tanggal"}, {"name": "Batal"}]},
    "UntT_Penjualan": {"columns": [{"name": "retur"}, {"name": "Retur"}, {"name": "tanggal"}]},
}}


def test_nama_fisik_beda_huruf_disamakan_dengan_skema():
    """Chat LCL_CH_02 9 Des 2026: `srvt_faktur` di metadata ditolak karena tabel ClickHouse-nya `SrvT_Faktur`."""
    asli = _interp(fact_source="srvt_faktur", date_source="srvt_faktur.tanggal",
                   metric_sources={"nilai": {"source": "srvt_faktur.grandtotal", "aggregation": "sum"}})
    upd = fisikkan_rujukan_dataset(asli, KATALOG, SKEMA_CH).domain_updates["servis"]
    assert upd.fact_source == "SrvT_Faktur" and upd.date_source == "SrvT_Faktur.Tanggal"
    assert upd.metric_sources["nilai"].source == "SrvT_Faktur.GrandTotal"


@pytest.mark.parametrize("sumber", ["untt_penjualan.RETUR", "srvt_faktur.tidak_ada", "tabel_lain.kolom",
                                    "a.b.c"])
def test_nama_ambigu_atau_tidak_ada_dibiarkan_supaya_tetap_ditolak(sumber):
    asli = _interp(date_source=sumber)
    assert fisikkan_rujukan_dataset(asli, KATALOG, SKEMA_CH).domain_updates["servis"].date_source == sumber


@pytest.mark.parametrize("sumber, lolos", [
    ("srvt_faktur.grandtotal - srvt_faktur.batal", True),           # eval #1095: ekspresi katalog stok
    ("(srvt_faktur.grandtotal + srvt_faktur.nomor) * 2", True),
    ("srvt_faktur.grandtotal - srvt_faktur.tidak_ada", False),      # satu kolom tidak ada -> tetap ditolak
    ("SUM(srvt_faktur.grandtotal)", False),                         # fungsi bukan ekspresi kolom
    ("srvt_faktur.grandtotal + (SELECT 1)", False),
    ("1 + 2", False),                                               # tanpa kolom
    ("srvt_faktur.grandtotal, srvt_faktur.batal", True),            # run #1096: daftar kolom = isi `sources`
    ("srvt_faktur.grandtotal, srvt_faktur.tidak_ada", False),
    ("srvt_faktur.grandtotal,", False),
])
def test_sumber_metrik_ekspresi_aritmetika_kolom_sah(sumber, lolos):
    interp = _interp(fact_source="srvt_faktur",
                     metric_sources={"m": {"source": sumber, "aggregation": "sum"}})
    assert (interpretation_source_error(interp, SCHEMA) is None) is lolos


@pytest.mark.parametrize("tanggal, lolos", [
    ("srvt_faktur.tanggal (snapshot periode YYYYMM)", True),        # run #1110 kasus 98: keterangan model
    ("srvt_faktur.tanggal (catatan) ", True),
    ("srvt_faktur.tidak_ada (catatan)", False),                     # keterangan tidak menolong kolom palsu
    ("srvt_faktur.tanggal (a) (b)", False),
    ("srvt_faktur.tanggal; DROP (x)", False),
])
def test_keterangan_dalam_kurung_setelah_nama_diabaikan(tanggal, lolos):
    interp = _interp(fact_source="srvt_faktur (tabel faktur)", date_source=tanggal)
    assert (interpretation_source_error(interp, SCHEMA) is None) is lolos
