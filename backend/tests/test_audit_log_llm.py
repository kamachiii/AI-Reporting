"""Endpoint Panggilan LLM: baris diturunkan dari `llm_call_trace` dengan pool palsu yang merekam SQL + parameter."""
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
import sqlglot
from fastapi.testclient import TestClient

from app.core.security import require_platform_admin
from app.main import app
from app.services import audit_log_turunan as svc
from tests.test_admin_dua_tingkat import _token, pool_guard  # noqa: F401  (fixture guard asli, pool tiruan)

WAKTU = datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc)
KOSONG = dict(page=1, per_page=20)


def _row(trace, usage=None, log_id=7, indeks=0, **extra):
    return {"log_id": log_id, "indeks": indeks, "created_at": WAKTU, "branch_code": "TST_01",
            "user_name": "tester01", "trace": json.dumps(trace) if not isinstance(trace, str) else trace,
            "usage": json.dumps(usage) if usage is not None and not isinstance(usage, str) else usage, **extra}


def _pool(rows=(), total=None):
    rows = list(rows)
    return MagicMock(fetchval=AsyncMock(return_value=len(rows) if total is None else total),
                     fetch=AsyncMock(return_value=rows))


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def jalur_penuh(monkeypatch):
    """Paksa jalur penuh (COUNT dan halaman membuka JSON); jalur cepat punya tes sendiri di bawah."""
    monkeypatch.setattr(svc, "jalur_cepat", lambda **_: False)


@pytest.fixture
def klien(monkeypatch):
    pool = _pool()
    monkeypatch.setattr("app.routers.admin.audit_logs_turunan.get_core_pool", AsyncMock(return_value=pool))
    app.dependency_overrides[require_platform_admin] = lambda: {"role": "admin", "user_id": 1}
    try:
        yield TestClient(app), pool
    finally:
        app.dependency_overrides.pop(require_platform_admin, None)


@pytest.mark.anyio
async def test_baris_diturunkan_dari_trace_dengan_token_berindeks_sama():
    trace = {"index": 2, "phase": "sql_repair", "outcome": "response", "duration_ms": 1234,
             "provider_model": "openai/gpt-x", "tool_call_count": 1, "prompt_chars": {"system": 10}}
    usage = {"prompt_tokens": 100, "completion_tokens": 20, "cached_tokens": 40, "total_tokens": 120}
    pool = _pool([_row(trace, usage, log_id=7, indeks=1)], total=1)
    hasil = await svc.cari_llm(pool, **KOSONG)
    assert hasil["total"] == 1 and hasil["page"] == 1 and hasil["per_page"] == 20
    baris = hasil["data"][0]
    assert baris["id"] == "7:1" and baris["log_id"] == 7 and baris["indeks"] == 1
    assert (baris["fase"], baris["hasil"], baris["durasi_ms"]) == ("sql_repair", "response", 1234)
    assert baris["provider_model"] == "openai/gpt-x" and baris["user_name"] == "tester01"
    assert baris["token"] == {"prompt": 100, "completion": 20, "cached": 40, "total": 120}
    assert baris["trace"] == trace
    sql = pool.fetch.call_args.args[0]
    assert "WITH ORDINALITY" in sql and "jsonb_array_elements" in sql
    assert "llm_per_call_usage" in sql and "(t.ord - 1)::int" in sql
    assert "jsonb_array_length(al.ai_json_filter->'stage_timing'->'llm_per_call_usage') = " \
           "jsonb_array_length(al.ai_json_filter->'stage_timing'->'llm_call_trace')" in sql
    sqlglot.parse_one(sql.replace("$", ":p"), read="postgres")  # sintaks dasar masih sah


@pytest.mark.anyio
async def test_token_null_bila_usage_tidak_selaras_dengan_trace():
    # Keselarasan diputuskan di SQL: usage hanya diambil bila array dan sama panjang dengan trace. Pool palsu
    # meniru keduanya: baris selaras membawa usage, baris tidak selaras membawa NULL (tanpa tebakan).
    trace = {"phase": "after_tool", "outcome": "response", "duration_ms": 10}
    usage = {"prompt_tokens": 5, "completion_tokens": 2, "cached_tokens": 1, "total_tokens": 7}
    selaras = (await svc.cari_llm(_pool([_row(trace, usage)]), **KOSONG))["data"][0]
    assert selaras["token"] == {"prompt": 5, "completion": 2, "cached": 1, "total": 7}
    tak_selaras = (await svc.cari_llm(_pool([_row(trace, None, indeks=1)]), **KOSONG))["data"][0]
    assert tak_selaras["token"] == {"prompt": None, "completion": None, "cached": None, "total": None}
    sql = svc.USAGE_SELARAS_SQL
    for syarat in ("jsonb_typeof(al.ai_json_filter->'stage_timing'->'llm_per_call_usage') = 'array'",
                   "jsonb_typeof(al.ai_json_filter->'stage_timing'->'llm_call_trace') = 'array'"):
        assert syarat in sql
    assert sql.startswith("CASE WHEN ") and sql.endswith("END") and "ELSE" not in sql  # tak selaras -> NULL


@pytest.mark.anyio
async def test_tanpa_usage_token_semua_null_dan_nilai_buruk_tidak_galat():
    trace = {"phase": 5, "outcome": ["x"], "duration_ms": "banyak", "provider_model": {"a": 1}}
    for usage in (None, "bukan json", '"teks"', "[1,2]", '{"prompt_tokens":"9","total_tokens":true}'):
        hasil = await svc.cari_llm(_pool([_row(trace, usage)]), **KOSONG)
        baris = hasil["data"][0]
        assert baris["token"] == {"prompt": None, "completion": None, "cached": None, "total": None}
        assert (baris["fase"], baris["hasil"], baris["durasi_ms"], baris["provider_model"]) == (None,) * 4
    hasil = await svc.cari_llm(_pool([_row("bukan json", None)]), **KOSONG)
    assert hasil["data"][0]["trace"] == {} and hasil["data"][0]["durasi_ms"] is None
    assert svc.angka(float("nan")) is None and svc.angka(True) is None and svc.angka(2.5) == 2.5


@pytest.mark.anyio
async def test_log_tanpa_trace_atau_trace_bukan_array_tidak_menghasilkan_baris():
    # Pengamanan bentuk ada di SQL (CASE jsonb_typeof = 'array'): tidak ada cast, jadi tidak ada galat per baris.
    pool = _pool([], total=0)
    hasil = await svc.cari_llm(pool, **KOSONG)
    assert hasil == {"data": [], "total": 0, "page": 1, "per_page": 20}
    sql = pool.fetch.call_args.args[0]
    assert "jsonb_typeof(al.ai_json_filter->'stage_timing'->'llm_call_trace') = 'array'" in sql
    assert "ELSE '[]'::jsonb END" in sql
    assert "jsonb_typeof(t.elem) = 'object'" in sql  # elemen non-objek dilewati
    assert "jsonb_typeof(al.ai_json_filter->'stage_timing'->'llm_per_call_usage') = 'array'" in sql
    # nilai durasi diurutkan lewat cast yang hanya berlaku untuk angka JSON
    kasar = await _urut(pool, "durasi")
    assert "jsonb_typeof(t.elem->'duration_ms') = 'number'" in kasar


async def _urut(pool, sort_by):
    await svc.cari_llm(pool, sort_by=sort_by, **KOSONG)
    return pool.fetch.call_args.args[0]


@pytest.mark.anyio
async def test_ai_json_filter_null_tidak_galat():
    # NULL -> NULL->'x' -> jsonb_typeof(NULL) bukan 'array' -> '[]': hasil kosong, bukan galat. Sisi Python:
    pool = _pool([], total=0)
    assert (await svc.cari_llm(pool, **KOSONG))["data"] == []
    assert svc.json_aman(None) is None and svc.json_aman("{rusak") is None and svc.json_aman('{"a":1}') == {"a": 1}
    assert svc.larik_aman("x") == "(CASE WHEN jsonb_typeof(x) = 'array' THEN x ELSE '[]'::jsonb END)"


@pytest.mark.anyio
async def test_log_mengalahkan_sumber():
    pool = _pool([], total=0)
    await svc.cari_llm(pool, sumber="pengguna", log=42, **KOSONG)
    sql, *params = pool.fetchval.call_args.args
    assert "al.id = $1" in sql and params == [42]
    assert "golden_set_eval" not in sql and "'pengguna'" not in sql
    await svc.cari_llm(pool, sumber="pengguna", **KOSONG)  # tanpa log: klausa kelas memakai literal, tanpa parameter
    sql, *params = pool.fetchval.call_args.args
    assert "al.kelas = 'pengguna'" in sql and "golden_set_eval" not in sql and params == []  # kolom kelas nyata
    await svc.cari_llm(pool, sumber="semua", **KOSONG)
    assert "al.kelas" not in pool.fetchval.call_args.args[0]


@pytest.mark.anyio
async def test_halaman_lewat_total_kosong_dan_offset_terikat(jalur_penuh):
    pool = _pool([], total=3)
    hasil = await svc.cari_llm(pool, page=9, per_page=10)
    assert hasil == {"data": [], "total": 3, "page": 9, "per_page": 10}
    assert pool.fetch.call_args.args[-2:] == (10, 80)
    sql = pool.fetch.call_args.args[0]
    assert "LIMIT $1 OFFSET $2" in sql
    # total dan data memakai FROM/WHERE yang sama, jadi jumlahnya sama dengan elemen turunan
    assert sql.split(" FROM ", 1)[1].split(" ORDER BY")[0] == pool.fetchval.call_args.args[0].split(" FROM ", 1)[1]


@pytest.mark.anyio
async def test_filter_fase_hasil_provider_dan_q_terikat_parameter():
    pool = _pool([], total=0)
    await svc.cari_llm(pool, q="50%_", fase=["initial"], hasil=["error"], provider=["gpt_%"], **KOSONG)
    sql, *params = pool.fetchval.call_args.args
    assert params == ["%50\\%\\_%", ["initial"], ["error"], ["%gpt\\_\\%%"]]
    assert "t.elem->>'phase' = ANY($2::text[])" in sql and "t.elem->>'outcome' = ANY($3::text[])" in sql
    assert "t.elem->>'provider_model' ILIKE ANY($4::text[])" in sql
    assert "COALESCE(t.elem->>'provider_model', '') ILIKE $1" in sql
    assert "50%" not in sql and "gpt_" not in sql and "initial" not in sql


@pytest.mark.anyio
async def test_sort_by_tidak_valid_ditolak_dan_urutan_whitelist():
    from app.services.galat_domain import PermintaanDitolak
    with pytest.raises(PermintaanDitolak):
        await svc.cari_llm(_pool(), sort_by="al.id; DROP TABLE x", **KOSONG)
    sql = await _urut(_pool(), "created_at")
    assert "ORDER BY al.created_at DESC NULLS LAST, al.id DESC, t.ord ASC" in sql
    pool = _pool()
    await svc.cari_llm(pool, sort_by="durasi", sort_dir="asc", **KOSONG)
    assert " ASC NULLS LAST, al.id DESC, t.ord ASC" in pool.fetch.call_args.args[0]


def test_endpoint_hasil_fase_tidak_valid_422_dan_q_wildcard_escape(klien):
    client, pool = klien
    for qs in ("hasil=bukan_hasil", "fase=bukan_fase", "sumber=semuanya", "log=0", "log=2147483648", "per_page=5", "period=abc"):
        assert client.get(f"/admin/audit-logs/llm?{qs}").status_code == 422, qs
    assert client.get("/admin/audit-logs/llm?sort_by=nama").status_code == 400
    assert pool.fetch.await_count == 0
    for hasil in svc.HASIL_VALID:
        assert client.get(f"/admin/audit-logs/llm?hasil={hasil}").status_code == 200
    for fase in svc.FASE_VALID:
        assert client.get(f"/admin/audit-logs/llm?fase={fase}").status_code == 200
    res = client.get("/admin/audit-logs/llm?q=a%25b_c")
    assert res.status_code == 200
    assert pool.fetchval.call_args.args[1] == "%a\\%b\\_c%"


def test_hasil_valid_sama_dengan_outcome_pembuat_jejak():
    import re
    from pathlib import Path
    sumber = (Path(__file__).parents[1] / "app/services/agen/vanna_agen.py").read_text(encoding="utf-8")
    ditulis = set(re.findall(r"outcome['\"]?\s*[:=]\s*['\"](\w+)['\"]", sumber))
    ditulis |= set(re.findall(r"'response' if [^\n]* else '(\w+)'", sumber))
    assert ditulis and ditulis <= set(svc.HASIL_VALID)


def test_tanggal_dan_rentang_divalidasi_seperti_aktivitas(klien):
    client, pool = klien
    assert client.get("/admin/audit-logs/llm?period=custom&date_from=2026-12-02&date_to=2026-12-01").status_code == 400
    assert client.get("/admin/audit-logs/llm?date_from=besok").status_code == 400
    assert client.get("/admin/audit-logs/llm?period=month&date_from=2026-12-01").status_code == 400
    assert client.get("/admin/audit-logs/llm?period=custom&date_from=9999-12-31&date_to=9999-12-31").status_code == 400
    assert client.get("/admin/audit-logs/llm?period=custom&date_from=2026-12-01&date_to=2026-12-02").status_code == 200
    assert client.get("/admin/audit-logs/llm?log=5&per_page=10&page=2").json() == {
        "data": [], "total": 0, "page": 2, "per_page": 10}


def test_respons_endpoint_membawa_baris_turunan(klien):
    client, pool = klien
    pool.fetch.return_value = [_row({"phase": "initial", "outcome": "response", "duration_ms": 5}, {"total_tokens": 9})]
    pool.fetchval.return_value = 1
    isi = client.get("/admin/audit-logs/llm").json()
    assert isi["total"] == 1 and isi["data"][0]["id"] == "7:0"
    assert isi["data"][0]["token"]["total"] == 9 and isi["data"][0]["created_at"].startswith("2026-12-01")


def test_llm_tidak_ditelan_rute_audit_id(klien):
    client, _ = klien
    res = client.get("/admin/audit-logs/llm")
    assert res.status_code == 200, res.text
    assert client.get("/admin/audit-logs/0").status_code == 422  # rute angka tetap menjaga dirinya
    assert client.get("/admin/audit-logs/2147483648").status_code == 422  # di atas int4: 422, bukan 500 asyncpg


@pytest.fixture
def jalur_guard(monkeypatch, pool_guard):
    pool = _pool()
    monkeypatch.setattr("app.routers.admin.audit_logs_turunan.get_core_pool", AsyncMock(return_value=pool))
    app.dependency_overrides.clear()
    return TestClient(app), {"Authorization": f"Bearer {_token(7)}"}, pool_guard


def test_tanpa_token_ditolak_dan_admin_perusahaan_403(jalur_guard):
    client, header, pool_guard = jalur_guard
    assert client.get("/admin/audit-logs/llm").status_code in (401, 403)
    pool_guard({"role": "user", "is_active": True, "platform_admin": False, "companies": ["LCL"]})
    assert client.get("/admin/audit-logs/llm", headers=header).status_code == 403
    pool_guard({"role": "user", "is_active": True, "platform_admin": True, "companies": []})
    assert client.get("/admin/audit-logs/llm", headers=header).status_code == 200
