"""Bukti sebelum migrasi 061: aplikasi berjalan tanpa kolom turunan 055/056 di `audit_logs`.

Tes membuang `kategori_log` (055) serta `jumlah_baris_llm` / `jumlah_baris_sql` (056) di dalam transaksi yang SELALU
di-rollback (DDL PostgreSQL transaksional), lalu memanggil setiap pembaca dan penulis audit. Kolom itu tidak pernah
benar-benar hilang dari database dev. `ALTER TABLE` meminta kunci ACCESS EXCLUSIVE: `lock_timeout` 3 detik dan tes
dilewati (dengan pesan) bila backend yang berjalan sedang menahan tabelnya, bukan menggantung.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import asyncpg
import pytest

from app.services import admin_dashboard, audit_log_admin, audit_log_data
from app.services import audit_log_turunan as turunan
from app.services.chat_pipeline import tulis_audit
from app.services.vanna_audit import _refresh_recorded_sql_failure
from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan
from tests.test_sql_router_integrasi import _admin, _pasang_057, _pasang_059, _semai_log

pytestmark = pytest.mark.integration

KOLOM_TURUNAN = ("kategori_log", "jumlah_baris_llm", "jumlah_baris_sql")
_WIB = timezone(timedelta(hours=7))


def _llm(durasi=5):
    return {"phase": "initial", "outcome": "response", "provider_model": "openai/gpt-x", "duration_ms": durasi}


def _atp(sql, ok=True, gate="", **ekstra):
    return {"sql": sql, "ok": ok, "gate": gate, **ekstra}


async def _buang_kolom_turunan(conn):
    await _pasang_057(conn)  # kolom kepala dan tabel `audit_tindakan_admin`
    await _pasang_059(conn)  # tabel anak
    await conn.execute("SET LOCAL lock_timeout = '3s'")
    try:
        await conn.execute("ALTER TABLE audit_logs " + ", ".join(f"DROP COLUMN IF EXISTS {k}" for k in KOLOM_TURUNAN))
    except asyncpg.exceptions.LockNotAvailableError:
        pytest.skip("audit_logs sedang dikunci proses lain (backend dev berjalan?): ALTER TABLE tidak mendapat kunci "
                    "dalam 3 detik; jalankan ulang saat tidak ada transaksi yang menahan tabel itu.")
    ada = await conn.fetchval("SELECT count(*) FROM information_schema.columns WHERE table_name = 'audit_logs' "
                              "AND column_name = ANY($1::text[])", list(KOLOM_TURUNAN))
    assert ada == 0


def test_aplikasi_berjalan_tanpa_kolom_turunan_055_056():
    async def uji(conn):
        await _buang_kolom_turunan(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        pengguna = await _admin(conn)
        uid = pengguna["user_id"]

        # --- penulis: tulis_audit (kepala + baris anak + tindakan admin) tanpa menyebut kolom turunan
        ai_chat = {"stage_timing": {"llm_call_trace": [_llm()]}, "sql_attempts": [_atp("SELECT 1")], "provider": "openai",
                   "model": "gpt-x"}
        baru = await tulis_audit(conn, user_id=uid, branch_code=cabang, prompt_text="uji tanpa kolom turunan",
                                 ai_json_filter=ai_chat, generated_sql="SELECT 1", execution_time_ms=5,
                                 status="success", error_message=None)
        assert isinstance(baru, int)
        assert await conn.fetchval("SELECT count(*) FROM audit_sql_percobaan WHERE audit_id = $1", baru) == 1
        assert await conn.fetchval("SELECT count(*) FROM audit_llm_panggilan WHERE audit_id = $1", baru) == 1

        # --- data semai: log biasa dengan percobaan ditolak, fan-out, uji, dan tindakan admin
        ditolak = await _semai_log(
            conn, cabang, {"stage_timing": {"llm_call_trace": [_llm(7)]},
                           "sql_attempts": [_atp("SELECT x", ok=False, gate="whitelist", reason="kolom x")]},
            None, status="error", user_id=uid)
        fanout = await _semai_log(
            conn, cabang, {"sql_attempts": [_atp("SELECT 2")],
                           "tab_sql_attempts": {"Stok": [_atp("SELECT s")]},
                           "tab_stage_timing": {"Stok": {"llm_call_trace": [_llm(3)]}}}, "SELECT 2", user_id=uid)
        uji_log = await _semai_log(conn, cabang, {"category": "golden_set_eval", "sql_attempts": [_atp("SELECT u")]},
                                   "SELECT u", user_id=uid)
        admin = await _semai_log(conn, cabang, {"category": "admin", "aksi": "user-create"}, None, user_id=uid)

        # --- tab Aktivitas dan opsi
        audit_log_data._cache_opsi.clear()
        try:
            for sumber in ("semua", "pengguna", "uji"):
                hasil = await audit_log_data.cari_log(
                    conn, page=1, per_page=50, status=None, result_status=None, category=None, provider=None, q=None,
                    branch_code=cabang, branch_codes=None, company_code=None, bounds=None, parsed_from=None,
                    parsed_to=None, sort_by="created_at", sort_dir="desc", sumber=sumber)
                assert hasil["total"] == len(hasil["data"]) > 0, sumber
            semua = await audit_log_data.cari_log(
                conn, page=1, per_page=50, status=None, result_status=None, category=None, provider=None, q=None,
                branch_code=cabang, branch_codes=None, company_code=None, bounds=None, parsed_from=None,
                parsed_to=None, sort_by="created_at", sort_dir="desc", sumber="semua")
            assert {baru, ditolak, fanout, uji_log, admin} <= {r["id"] for r in semua["data"]}
            opsi = await audit_log_data.opsi_log(conn)
            assert "data_query" in opsi["categories"]
        finally:
            audit_log_data._cache_opsi.clear()

        # --- detail: kuncinya tidak memuat kolom turunan, dan tidak gagal karena kolomnya tidak ada
        for id_log in (baru, ditolak, fanout, uji_log, admin):
            detail = await audit_log_data.detail_log(conn, id_log)
            assert not set(KOLOM_TURUNAN) & set(detail), set(detail)
            assert detail["log_category"] and detail["result_status"] and detail["id"] == id_log

        # --- tab Tindakan Admin, Panggilan LLM, Query SQL
        tindakan = await audit_log_admin.cari_admin(conn, page=1, per_page=50, branch_code=cabang)
        assert [r["id"] for r in tindakan["data"]] == [admin] and tindakan["data"][0]["aksi"] == "user-create"
        llm = await turunan.cari_llm(conn, page=1, per_page=200, branch_code=cabang, sumber="semua")
        sql = await turunan.cari_sql(conn, page=1, per_page=200, branch_code=cabang, sumber="semua")
        assert llm["total"] == len(llm["data"]) >= 3 and sql["total"] == len(sql["data"]) >= 5
        assert {r["log_id"] for r in sql["data"]} >= {baru, ditolak, fanout, uji_log}

        # --- dashboard (ringkasan, pembanding, rincian cabang)
        sekarang = datetime.now(_WIB)
        for kw in (dict(period="all"), dict(period="all", branch=cabang), dict(period="month", branch_codes=[cabang])):
            laporan = await admin_dashboard.dashboard_report(conn, now=sekarang, **kw)
            assert laporan["activity"]["total"] >= 0 and "branch_breakdown" in laporan
        per_cabang = await admin_dashboard.dashboard_report(conn, now=sekarang, period="all", branch=cabang)
        assert per_cabang["activity"]["total"] == 5

        # --- klasifikasi ulang kegagalan dari tabel anak
        gagal = {"stage": "sql_check", "audit_id": ditolak, "executed_queries": 0, "safe_reason": "lama", "question": "q"}
        ulang = await _refresh_recorded_sql_failure(conn, pengguna, cabang, gagal)
        assert ulang["admin_detail"]["gate"] == "whitelist"
    _jalan(uji)
