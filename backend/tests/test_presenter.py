"""Test Presenter F2.5 (bagian 1) — number check, buat_ringkasan, integrasi
pipeline (ringkasan tier1 + replay cache/self-heal) tanpa DB nyata & LLM nyata.

Strategi:
- Number check & buat_ringkasan diuji langsung (fungsi murni + fake
  llm_call_fn yang mencatat prompt).
- Pipeline memakai pola test_chat_api.py (fixture `lingkungan`: pool core
  in-memory + fake pool tenant + plan_query di-patch); `buat_ringkasan` pada
  modul chat_pipeline di-patch untuk membuktikan jalur cache (0 panggilan),
  self-heal (UPDATE kolom), dan fail-open saat presenter melempar exception.
"""
import asyncio
import copy
import json
from collections import defaultdict, deque
from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.security import require_user_role
from app.services.presenter import (
    angka_lolos, angka_melanggar, buat_ringkasan, ekstrak_angka,
    kumpulkan_angka_diizinkan)
from app.services.sql_composer import compose_sql
from conftest import SCHEMA_CONFIG_DEALER
from test_chat_api import (
    FakeCorePool, FakeTenantConn, FakeTenantPoolManager, NOW_TETAP,
    PAYLOAD_USER, RENCANA)
from test_chat_api import normalisasi_pertanyaan  # re-export helper pipeline

AI_CFG = {"api_type": "openai", "model": "m", "api_key": "sk-x",
         "temperature": 0.1}
# 2 baris data -> diizinkan {850000000, 70000000, row_count=2}
DATA = {"columns": ["omzet"], "rows": [[850000000.0], [70000000.0]],
        "row_count": 2}
JSON_VALID = json.dumps({
    "ringkasan": "Omzet bulan ini Rp850.000.000 dari 2 baris data.",
    "saran": ["omzet bulan lalu?", "omzet per sales?"]})


def _run(coro):
    return asyncio.run(coro)


def _fake_llm(outputs, catatan):
    """llm_call_fn palsu: outputs dipakai berurutan (terakhir berulang);
    setiap panggilan dicatat {system, user} untuk audit prompt."""
    async def llm(system, user, ai_config):
        catatan.append({"system": system, "user": user})
        return outputs[min(len(catatan) - 1, len(outputs) - 1)]
    return llm


# ===========================================================================
# Number check — ekstraksi angka id-ID + keanggotaan himpunan diizinkan
# ===========================================================================
class TestEkstrakAngka:
    @pytest.mark.parametrize("teks,diharapkan", [
        ("Omzet Rp73.708", [73708.0]),          # titik ribuan
        ("1.234.567 unit", [1234567.0]),        # ribuan berlapis
        ("naik 3,5 persen", [3.5]),             # koma desimal
        ("rasio 3.14", [3.14]),                 # "3.14" tetap desimal
        ("1.234,56 liter", [1234.56]),          # ribuan + desimal koma
        ("margin 12%", [12.0]),                 # persen
        ("margin 12,5%", [12.5]),               # persen desimal koma
        ("total 7 unit", [7.0]),                # integer polos
        ("tanpa angka", []),                    # tidak ada angka
        ("", []),                               # teks kosong
    ])
    def test_ekstraksi_id_id(self, teks, diharapkan):
        assert ekstrak_angka(teks) == diharapkan


class TestAngkaLolos:
    def test_int_cocok(self):
        assert angka_lolos("ada 7 unit", [7]) is True
        assert angka_lolos("ada 8 unit", [7]) is False

    def test_desimal_koma_vs_nilai_data(self):
        # ringkasan "3,5" == 3.5 pada data
        assert angka_lolos("kenaikan 3,5", [3.5]) is True
        assert angka_lolos("kenaikan 3,5", [3.4]) is False

    def test_ribuan_titik_diterima_untuk_nilai_int(self):
        # bukti utama: "73.708" pada teks == 73708 pada data
        assert angka_lolos("Omzet Rp73.708", [73708]) is True
        assert angka_melanggar("Omzet Rp73.708", [73708]) == []

    def test_persen_dari_data(self):
        assert angka_lolos("margin 12%", [12]) is True
        assert angka_lolos("margin 12,5%", [12.5]) is True

    def test_angka_dari_pertanyaan_diizinkan(self):
        diizinkan = kumpulkan_angka_diizinkan(
            "omzet tahun 2026?", [[850000000.0]], 1)
        assert angka_lolos("omzet tahun 2026 mencapai Rp850.000.000",
                           diizinkan) is True
        # tanpa pertanyaan, 2026 adalah karangan -> ditolak
        diizinkan_tanpa = kumpulkan_angka_diizinkan(
            "omzet?", [[850000000.0]], 1)
        assert angka_lolos("omzet tahun 2026 mencapai Rp850.000.000",
                           diizinkan_tanpa) is False

    def test_angka_karangan_ditolak(self):
        diizinkan = kumpulkan_angka_diizinkan(
            "omzet bulan ini?", [[73708.0]], 1)
        assert angka_lolos("Omzet Rp75.000", diizinkan) is False
        assert angka_melanggar("Omzet Rp75.000", diizinkan) == [75000.0]

    def test_juta_tidak_diekspansi_ditolak(self):
        # "1,5 juta" -> 1.5; data 1.500.000 -> 1.5 TIDAK diizinkan
        diizinkan = kumpulkan_angka_diizinkan(
            "omzet bulan ini?", [[1500000.0]], 1)
        assert angka_lolos("omzet 1,5 juta", diizinkan) is False
        # penulisan lengkap yang benar lolos
        assert angka_lolos("omzet Rp1.500.000", diizinkan) is True

    def test_3_14_tetap_desimal(self):
        # 3.14 diekstrak 3.14 (bukan 314 ribuan) -> cocok data 3.14
        assert ekstrak_angka("rasio 3.14") == [3.14]
        assert angka_lolos("rasio 3.14", [3.14]) is True
        assert angka_lolos("rasio 3.14", [314]) is False

    def test_row_count_dan_semua_nilai_rows_diizinkan(self):
        diizinkan = kumpulkan_angka_diizinkan(
            "berapa?", [[1.0, 2.0], [3.5]], 2)
        assert angka_lolos("2 baris, nilai 1, 2, dan 3,5", diizinkan) is True

    def test_diizinkan_tak_valid_diabaikan(self):
        # elemen non-numerik pada himpunan diizinkan tidak memicu error
        assert angka_lolos("ada 7 unit", [None, "abc", 7]) is True


# ===========================================================================
# buat_ringkasan — fake LLM (retry, number check, fail-open)
# ===========================================================================
class TestBuatRingkasan:
    def _panggil(self, outputs, catatan_llm=None, *, question="omzet bulan ini?",
                 data=None, ai_config=AI_CFG, error=None):
        catatan = catatan_llm if catatan_llm is not None else []

        async def llm(system, user, ai_cfg):
            if error is not None:
                raise error
            catatan.append({"system": system, "user": user})
            return outputs[min(len(catatan) - 1, len(outputs) - 1)]

        d = data or DATA
        return _run(buat_ringkasan(
            question, d["columns"], d["rows"], d["row_count"], ai_config,
            llm_call_fn=llm))

    def test_valid_metode_llm(self):
        catatan = []
        hasil = self._panggil([JSON_VALID], catatan)
        assert hasil == {"ringkasan": "Omzet bulan ini Rp850.000.000 dari 2 "
                                     "baris data.",
                         "saran": ["omzet bulan lalu?", "omzet per sales?"],
                         "metode": "llm"}
        assert len(catatan) == 1  # tanpa retry
        # prompt memuat pertanyaan, kolom, data, dan row_count
        assert "omzet bulan ini?" in catatan[0]["user"]
        assert "omzet" in catatan[0]["user"] and "TOTAL BARIS: 2" \
            in catatan[0]["user"]
        assert "850000000.0" in catatan[0]["user"]
        # system prompt: batas kalimat + larangan menyingkat angka
        assert "MAKSIMAL 2 kalimat" in catatan[0]["system"]
        assert "WAJIB PERSIS" in catatan[0]["system"]

    def test_json_rusak_retry_sukses(self):
        catatan = []
        hasil = self._panggil(["ini bukan json {{{", JSON_VALID], catatan)
        assert hasil["metode"] == "llm"
        assert hasil["ringkasan"].startswith("Omzet bulan ini")
        assert len(catatan) == 2  # 1 panggilan + 1 retry
        # retry membawa umpan balik error validator
        assert "PERCOBAAN SEBELUMNYA DITOLAK" in catatan[1]["user"]

    def test_angka_karangan_retry_dan_tetap_gagal_template(self):
        json_jahat = json.dumps({
            "ringkasan": "Omzet bulan ini Rp75.000.000.", "saran": ["s1"]})
        catatan = []
        hasil = self._panggil([json_jahat, json_jahat], catatan)
        # ringkasan yang gagal number check TIDAK pernah dikembalikan
        assert hasil == {"ringkasan": None, "saran": [], "metode": "template"}
        assert len(catatan) == 2  # tepat 1 retry
        # umpan balik retry MENYEBUT angka pelanggar
        assert "TIDAK berasal dari data" in catatan[1]["user"]
        assert "75000000" in catatan[1]["user"]

    def test_angka_karangan_retry_lalu_lolos(self):
        json_jahat = json.dumps({
            "ringkasan": "Omzet bulan ini Rp75.000.000.", "saran": []})
        catatan = []
        hasil = self._panggil([json_jahat, JSON_VALID], catatan)
        assert hasil["metode"] == "llm"
        assert hasil["ringkasan"] == "Omzet bulan ini Rp850.000.000 dari 2 " \
                                     "baris data."

    def test_rows_kosong_skip_tanpa_llm(self):
        catatan = []
        hasil = self._panggil([JSON_VALID], catatan,
                              data={"columns": ["omzet"], "rows": [],
                                    "row_count": 0})
        assert hasil == {"ringkasan": None, "saran": [], "metode": "template"}
        assert catatan == []  # LLM tidak dipanggil sama sekali

    def test_1x1_numerik_template_tanpa_llm(self):
        catatan = []
        hasil = self._panggil(
            [JSON_VALID], catatan,
            data={"columns": ["omzet"], "rows": [[850000000.0]],
                  "row_count": 1})
        assert hasil == {"ringkasan": "Hasil: 850000000.", "saran": [],
                         "metode": "template"}
        assert catatan == []
        # Decimal tampil apa adanya (persis dari data, tanpa konversi float)
        hasil_d = self._panggil(
            [JSON_VALID], [],
            data={"columns": ["omzet"], "rows": [[Decimal("73.708")]],
                  "row_count": 1})
        assert hasil_d["ringkasan"] == "Hasil: 73.708."

    def test_1x1_non_numerik_dengan_ai_config_none_tanpa_llm(self):
        # nilai teks bukan kasus trivial; ai_config None -> tanpa LLM -> None
        catatan = []
        hasil = self._panggil(
            [JSON_VALID], catatan, ai_config=None,
            data={"columns": ["status"], "rows": [["lunas"]],
                  "row_count": 1})
        assert hasil == {"ringkasan": None, "saran": [], "metode": "template"}
        assert catatan == []

    def test_saran_lebih_dari_3_dipotong_dan_kosong_dibuang(self):
        json_banyak = json.dumps({
            "ringkasan": "Omzet bulan ini Rp850.000.000 dari 2 baris data.",
            "saran": ["a", "  ", "", "b", "c", "d", None, 5]})
        hasil = self._panggil([json_banyak])
        assert hasil["saran"] == ["a", "b", "c"]  # maks 3, kosong dibuang

    def test_llm_exception_fail_open_template(self):
        from app.services.query_planner import PlanningError
        catatan = []
        hasil = self._panggil([], catatan, error=PlanningError("gateway down"))
        assert hasil == {"ringkasan": None, "saran": [], "metode": "template"}
        assert catatan == []  # exception sebelum pencatatan output

    def test_parse_gagal_dua_kali_template(self):
        catatan = []
        hasil = self._panggil(["aaa", "bbb"], catatan)
        assert hasil == {"ringkasan": None, "saran": [], "metode": "template"}
        assert len(catatan) == 2

    def test_prompt_maks_20_baris_pertama(self):
        rows = [[float(i)] for i in range(25)]  # 0..24
        # ringkasan memakai angka dari data (25 = row_count, 24 = nilai)
        json_data = json.dumps({
            "ringkasan": "Ada 25 baris data, nilai teratas 24.",
            "saran": ["lihat baris lain?"]})
        catatan = []
        hasil = self._panggil([json_data], catatan,
                              data={"columns": ["id"], "rows": rows,
                                    "row_count": 25})
        assert hasil["metode"] == "llm"
        # hanya 20 baris pertama di prompt: "[19.0]" ada, "[20.0]" tidak
        assert "[19.0]" in catatan[0]["user"]
        assert "[20.0]" not in catatan[0]["user"]
        assert "25 baris total" in catatan[0]["user"]
        assert "TOTAL BARIS: 25" in catatan[0]["user"]




def test_angka_negatif_pada_data_cocok_hanya_bila_narasi_menandainya_negatif():
    from app.services.presenter import angka_melanggar
    diizinkan = [-18224340792.0, 1.0]
    # tanda minus atau kata kerugian menunjukkan narasi memang menyebut nilai negatif itu
    assert angka_melanggar('Laba unit: -18.224.340.792.', diizinkan) == []
    assert angka_melanggar('Laba unit minus 18.224.340.792.', diizinkan) == []
    assert angka_melanggar('Rugi sebesar 18.224.340.792.', diizinkan) == []
    # angka polos tanpa tanda atau kata kerugian bukan nilai negatif: tetap dianggap salah
    assert angka_melanggar('Laba unit 18.224.340.792.', diizinkan) == [18224340792.0]
    assert angka_melanggar('Laba unit sebesar 18.224.340.792 naik.', diizinkan) == [18224340792.0]


def test_tanda_minus_tidak_membuat_angka_positif_data_salah_cocok_dan_tidak_membuka_angka_lain():
    from app.services.presenter import angka_melanggar
    # tanda minus pada angka yang di data positif: nilai -50 tidak ada di data
    assert angka_melanggar('Selisih -50.', [50.0]) == [50.0]
    # nilai negatif yang diizinkan tidak membuka angka lain
    assert angka_melanggar('Laba -18.224.340.792 dan 999.', [-18224340792.0]) == [999.0]
    # rentang tahun bukan angka negatif
    assert angka_melanggar('Periode 2023-2024.', [2023.0, 2024.0]) == []
