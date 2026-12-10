"""Kolom tanggal gerbang dibaca dari katalog, kamus lama sebagai cadangan (fase 5, 10 Des 2026)."""
from app.services import kebijakan_tanggal as kt
from app.services.agen.vanna_agen import periksa_makna_sql
from app.services.database_source import source_scope
from app.services.request_semantics import purchase_date_column

KATALOG = {
    "pembelian_unit_valid": {"tabel_sumber": ["UntT_Pembelian"], "kolom_tanggal": "tanggal_invoice",
                             "kolom_fisik": {"tanggal_invoice": "TglInvoice"}},
    "work_order_valid": {"tabel_sumber": ["srvt_wo"], "kolom_tanggal": "tanggal"},
    "gabungan": {"tabel_sumber": ["a", "b"], "kolom_tanggal": "tanggal"},
    "dua_a": {"tabel_sumber": ["x"], "kolom_tanggal": "tgl1"},
    "dua_b": {"tabel_sumber": ["x"], "kolom_tanggal": "tgl2"},
}
SKEMA = {"tables": {"srvt_wo": {"columns": [{"name": c} for c in ("nomor", "tanggal", "tglselesai", "batal")]}}}


def test_dari_katalog_satu_sumber_dan_tidak_ambigu():
    assert kt.dari_katalog(KATALOG) == {"untt_pembelian": "tglinvoice", "srvt_wo": "tanggal"}
    assert kt.dari_katalog({}) is None


def test_cadangan_tanpa_kebijakan_dan_kebijakan_menang_di_cakupan():
    assert kt.kolom_tanggal("UntT_Pembelian") == "tglinvoice"
    with kt.cakupan({"untt_pembelian": "tgl_terima"}):
        assert kt.kolom_tanggal("untt_pembelian") == "tgl_terima"
        assert kt.kolom_tanggal("srvt_faktur") == "tanggal"
    assert kt.kolom_tanggal("untt_pembelian") == "tglinvoice"


def test_dasar_tanggal_pembelian_bawaan_dari_katalog_sebutan_eksplisit_tetap():
    with kt.cakupan({"untt_pembelian": "tgl_terima"}):
        assert purchase_date_column("total pembelian unit tahun 2025") == "tgl_terima"
        assert purchase_date_column("total pembelian 2025 berdasarkan tanggal pembelian") == "tanggal"
    assert purchase_date_column("total pembelian unit tahun 2025") == "tglinvoice"


def test_gerbang_periode_servis_mengikuti_kolom_katalog():
    tanya = "Berapa jumlah work order servis tahun 2025?"
    sql = ("SELECT COUNT(DISTINCT w.nomor) AS jumlah FROM srvt_wo w WHERE COALESCE(w.batal, false) = false "
           "AND w.tglselesai >= '2025-01-01' AND w.tglselesai < '2026-01-01'")
    with source_scope({"db_engine": "postgresql"}):
        bawaan = periksa_makna_sql(sql, tanya, None, SKEMA)
        katalog = periksa_makna_sql(sql, tanya, None, SKEMA, kebijakan_tgl={"srvt_wo": "tglselesai"})
    assert bawaan and "srvt_wo.tanggal" in bawaan["reason"]
    assert katalog is None
