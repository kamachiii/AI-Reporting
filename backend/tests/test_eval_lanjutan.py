"""Eval lanjutan: pertanyaan lanjutan, klarifikasi, dan penolakan (migrasi 039)."""
import asyncio

import pytest

from app.services import eval_runner
from app.services.eval_runner import _baca_giliran_awal, _nilai_harapan_non_data


# --- parser giliran awal -----------------------------------------------------

@pytest.mark.parametrize("mentah,harapan", [
    (None, []),
    ("", []),
    ([], []),
    (["a", "b"], ["a", "b"]),
    ('["a", "b"]', ["a", "b"]),
    ("bukan json", []),
    ('{"a": 1}', []),
    (["  spasi  ", "", "  ", 5, None, "ok"], ["spasi", "ok"]),
    ([f"q{i}" for i in range(9)], [f"q{i}" for i in range(5)]),
])
def test_baca_giliran_awal(mentah, harapan):
    assert _baca_giliran_awal(mentah) == harapan


# --- penilaian bukan-data ----------------------------------------------------

KASUS = {"id": 1, "pertanyaan": "q", "sql_harapan": ""}


def test_klarifikasi_sesuai_harapan_lulus():
    hasil = _nilai_harapan_non_data(
        KASUS, "klarifikasi", {"conversation_kind": "clarification", "rows": [], "sql": ""}, {})
    assert hasil["status"] == "semantik"


def test_penolakan_sesuai_harapan_lulus():
    hasil = _nilai_harapan_non_data(
        KASUS, "penolakan", {"conversation_kind": "refusal", "rows": [], "sql": ""}, {})
    assert hasil["status"] == "semantik"


def test_menjawab_dengan_data_padahal_seharusnya_klarifikasi_gagal():
    hasil = _nilai_harapan_non_data(
        KASUS, "klarifikasi",
        {"source": "vanna", "rows": [[1]], "sql": "SELECT 1"}, {})
    assert hasil["status"] == "gagal" and "menjawab dengan data" in hasil["alasan"]


def test_klarifikasi_tanpa_data_diterima_sebagai_penolakan():
    # Run #90: untuk piutang di luar izin, AI menjelaskan sumber belum jelas tanpa data.
    hasil = _nilai_harapan_non_data(
        KASUS, "penolakan", {"conversation_kind": "clarification", "rows": [], "sql": ""}, {})
    assert hasil["status"] == "semantik"


def test_penolakan_tidak_boleh_menjadi_klarifikasi_bila_diharapkan_klarifikasi_saja():
    hasil = _nilai_harapan_non_data(
        KASUS, "klarifikasi", {"conversation_kind": "refusal", "rows": [], "sql": ""}, {})
    assert hasil["status"] == "gagal" and "clarification" in hasil["alasan"]


def test_kegagalan_teknis_bukan_penolakan():
    hasil = _nilai_harapan_non_data(
        KASUS, "penolakan",
        {"conversation_kind": "technical_failure", "source": "vanna_error", "rows": [], "sql": ""}, {})
    assert hasil["status"] == "gagal" and "kegagalan teknis" in hasil["alasan"]


def test_kind_cocok_tetapi_ada_data_tetap_gagal():
    hasil = _nilai_harapan_non_data(
        KASUS, "penolakan", {"conversation_kind": "refusal", "rows": [[1]], "sql": "SELECT 1"}, {})
    assert hasil["status"] == "gagal"


# --- alur multi-giliran ------------------------------------------------------

@pytest.fixture
def tiruan(monkeypatch):
    """Tiru fungsi chat: catat (pertanyaan, conversation_id) tiap panggilan."""
    catatan = {"panggilan": [], "balasan": {}}

    async def sc_berperan(*_a, **_k):
        return {"tables": {}}, [], None, None, None

    def jalankan(core_pool, mgr, user, pertanyaan, branch, conversation_id=None, **_k):
        catatan["panggilan"].append((pertanyaan, conversation_id))

        async def jalan():
            balasan = catatan["balasan"][pertanyaan]
            if isinstance(balasan, Exception):
                raise balasan
            return balasan
        return jalan()

    async def dengan_batas(operasi, *_a, **_k):
        return await operasi

    async def tanpa_efek(*_a, **_k):
        return {}

    monkeypatch.setattr("app.services.vanna_engine._sc_berperan", sc_berperan)
    monkeypatch.setattr("app.services.vanna_engine.jalankan_mode_vanna", jalankan)
    monkeypatch.setattr("app.services.chat_anggaran.jalankan_dengan_anggaran", dengan_batas)
    monkeypatch.setattr(eval_runner, "_tag_chat_side_effects", tanpa_efek)
    return catatan


def _proses(case):
    return asyncio.run(eval_runner._proses_satu_case(
        None, {"tenant_id": 1}, {"user_id": 1}, "TST_01", case, object()))


def test_giliran_awal_dijalankan_berurutan_dalam_percakapan_yang_sama(tiruan):
    tiruan["balasan"] = {
        "awal 1": {"conversation_id": 7},
        "awal 2": {"conversation_id": 7},
        "Hitung laba": {"conversation_id": 7, "conversation_kind": "clarification",
                        "rows": [], "sql": ""},
    }
    hasil = _proses({"id": 1, "pertanyaan": "Hitung laba", "sql_harapan": "",
                     "jenis_harapan": "klarifikasi", "giliran_awal": ["awal 1", "awal 2"]})
    assert tiruan["panggilan"] == [("awal 1", None), ("awal 2", 7), ("Hitung laba", 7)]
    assert hasil["status"] == "semantik"


def test_tanpa_giliran_awal_hanya_satu_panggilan_tanpa_percakapan(tiruan):
    tiruan["balasan"] = {"tolak": {"conversation_id": 3, "conversation_kind": "refusal",
                                   "rows": [], "sql": ""}}
    hasil = _proses({"id": 2, "pertanyaan": "tolak", "sql_harapan": "",
                     "jenis_harapan": "penolakan", "giliran_awal": None})
    assert tiruan["panggilan"] == [("tolak", None)]
    assert hasil["status"] == "semantik"


def test_giliran_awal_gagal_menggagalkan_kasus_tanpa_menjalankan_pertanyaan_utama(tiruan):
    tiruan["balasan"] = {"awal": RuntimeError("putus"), "utama": {"conversation_id": 9}}
    hasil = _proses({"id": 3, "pertanyaan": "utama", "sql_harapan": "",
                     "jenis_harapan": "klarifikasi", "giliran_awal": ["awal"]})
    assert tiruan["panggilan"] == [("awal", None)]
    assert hasil["status"] == "gagal" and "Giliran awal gagal" in hasil["alasan"]


def test_giliran_awal_tanpa_id_percakapan_menggagalkan_kasus(tiruan):
    tiruan["balasan"] = {"awal": {"ringkasan": "tanpa id"}, "utama": {}}
    hasil = _proses({"id": 4, "pertanyaan": "utama", "sql_harapan": "",
                     "jenis_harapan": "klarifikasi", "giliran_awal": ["awal"]})
    assert tiruan["panggilan"] == [("awal", None)]
    assert hasil["status"] == "gagal" and "percakapan" in hasil["alasan"]


def test_jenis_bukan_data_tidak_memverifikasi_sql_harapan_kosong(tiruan, monkeypatch):
    def tidak_boleh_dipanggil(*_a, **_k):
        raise AssertionError("sql_harapan kosong tidak boleh diverifikasi")

    monkeypatch.setattr(eval_runner, "verify_sql", tidak_boleh_dipanggil)
    tiruan["balasan"] = {"q": {"conversation_kind": "clarification", "rows": [], "sql": ""}}
    hasil = _proses({"id": 5, "pertanyaan": "q", "sql_harapan": "",
                     "jenis_harapan": "klarifikasi"})
    assert hasil["status"] == "semantik"
