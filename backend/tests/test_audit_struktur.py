"""Modul murni `audit_struktur`: kepala log dan aksi admin dari satu aturan (spec 2026-12-15)."""
from __future__ import annotations

import pytest

from app.services.audit_struktur import (Kepala, hasil_log, kategori_log, kepala_dari_log, teks_jsonb,
                                         tindakan_admin)


def test_kategori_category_lalu_mode_lalu_bawaan():
    assert kategori_log({"category": "golden_set_eval", "mode": "x"}) == "golden_set_eval"
    assert kategori_log({"mode": "verification_probe"}) == "verification_probe"
    assert kategori_log({}) == "data_query"
    assert kategori_log({"category": None, "mode": None}) == "data_query"


def test_kategori_bukan_string_meniru_operator_teks():
    assert kategori_log({"category": 5}) == "5"
    assert kategori_log({"category": True}) == "true"
    assert kategori_log({"category": False}) == "false"
    assert kategori_log({"category": None, "mode": "admin"}) == "admin"
    assert kategori_log({"category": {"a": 1}}) == '{"a": 1}'
    assert kategori_log({"category": ""}) == ""


def test_teks_jsonb_meniru_operator_teks():
    assert teks_jsonb(None) is None
    assert teks_jsonb("abc") == "abc"
    assert teks_jsonb(True) == "true"
    assert teks_jsonb(7) == "7"
    assert teks_jsonb([1, "é"]) == '[1, "é"]'


@pytest.mark.parametrize("nilai", [None, [], "teks", 5, True])
def test_ai_json_bukan_dict_bawaan_data_query(nilai):
    assert kategori_log(nilai) == "data_query"
    kepala = kepala_dari_log(ai_json=nilai, status="success")
    assert kepala == Kepala("data_query", "pengguna", None, None, None, "success")


def test_kelas_admin_uji_pengguna():
    assert kepala_dari_log(ai_json={"category": "company_admin_assignment"}, status="success").kelas == "admin"
    assert kepala_dari_log(ai_json={"mode": "golden_set_eval"}, status="success").kelas == "uji"
    assert kepala_dari_log(ai_json={"category": "data_query"}, status="success").kelas == "pengguna"
    assert kepala_dari_log(ai_json=None, status="success").kelas == "pengguna"


def test_provider_model_jalur_kosong_menjadi_none():
    kepala = kepala_dari_log(ai_json={"provider": "openai", "model": "", "jalur_jawaban": 3}, status="success")
    assert (kepala.provider, kepala.model, kepala.jalur_jawaban) == ("openai", None, "3")


def test_hasil_partial_dari_status_dan_failure_code():
    assert hasil_log("partial", {}) == "partial"
    assert hasil_log("success", {"failure": {"code": "partial_result"}}) == "partial"
    assert hasil_log("error", {"trace": {"failure": {"code": "partial_result"}}}) == "partial"
    assert hasil_log("success", {"failure": {"code": "lain"}}) == "success"


def test_hasil_error_rejected_other():
    assert hasil_log("error", None) == "error"
    assert hasil_log("failed", {}) == "error"
    assert hasil_log("rejected", {}) == "rejected"
    assert hasil_log("success", []) == "success"
    assert hasil_log("pending", {}) == "other"
    assert hasil_log(None, "teks") == "other"


def test_hasil_string_mentah_adalah_skalar_bukan_json_terdecode():
    teks = '{"failure":{"code":"partial_result"}}'
    assert hasil_log("success", teks) == "success"
    assert hasil_log("pending", teks) == "other"
    assert kategori_log('{"category":"admin"}') == "data_query"


def test_aksi_dari_json_atau_kategori():
    assert tindakan_admin(ai_json={"aksi": "user-create"}, prompt_text="[user-create] budi",
                          kategori="admin")[0] == "user-create"
    assert tindakan_admin(ai_json={"aksi": ""}, prompt_text="x", kategori="admin")[0] == "admin"
    assert tindakan_admin(ai_json={"aksi": 5}, prompt_text="x", kategori="admin")[0] == "admin"
    assert tindakan_admin(ai_json=None, prompt_text="x", kategori="admin_error_incident")[0] == "admin_error_incident"


def test_objek_dari_prompt():
    assert tindakan_admin(ai_json={}, prompt_text="[user-create] budi", kategori="admin")[1] == "budi"
    assert tindakan_admin(ai_json={}, prompt_text="tanpa awalan", kategori="admin")[1] == "tanpa awalan"
    assert tindakan_admin(ai_json={}, prompt_text=None, kategori="admin")[1] is None
