"""Klasifikasi ulang kegagalan dan skrip korpus membaca percobaan SQL dari tabel anak, hasilnya sama dengan JSON lama.

Log disemai di transaksi yang selalu di-rollback (`_semai_log` menulis kepala dan baris anak seperti `tulis_audit`),
lalu pembaca baru dibandingkan dengan pembacaan lama dari `ai_json_filter->sql_attempts` (rujukan beku di tes ini).
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from app.services.vanna_audit import _refresh_recorded_sql_failure
from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan
from tests.test_sql_router_integrasi import _admin, _semai_log

pytestmark = pytest.mark.integration

_spec = importlib.util.spec_from_file_location(
    "korpus_gerbang_integrasi", Path(__file__).resolve().parents[1] / "scripts" / "korpus_gerbang.py")
kg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kg)


def _ditolak(gate, alasan):
    return {"sql": f"SELECT {gate}", "ok": False, "gate": gate, "reason": alasan}


def _lolos(sql="SELECT 1"):
    return {"sql": sql, "ok": True, "gate": ""}


# (nama, ai_json_filter, generated_sql, penolakan_yang_diharapkan atau None)
KASUS = [
    ("campuran: bukan objek dilewati, penolakan terakhir menang",
     {"sql_attempts": [_ditolak("whitelist", "kolom x"), _lolos(), 5, _ditolak("explain", "cost besar"), _lolos("SELECT 2")]},
     "SELECT 2", ("explain", "cost besar")),
    ("larik kosong dengan generated_sql (baris tunggal sintetis)", {"sql_attempts": []}, "SELECT t", None),
    ("tanpa kunci sql_attempts, ada generated_sql", {"category": "data_query"}, "SELECT t", None),
    ("semua percobaan lolos", {"sql_attempts": [_lolos(), _lolos("SELECT 2")]}, "SELECT 2", None),
    ("hanya tab fan-out yang ditolak", {"tab_sql_attempts": {"Stok": [_ditolak("intent", "tab")]}}, "SELECT t", None),
    ("tingkat log lolos, tab fan-out ditolak",
     {"sql_attempts": [_lolos()], "tab_sql_attempts": {"Stok": [_ditolak("intent", "tab")]}}, "SELECT 1", None),
    ("ai_json_filter NULL", None, "SELECT t", None),
    ("sql_attempts bukan larik", {"sql_attempts": "x"}, "SELECT t", None),
    ("penolakan tunggal", {"sql_attempts": [_ditolak("whitelist", "tabel y")]}, None, ("whitelist", "tabel y")),
]


def _rujukan_lama(ai_json):
    """Perilaku lama: penolakan terakhir dari larik `sql_attempts` JSON (elemen objek saja)."""
    attempts = ai_json.get("sql_attempts", []) if isinstance(ai_json, dict) else []
    return next((a for a in reversed(attempts) if isinstance(a, dict) and not a.get("ok")), None) \
        if isinstance(attempts, list) else None


@pytest.mark.parametrize("nama, ai_json, sql, harap", KASUS, ids=[k[0] for k in KASUS])
def test_klasifikasi_ulang_dari_tabel_anak_sama_dengan_json_lama(nama, ai_json, sql, harap):
    lama = _rujukan_lama(ai_json)
    assert (None if lama is None else (lama["gate"], lama["reason"])) == harap  # rujukan sendiri tidak salah

    async def uji(conn):
        cabang, _ = await _cabang_dan_sumber(conn)
        user = await _admin(conn)
        id_log = await _semai_log(conn, cabang, ai_json, sql, status="error", user_id=user["user_id"])
        gagal = {"stage": "sql_check", "audit_id": id_log, "executed_queries": 0, "safe_reason": "lama", "question": "q"}
        baru = await _refresh_recorded_sql_failure(conn, user, cabang, gagal)
        if harap is None:
            assert baru is gagal
        else:
            assert (baru["admin_detail"]["gate"], baru["admin_detail"]["reason"]) == harap
        # pemilik lain atau cabang lain tidak membaca log ini
        lain = {**user, "user_id": user["user_id"] + 1_000_000}
        assert await _refresh_recorded_sql_failure(conn, lain, cabang, gagal) is gagal
        assert await _refresh_recorded_sql_failure(conn, user, cabang + "X", gagal) is gagal
    _jalan(uji)


def test_skrip_korpus_membaca_tabel_anak_dan_kandidatnya_sama_dengan_json_lama():
    async def uji(conn):
        cabang, _ = await _cabang_dan_sumber(conn)
        konteks = {"tanggal": "2026-01-01"}
        semua = [
            {"request_context": konteks,
             "sql_attempts": [_lolos("SELECT a"), 5, {**_ditolak("explain", "z"), "sql": "SELECT b",
                                                      "request_context": {"k": 1}}]},
            {"sql_attempts": [_lolos("SELECT c")], "tab_sql_attempts": {"Stok": [_lolos("SELECT tab")]}},
            {"sql_attempts": []}, {"category": "x"}, {"sql_attempts": "x"},
            {"tab_sql_attempts": {"Stok": [_lolos("SELECT tab saja")]}},
        ]
        for ai in semua:
            await _semai_log(conn, cabang, ai, "SELECT generated")
        lama_baris = []
        for b in await conn.fetch("SELECT id, prompt_text, ai_json_filter FROM audit_logs WHERE branch_code = $1 "
                                  "AND ai_json_filter ? 'sql_attempts' ORDER BY id", cabang):
            b = dict(b)
            b["ai_json_filter"] = json.loads(b["ai_json_filter"])
            if not isinstance(b["ai_json_filter"]["sql_attempts"], list):
                continue  # kode lama gagal pada nilai bukan larik; kandidatnya nol
            b["ai_json_filter"]["sql_attempts"] = [a for a in b["ai_json_filter"]["sql_attempts"] if isinstance(a, dict)]
            lama_baris.append(b)
        lama = kg.kandidat_dari_audit(lama_baris)
        baru = kg.kandidat_dari_audit(await kg.ambil_baris_audit(conn, cabang))
        assert [k["sql"] for k in baru] == ["SELECT a", "SELECT b", "SELECT c"]
        assert baru == lama
        assert baru[0]["request_context"] == konteks and baru[1]["request_context"] == {"k": 1}
        # hanya log yang punya percobaan tingkat log (bukan tunggal/tab) yang ikut; `hari` dan urutan menurun
        baris = await kg.ambil_baris_audit(conn, cabang, 30, terbaru_dulu=True)
        assert len(baris) == 2 and baris[0]["id"] > baris[1]["id"]
        assert await kg.ambil_baris_audit(conn, cabang + "X") == []
    _jalan(uji)
