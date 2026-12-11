"""Jalur dipilih aplikasi sebelum model: run_sql ditahan untuk pertanyaan yang tercakup satu dataset katalog."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.services import jalur_katalog
from app.services.database_source import source_scope
from app.services.jalur_katalog import DaftarAlat, pilih_dataset, saring_skema
from app.services.katalog_tanya import alihkan, buka_run_sql
from app.services.vanna_audit import _waktu_tahap_audit_aman
from tests.test_katalog_tanya import _katalog


def _ds(*istilah):
    return {"metrik": [{"kode": f"m{i}", "nama": t, "sinonim": []} for i, t in enumerate(istilah)]}


KATALOG = {
    "penjualan_unit_valid": {"metrik": [{"kode": "omzet_penjualan", "nama": "Omzet penjualan",
                                         "sinonim": ["omzet", "nilai penjualan"]}]},
    "work_order_valid": {"metrik": [{"kode": "jumlah_wo", "nama": "Jumlah work order", "sinonim": ["wo"]}]},
    "piutang_terbuka": _ds("Sisa piutang", "piutang"),
    "umur_piutang": _ds("Saldo piutang (laporan umur)", "umur piutang"),
}


@pytest.mark.parametrize("teks, kode", [
    ("Berapa total omzet penjualan unit tahun 2025?", "penjualan_unit_valid"),
    ("Bandingkan jumlah work order servis tahun 2024 dengan 2025", "work_order_valid"),
    ("Berapa jumlah WO yang dibatalkan?", "work_order_valid"),
    ("Berapa total piutang dan umur piutang per bucket?", None),  # dua dataset: jalur biasa
    ("Berapa jumlah tipe kendaraan yang aktif?", None),           # tidak ada istilah katalog
    ("Tampilkan workshop terbaru", None),                         # 'wo' hanya utuh sebagai kata
])
def test_pilih_dataset_dari_istilah_metrik_katalog(teks, kode):
    assert pilih_dataset(teks, KATALOG) == kode


def _Skema(name):
    from vanna.core.tool.models import ToolSchema
    return ToolSchema(name=name, description="", parameters={})


def _skema():
    return [_Skema(name=n) for n in ("run_sql", "tanya_katalog", "respond_to_conversation")]


def test_run_sql_ditahan_lalu_dibuka_oleh_pintu_keluar(monkeypatch):
    monkeypatch.setattr(settings, "katalog_tanya_enabled", True)
    timing: dict = {}
    daftar = saring_skema(_skema(), KATALOG, {"resolved_question": "Berapa omzet tahun 2025?"}, "", timing)
    assert [s.name for s in daftar] == ["tanya_katalog"]
    assert timing["jalur_dipilih"] == "penjualan_unit_valid" and timing["_daftar_alat"] is daftar
    assert timing["jalur_asal"] == "istilah"
    buka_run_sql(timing)
    assert sorted(s.name for s in daftar) == ["respond_to_conversation", "run_sql", "tanya_katalog"]
    assert timing["run_sql_dibuka"] == 1
    buka_run_sql(timing)
    assert [s.name for s in daftar].count("run_sql") == 1


def test_jalur_biasa_tidak_mengubah_skema(monkeypatch):
    monkeypatch.setattr(settings, "katalog_tanya_enabled", True)
    skema, timing = _skema(), {}
    assert saring_skema(skema, KATALOG, None, "Berapa jumlah tipe kendaraan aktif?", timing) is skema
    assert timing == {}
    tanpa_tanya = [s for s in skema if s.name != "tanya_katalog"]  # katalog nonaktif untuk permintaan ini
    assert saring_skema(tanpa_tanya, KATALOG, None, "Berapa omzet?", timing) is tanpa_tanya
    monkeypatch.setattr(settings, "katalog_tanya_enabled", False)
    assert saring_skema(skema, KATALOG, None, "Berapa omzet?", timing) is skema


def test_di_luar_cakupan_tanya_katalog_membuka_run_sql(monkeypatch):
    monkeypatch.setattr(settings, "katalog_tanya_enabled", True)
    katalog = _katalog("postgresql")
    timing: dict = {}
    daftar = saring_skema(_skema(), katalog, None, "Berapa omzet tahun 2025?", timing)
    assert "run_sql" not in [s.name for s in daftar]

    class Panggilan(SimpleNamespace):
        def model_copy(self, update):
            return Panggilan(**{**vars(self), **update})

    def ToolResult(**kw):
        return SimpleNamespace(**kw)

    with source_scope({"db_engine": "postgresql"}):
        # Argumen tidak valid: model diminta memperbaiki isian, run_sql tetap ditahan.
        _, ditolak = alihkan(Panggilan(id="c0", name="tanya_katalog", arguments={
            "dataset": "penjualan_unit_valid", "metrik": ["omzet"], "sql": "SELECT 1"}), katalog, timing, ToolResult)
        assert ditolak is not None and "run_sql" not in [s.name for s in daftar]
        # Di luar cakupan penyusun (dimensi dari master = JOIN): pintu keluar membuka run_sql.
        _, ditolak = alihkan(Panggilan(id="c1", name="tanya_katalog", arguments={
            "dataset": "penjualan_unit_valid", "metrik": ["omzet"], "dimensi": ["nama_salesman"]}),
            katalog, timing, ToolResult)
    assert ditolak is not None and "run_sql" in [s.name for s in daftar] and timing["run_sql_dibuka"] == 1


def test_audit_mencatat_jalur_tanpa_objek_skema():
    daftar = DaftarAlat([], [])
    aman = _waktu_tahap_audit_aman({"durasi_tahap": {
        "jalur_dipilih": "penjualan_unit_valid", "run_sql_dibuka": 1, "_daftar_alat": daftar}})
    assert aman["jalur_dipilih"] == "penjualan_unit_valid" and aman["run_sql_dibuka"] == 1
    assert "_daftar_alat" not in aman
    assert "jalur_dipilih" not in _waktu_tahap_audit_aman({"durasi_tahap": {"jalur_dipilih": "x'; DROP"}})


def test_modul_tidak_memuat_kosakata_tetap():
    # Kosakata jalur datang dari katalog admin; modul tidak boleh menyimpan daftar istilah sendiri.
    sumber = open(jalur_katalog.__file__, encoding="utf-8").read().lower()
    assert "omzet" not in sumber and "piutang" not in sumber


def test_di_luar_cakupan_dari_model_membuka_run_sql_tanpa_menyusun_sql(monkeypatch):
    # Daftar baris ("5 faktur terbesar") tidak bisa disusun katalog; model menyatakannya, bukan menebak isian.
    monkeypatch.setattr(settings, "katalog_tanya_enabled", True)
    katalog = _katalog("postgresql")
    timing: dict = {}
    daftar = saring_skema(_skema(), katalog, None, "Tampilkan 5 faktur dengan omzet terbesar", timing)

    class Panggilan(SimpleNamespace):
        def model_copy(self, update):
            return Panggilan(**{**vars(self), **update})

    with source_scope({"db_engine": "postgresql"}):
        _, ditolak = alihkan(Panggilan(id="c1", name="tanya_katalog", arguments={
            "dataset": "penjualan_unit_valid", "metrik": ["omzet"], "di_luar_cakupan": "daftar baris faktur"}),
            katalog, timing, lambda **kw: SimpleNamespace(**kw))
    assert "run_sql" in ditolak.result_for_llm and "daftar baris faktur" in ditolak.result_for_llm
    assert "run_sql" in [s.name for s in daftar] and "tanya_katalog" not in timing


def test_jalur_katalog_tidak_punya_jalan_keluar_tanpa_data_sebelum_pintu_keluar(monkeypatch):
    # Pencegahan: setiap alat yang menjawab tanpa SQL katalog ditahan sampai pintu keluar eksplisit dipakai.
    monkeypatch.setattr(settings, "katalog_tanya_enabled", True)
    semua = [_Skema(name=n) for n in ("run_sql", "tanya_katalog", "respond_to_conversation", "temukan_anomali",
                                      "kb_domain_rules", "explain_previous_result")]
    timing: dict = {}
    daftar = saring_skema(semua, KATALOG, None, "Berapa omzet tahun 2025?", timing)
    nama = {s.name for s in daftar}
    assert not nama & set(jalur_katalog.ALAT_DITAHAN), nama
    assert {"run_sql", "respond_to_conversation"} <= set(jalur_katalog.ALAT_DITAHAN)
    buka_run_sql(timing)
    assert set(jalur_katalog.ALAT_DITAHAN) <= {s.name for s in daftar}


def _hasil_sebelumnya(sql):
    return {"tabs": [{"id": "t1", "sql": sql}]}


@pytest.mark.parametrize("teks, spec, harapan", [
    ("Bagaimana dengan tahun 2024?", {"periods": ["2024"]}, ("penjualan_unit_valid", "lanjutan")),
    ("Kalau yang dibatalkan berapa?", {"resolved_question": "Kalau yang dibatalkan berapa?"},
     ("penjualan_unit_valid", "lanjutan")),
    ("Terima kasih", {}, (None, None)),                                     # bukan permintaan angka
    ("Kalau unit berharga tahun 2024?", {"periods": ["2024"]}, ("penjualan_unit_valid", "istilah")),
])
def test_pertanyaan_lanjutan_mewarisi_dataset_giliran_sebelumnya(teks, spec, harapan):
    from app.services.jalur_katalog import pilih_jalur
    katalog = _katalog("postgresql")
    sebelumnya = _hasil_sebelumnya("SELECT SUM(hjakhir) FROM untt_penjualan WHERE COALESCE(batal, FALSE) = FALSE")
    with source_scope({"db_engine": "postgresql"}):
        assert pilih_jalur(katalog, spec, teks, sebelumnya, "postgres") == harapan


def test_lanjutan_tanpa_hasil_satu_dataset_tetap_jalur_biasa():
    from app.services.jalur_katalog import pilih_jalur
    katalog = _katalog("postgresql")
    spec = {"periods": ["2024"]}
    assert pilih_jalur(katalog, spec, "Bagaimana dengan tahun 2024?", None, "postgres") == (None, None)
    lain = _hasil_sebelumnya("SELECT COUNT(*) FROM glbm_tipe")
    assert pilih_jalur(katalog, spec, "Bagaimana dengan tahun 2024?", lain, "postgres") == (None, None)


def test_skema_jalur_katalog_hanya_memuat_nama_dataset_terpilih(monkeypatch):
    # Pencegahan isian lintas dataset: dimensi/metrik dataset lain tidak bisa ditulis di jalur katalog.
    from app.services.katalog_tanya import skema_argumen
    monkeypatch.setattr(settings, "katalog_tanya_enabled", True)
    katalog = {**KATALOG, "penjualan_unit_valid": {**KATALOG["penjualan_unit_valid"],
                                                   "dimensi": [{"kolom": "kode_salesman"}]},
               "work_order_valid": {**KATALOG["work_order_valid"], "dimensi": [{"kolom": "penerima"}]}}
    skema = [_Skema(n) for n in ("run_sql", "tanya_katalog")]
    skema[1] = skema[1].model_copy(update={"parameters": skema_argumen(katalog)})
    daftar = saring_skema(skema, katalog, None, "Berapa jumlah work order tahun 2025?", {})
    prop = next(s for s in daftar if s.name == "tanya_katalog").parameters["properties"]
    assert prop["dataset"]["enum"] == ["work_order_valid"]
    assert prop["metrik"]["items"]["enum"] == ["jumlah_wo"]
    assert prop["dimensi"]["items"]["enum"] == ["bulan", "penerima", "tahun"]
    assert skema[1].parameters["properties"]["dataset"]["enum"] == sorted(katalog)  # skema asal tidak berubah
