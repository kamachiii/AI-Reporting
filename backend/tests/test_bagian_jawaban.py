"""Tahap 2 (rancangan bagian 29): model menyatakan bagian-bagian pertanyaan, aplikasi yang menjaga kelengkapannya.

Tanpa model. Kelas yang dihapus: pertanyaan beberapa bagian terjawab sebagian tanpa tanda, karena aplikasi
menutup giliran sesudah hasil pertama dan hasil bagian lain tersembunyi oleh percobaan gagal bagian berbeda.
"""
from types import SimpleNamespace

import pytest

from app.services import bagian_jawaban
from app.services.agent_results import select_current_result, selected_blocks

RENCANA = ["Stok parts", "Unit terjual 2023"]


def _coba(rekam, eksekusi, nama, *, bagian=None, rencana=None, ok=True, peran="answer"):
    sql = f"SELECT {nama} FROM fakta"
    catatan = {"attempt_id": f"a_{nama}", "sql": sql, "sql_final_verifier": sql, "ok": ok, "result_role": peran}
    if bagian is not None:
        catatan["bagian"] = bagian
    if rencana is not None:
        catatan["rencana_bagian"] = list(rencana)
    rekam.append(catatan)
    if not ok:
        return None
    catatan["executed_sql"] = sql
    hasil = {"result_id": f"r_{nama}", "attempt_id": f"a_{nama}", "sql": sql, "kolom": [nama], "baris": [{nama: 1}],
             "n_baris": 1, "tool": "run_sql", "tool_succeeded": True, "result_role": peran}
    if bagian is not None:
        hasil["bagian"] = bagian
    eksekusi.append(hasil)
    return hasil


def test_rencana_lengkap_memilih_semua_bagian_berurutan_tanpa_model():
    rekam, eksekusi = [], []
    _coba(rekam, eksekusi, "unit", bagian=2, rencana=RENCANA)
    _coba(rekam, eksekusi, "stok", bagian=1, rencana=RENCANA)
    assert bagian_jawaban.pilih(rekam, eksekusi) == []
    utama = select_current_result(rekam, eksekusi)
    assert utama["result_id"] == "r_stok"
    blok = selected_blocks(eksekusi, utama)
    assert [(b["result_id"], b["title"]) for b in blok] == [("r_stok", "Stok parts"), ("r_unit", "Unit terjual 2023")]


def test_rencana_belum_lengkap_tidak_menutup_giliran():
    rekam, eksekusi = [], []
    _coba(rekam, eksekusi, "unit", bagian=2, rencana=RENCANA)
    assert bagian_jawaban.pilih(rekam, eksekusi) == ["Stok parts"]
    assert not any(e.get("selected_for_answer") for e in eksekusi)
    from app.services.agen.vanna_agen import jalan_pintas_ditahan
    assert jalan_pintas_ditahan({"_bagian_belum": ["Stok parts"]}, eksekusi, "", False) is True
    assert jalan_pintas_ditahan({"_bagian_belum": []}, eksekusi, "", False) is False


def test_di_akhir_giliran_bagian_yang_terjawab_tampil_dan_yang_belum_ditandai():
    rekam, eksekusi = [], []
    _coba(rekam, eksekusi, "wo", bagian=1, rencana=["WO servis bulan ini", "Mekanik aktif"])
    assert bagian_jawaban.pilih(rekam, eksekusi, akhir=True) == ["Mekanik aktif"]
    assert select_current_result(rekam, eksekusi)["result_id"] == "r_wo"
    assert bagian_jawaban.catatan(rekam, eksekusi) == " Belum terjawab: Mekanik aktif."


def test_tiga_bagian_dua_terjawab_tetap_tampil_berblok():
    rekam, eksekusi = [], []
    rencana = ["Penjualan unit", "Servis", "Suku cadang"]
    _coba(rekam, eksekusi, "jual", bagian=1, rencana=rencana)
    _coba(rekam, eksekusi, "part", bagian=3, rencana=rencana)
    assert bagian_jawaban.pilih(rekam, eksekusi, akhir=True) == ["Servis"]
    blok = selected_blocks(eksekusi, select_current_result(rekam, eksekusi))
    assert [b["title"] for b in blok] == ["Penjualan unit", "Suku cadang"]
    assert bagian_jawaban.catatan(rekam, eksekusi) == " Belum terjawab: Servis."


def test_percobaan_gagal_bagian_lain_tidak_menyembunyikan_hasil_bagian_ini():
    # Uji hidup 12 Des 2026: unit terjual lolos, stok kehabisan waktu lalu diulang; hanya stok yang tampil.
    rekam, eksekusi = [], []
    _coba(rekam, eksekusi, "unit", bagian=2, rencana=RENCANA)
    _coba(rekam, eksekusi, "stok_lambat", bagian=1, rencana=RENCANA, ok=False)
    _coba(rekam, eksekusi, "stok", bagian=1, rencana=RENCANA)
    assert bagian_jawaban.pilih(rekam, eksekusi) == []
    blok = selected_blocks(eksekusi, select_current_result(rekam, eksekusi))
    assert [b["result_id"] for b in blok] == ["r_stok", "r_unit"]


def test_percobaan_gagal_bagian_yang_sama_tetap_menyembunyikan_hasil_lamanya():
    rekam, eksekusi = [], []
    _coba(rekam, eksekusi, "stok", bagian=1, rencana=RENCANA)
    _coba(rekam, eksekusi, "unit", bagian=2, rencana=RENCANA)
    _coba(rekam, eksekusi, "stok_ulang", bagian=1, rencana=RENCANA, ok=False)
    assert bagian_jawaban.pilih(rekam, eksekusi) == ["Stok parts"]


def test_percobaan_ulang_bagian_yang_sama_memakai_hasil_terakhir():
    rekam, eksekusi = [], []
    _coba(rekam, eksekusi, "stok_lama", bagian=1, rencana=RENCANA)
    _coba(rekam, eksekusi, "unit", bagian=2, rencana=RENCANA)
    _coba(rekam, eksekusi, "stok_baru", bagian=1, rencana=RENCANA)
    assert bagian_jawaban.pilih(rekam, eksekusi) == []
    blok = selected_blocks(eksekusi, select_current_result(rekam, eksekusi))
    assert [b["result_id"] for b in blok] == ["r_stok_baru", "r_unit"]


def test_pilihan_eksplisit_model_tidak_ditimpa_rencana():
    # Uji hidup 14 Des 2026: rencana dinyatakan di panggilan ketiga, lalu model memilih tiga hasil sendiri;
    # pilihan rencana (satu bagian) menimpanya dan menandai bagian pertama "belum terjawab" padahal ada hasilnya.
    from app.services.agent_results import choose_results
    rekam, eksekusi = [], []
    rencana = ["WO servis Desember 2026", "Mekanik aktif"]
    _coba(rekam, eksekusi, "wo")
    _coba(rekam, eksekusi, "mekanik", bagian=2, rencana=rencana)
    assert bagian_jawaban.pilih(rekam, eksekusi) == ["WO servis Desember 2026"]  # giliran belum ditutup
    choose_results(rekam, eksekusi, "r_wo", ["r_mekanik"], ["WO servis", "Mekanik aktif"])
    assert bagian_jawaban.pilih(rekam, eksekusi) == []  # model sudah memutuskan: tidak ditahan lagi
    assert bagian_jawaban.pilih(rekam, eksekusi, akhir=True) == []
    blok = selected_blocks(eksekusi, select_current_result(rekam, eksekusi))
    assert [b["result_id"] for b in blok] == ["r_wo", "r_mekanik"]
    assert bagian_jawaban.catatan(rekam, eksekusi) == ""


def test_hasil_tanpa_nomor_tidak_ditebak_bagiannya_dan_tidak_ditandai_belum_terjawab():
    rekam, eksekusi = [], []
    _coba(rekam, eksekusi, "wo")
    _coba(rekam, eksekusi, "mekanik", bagian=2, rencana=["WO servis Desember 2026", "Mekanik aktif"])
    assert bagian_jawaban.pilih(rekam, eksekusi, akhir=True) == []
    assert not any(e.get("selected_for_answer") for e in eksekusi)
    assert bagian_jawaban.catatan(rekam, eksekusi) == ""


def test_rencana_lengkap_mengabaikan_hasil_tanpa_nomor():
    rekam, eksekusi = [], []
    _coba(rekam, eksekusi, "coba_awal")
    _coba(rekam, eksekusi, "stok", bagian=1, rencana=RENCANA)
    _coba(rekam, eksekusi, "unit", bagian=2, rencana=RENCANA)
    assert bagian_jawaban.pilih(rekam, eksekusi) == []
    blok = selected_blocks(eksekusi, select_current_result(rekam, eksekusi))
    assert [b["result_id"] for b in blok] == ["r_stok", "r_unit"]


@pytest.mark.parametrize("rencana", [None, [], ["Satu bagian saja"]])
def test_tanpa_rencana_perilaku_lama_tidak_berubah(rencana):
    rekam, eksekusi = [], []
    _coba(rekam, eksekusi, "a", bagian=1, rencana=rencana)
    _coba(rekam, eksekusi, "b", bagian=2, rencana=rencana)
    assert bagian_jawaban.pilih(rekam, eksekusi, akhir=True) == []
    assert select_current_result(rekam, eksekusi) is None  # dua kandidat tanpa rencana: model yang memilih
    assert bagian_jawaban.catatan(rekam, eksekusi) == ""


def test_tanpa_bagian_percobaan_gagal_sesudahnya_tetap_menyembunyikan():
    rekam, eksekusi = [], []
    _coba(rekam, eksekusi, "a")
    _coba(rekam, eksekusi, "a_ulang", ok=False)
    assert select_current_result(rekam, eksekusi) is None


def test_hasil_pendukung_dan_nomor_di_luar_rencana_bukan_bagian():
    rekam, eksekusi = [], []
    _coba(rekam, eksekusi, "stok", bagian=1, rencana=RENCANA)
    _coba(rekam, eksekusi, "cek", bagian=2, rencana=RENCANA, peran="supporting")
    _coba(rekam, eksekusi, "lain", bagian=5, rencana=RENCANA)
    assert bagian_jawaban.pilih(rekam, eksekusi) == ["Unit terjual 2023"]


def test_judul_berisi_angka_nilai_tidak_dipakai_sebagai_judul_blok():
    rekam, eksekusi = [], []
    rencana = ["Omzet Rp 5.000.000", "Unit terjual 2023"]
    _coba(rekam, eksekusi, "omzet", bagian=1, rencana=rencana)
    _coba(rekam, eksekusi, "unit", bagian=2, rencana=rencana)
    bagian_jawaban.pilih(rekam, eksekusi)
    blok = selected_blocks(eksekusi, select_current_result(rekam, eksekusi))
    assert [b["title"] for b in blok] == [None, "Unit terjual 2023"]


# ---- skema tool: pernyataan bagian tersedia di kedua alat data, dengan nomor tertutup ----

def test_skema_kedua_alat_data_memuat_pernyataan_bagian():
    from app.services.katalog_tanya import TanyaKatalogArgs, skema_argumen
    from app.services.vanna_request_state import ContextualRunSqlArgs
    for skema in (skema_argumen({}), ContextualRunSqlArgs.model_json_schema()):
        prop = skema["properties"]
        assert prop["rencana_bagian"]["maxItems"] == bagian_jawaban.MAKS_BAGIAN
        nomor = prop["bagian"]["anyOf"][0]
        assert (nomor["minimum"], nomor["maximum"]) == (1, bagian_jawaban.MAKS_BAGIAN)
        assert "bagian" not in skema.get("required", []) and "rencana_bagian" not in skema.get("required", [])
    with pytest.raises(ValueError):
        TanyaKatalogArgs(dataset="d", metrik=["m"], bagian=7)


def test_tanya_katalog_meneruskan_bagian_ke_run_sql():
    from app.services import katalog_runtime as kr, katalog_tanya
    from app.services.database_source import source_scope
    from tests.test_katalog_tanya import _katalog
    isian = {"dataset": "penjualan_unit_valid", "metrik": ["jumlah_unit"]}
    try:
        katalog = _katalog("postgresql")
        with source_scope({"db_engine": "postgresql"}):
            panggilan = SimpleNamespace(arguments={**isian, "bagian": 2, "rencana_bagian": RENCANA},
                                        model_copy=lambda update: SimpleNamespace(**update))
            baru, alasan = katalog_tanya.ke_run_sql(panggilan, katalog, "postgres")
            assert alasan is None, alasan
            assert baru.arguments["bagian"] == 2 and baru.arguments["rencana_bagian"] == RENCANA
            tanpa = SimpleNamespace(arguments=isian, model_copy=lambda update: SimpleNamespace(**update))
            baru, _ = katalog_tanya.ke_run_sql(tanpa, katalog, "postgres")
            assert set(baru.arguments) == {"sql", "result_role"}  # satu bagian: argumen run_sql tidak berubah
    finally:
        kr.kosongkan_cache_katalog()


def test_bagian_tercatat_di_percobaan_dan_ikut_ke_hasil():
    from app.services.agen.vanna_agen import catat_hasil_sql
    args = SimpleNamespace(bagian=2, rencana_bagian=["  Stok parts ", "Unit terjual 2023", ""], result_role="answer")
    catatan = {"attempt_id": "a1", "ok": True, "sql": "SELECT 1", **bagian_jawaban.dari_args(args)}
    assert catatan["bagian"] == 2 and catatan["rencana_bagian"] == RENCANA
    eksekusi = []
    catat_hasil_sql([catatan], eksekusi, {"sql": "SELECT 1"})
    assert eksekusi[0]["bagian"] == 2
    assert bagian_jawaban.dari_args(SimpleNamespace(bagian=None, rencana_bagian=[], result_role=None)) == {}
    assert bagian_jawaban.dari_args(SimpleNamespace(bagian=1, rencana_bagian=RENCANA, result_role="supporting")) == {}


def test_arahan_model_menyebut_pernyataan_bagian_dan_tidak_lagi_meminta_memilih_hasil():
    from app.services.agent_results import RESULT_SELECTION_INSTRUCTION as teks
    assert "rencana_bagian" in teks and "bagian" in teks
    assert "additional_result_ids untuk bagian berikutnya" not in teks


# ---- giliran tidak ditutup selagi model belum membaca keluaran alat yang dimintanya ----
# Uji hidup 14 Des 2026 (dua run, pertanyaan tiga bagian): model memanggil tanya_katalog dan kb_domain_rules dalam satu respons;
# aplikasi menutup giliran di hasil pertama, sehingga bagian lain pertanyaan tidak pernah dikerjakan.

def _jalankan_alat(nama, argumen, *, menambah_hasil=False, sukses=True):
    import asyncio
    from app.services.agen import vanna_agen
    timing, eksekusi = {}, []

    class Super:
        async def execute(self, tool_call, context):
            if menambah_hasil:
                eksekusi.append({"sql": "SELECT 1"})
            return SimpleNamespace(success=sukses, error=None if sukses else "ditolak",
                                   model_copy=lambda update: SimpleNamespace(success=False, **update))

    ctx = SimpleNamespace(_super=Super(), ToolResult=None, eksekusi=eksekusi, previous_result=None, timing=timing,
                          katalog_runtime=None, katalog_tanya=None, penghubung=SimpleNamespace(request_spec=None))
    panggilan = SimpleNamespace(name=nama, arguments=argumen,
                                model_copy=lambda update: SimpleNamespace(name=nama, **update))
    asyncio.run(vanna_agen._jalankan_tool_terverifikasi(None, panggilan, None, ctx))
    return timing


def test_keluaran_alat_kb_menahan_penutupan_giliran():
    from app.services.agen.vanna_agen import jalan_pintas_ditahan
    timing = _jalankan_alat("kb_domain_rules", {"pertanyaan": "aturan mekanik aktif"})
    assert timing.get("_keluaran_belum_dilihat") is True
    assert jalan_pintas_ditahan(timing, [{"sql": "SELECT 1"}], "", False) is True


def test_alat_data_dan_alat_yang_jawabannya_sudah_jadi_tidak_menahan_penutupan_giliran():
    # explain/diagnose_previous_result dan respond_to_conversation menghasilkan jawaban, bukan bahan bacaan model.
    assert "_keluaran_belum_dilihat" not in _jalankan_alat("explain_previous_result", {})
    assert "_keluaran_belum_dilihat" not in _jalankan_alat("run_sql", {"sql": "SELECT 1"}, menambah_hasil=True)
    assert "_keluaran_belum_dilihat" not in _jalankan_alat("respond_to_conversation", {"kind": "data_answer"})
