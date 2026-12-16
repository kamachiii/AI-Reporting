"""Endpoint Panggilan LLM: baris dibaca dari tabel anak `audit_llm_panggilan` dengan pool palsu yang merekam SQL +
parameter. Isi baris dan kueri terhadap PostgreSQL nyata diuji di `test_audit_log_turunan_integrasi.py`."""
import json
from datetime import datetime, timezone
from decimal import Decimal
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
TOKEN_KOSONG = dict(token_prompt=None, token_completion=None, token_cached=None, token_total=None)


def _row(trace, log_id=7, indeks=0, tab="", **ganti):
    """Baris hasil SELECT tabel anak: kolom turunan dibaca dari `trace` seperti penulis, `elemen` berupa teks JSONB."""
    isi = trace if isinstance(trace, dict) else {}
    durasi = isi.get("duration_ms")
    baris = {"log_id": log_id, "tab": tab, "indeks": indeks, "created_at": WAKTU, "branch_code": "TST_01",
             "user_name": "tester01", "fase": isi.get("phase"), "hasil": isi.get("outcome"),
             "provider_model": isi.get("provider_model"),
             "durasi_ms": None if durasi is None else Decimal(str(durasi)), **TOKEN_KOSONG,
             "elemen": json.dumps(trace) if not isinstance(trace, str) else trace}
    return {**baris, **ganti}


def _pool(rows=(), total=None):
    rows = list(rows)
    return MagicMock(fetchval=AsyncMock(return_value=len(rows) if total is None else total),
                     fetch=AsyncMock(return_value=rows))


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def klien(monkeypatch):
    pool = _pool()
    monkeypatch.setattr("app.routers.admin.audit_logs_turunan.get_core_pool", AsyncMock(return_value=pool))
    app.dependency_overrides[require_platform_admin] = lambda: {"role": "admin", "user_id": 1}
    try:
        yield TestClient(app), pool
    finally:
        app.dependency_overrides.pop(require_platform_admin, None)


async def _urut(pool, sort_by):
    await svc.cari_llm(pool, sort_by=sort_by, **KOSONG)
    return pool.fetch.call_args.args[0]


@pytest.mark.anyio
async def test_baris_dibaca_dari_kolom_tabel_anak_dengan_bentuk_respons_lama():
    trace = {"index": 2, "phase": "sql_repair", "outcome": "response", "duration_ms": 1234,
             "provider_model": "openai/gpt-x", "tool_call_count": 1, "prompt_chars": {"system": 10}}
    baris = _row(trace, log_id=7, indeks=1, token_prompt=100, token_completion=20, token_cached=40, token_total=120)
    pool = _pool([baris], total=1)
    hasil = await svc.cari_llm(pool, **KOSONG)
    assert hasil["total"] == 1 and hasil["page"] == 1 and hasil["per_page"] == 20
    isi = hasil["data"][0]
    assert list(isi) == ["id", "log_id", "tab", "indeks", "created_at", "branch_code", "user_name", "provider_model",
                         "fase", "hasil", "durasi_ms", "token", "trace"]
    assert isi["id"] == "7:1" and isi["log_id"] == 7 and isi["indeks"] == 1 and isi["tab"] == ""
    assert (isi["fase"], isi["hasil"], isi["durasi_ms"]) == ("sql_repair", "response", 1234)
    assert isinstance(isi["durasi_ms"], int)  # NUMERIC bulat tampil sebagai angka JSON, bukan Decimal/teks
    assert isi["provider_model"] == "openai/gpt-x" and isi["user_name"] == "tester01"
    assert isi["token"] == {"prompt": 100, "completion": 20, "cached": 40, "total": 120}
    assert isi["trace"] == trace
    sql = pool.fetch.call_args.args[0]
    assert "FROM audit_llm_panggilan a JOIN audit_logs al ON al.id = a.audit_id LEFT JOIN users u ON u.id = al.user_id" in sql
    assert "jsonb_array_elements" not in sql and "ai_json_filter" not in sql  # tanpa membuka JSON log
    sqlglot.parse_one(sql.replace("$", ":p"), read="postgres")  # sintaks dasar masih sah


@pytest.mark.anyio
async def test_durasi_desimal_menjadi_float_dan_null_tetap_null():
    desimal = (await svc.cari_llm(_pool([_row({"duration_ms": 12.5})]), **KOSONG))["data"][0]
    assert desimal["durasi_ms"] == 12.5 and isinstance(desimal["durasi_ms"], float)
    assert isinstance(json.loads(json.dumps(desimal["durasi_ms"])), float)
    kosong = (await svc.cari_llm(_pool([_row({"phase": "initial"})]), **KOSONG))["data"][0]
    assert kosong["durasi_ms"] is None and kosong["fase"] == "initial" and kosong["hasil"] is None
    assert kosong["token"] == {"prompt": None, "completion": None, "cached": None, "total": None}
    assert svc.angka(float("nan")) is None and svc.angka(True) is None and svc.angka(2.5) == 2.5


@pytest.mark.anyio
async def test_elemen_buruk_tidak_galat():
    hasil = await svc.cari_llm(_pool([_row("bukan json"), _row("[1,2]"), _row(None, elemen=None)]), **KOSONG)
    assert [b["trace"] for b in hasil["data"]] == [{}, {}, {}]
    assert svc.json_aman(None) is None and svc.json_aman("{rusak") is None and svc.json_aman('{"a":1}') == {"a": 1}


def test_id_baris_polos_untuk_tingkat_log_dan_tersandi_untuk_fanout():
    assert svc.id_baris(7, "", 3) == "7:3"
    assert svc.id_baris(7, "Penjualan", 0) == "7:Penjualan:0"
    assert svc.id_baris(7, "a/b:c d", 2) == "7:a%2Fb%3Ac%20d:2"
    assert svc.id_baris(7, "Penjualan \u00e9", 1) == "7:Penjualan%20%C3%A9:1"


@pytest.mark.anyio
async def test_baris_fanout_membawa_tab_dan_id_bersandi():
    pool = _pool([_row({"phase": "initial"}, log_id=9, indeks=0, tab="Stok/Gudang: A"),
                  _row({"phase": "initial"}, log_id=9, indeks=0)], total=2)
    fanout, biasa = (await svc.cari_llm(pool, **KOSONG))["data"]
    assert fanout["tab"] == "Stok/Gudang: A" and fanout["id"] == "9:Stok%2FGudang%3A%20A:0"
    assert fanout["log_id"] == 9 and fanout["indeks"] == 0
    assert biasa["tab"] == "" and biasa["id"] == "9:0"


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
async def test_total_adalah_count_pada_from_where_yang_sama_dan_offset_terikat():
    pool = _pool([], total=3)
    hasil = await svc.cari_llm(pool, page=9, per_page=10, branch_code="TST_01", fase=["initial"])
    assert hasil == {"data": [], "total": 3, "page": 9, "per_page": 10}
    assert pool.fetch.call_args.args[-2:] == (10, 80)
    sql = pool.fetch.call_args.args[0]
    assert "LIMIT $3 OFFSET $4" in sql
    hitung = pool.fetchval.call_args.args[0]
    assert hitung.startswith("SELECT COUNT(*) FROM audit_llm_panggilan a JOIN audit_logs al")
    assert sql.split(" FROM ", 1)[1].split(" ORDER BY")[0] == hitung.split(" FROM ", 1)[1]
    assert pool.fetchval.call_args.args[1:] == ("TST_01", ["initial"])


@pytest.mark.anyio
async def test_filter_fase_hasil_provider_dan_q_terikat_parameter():
    pool = _pool([], total=0)
    await svc.cari_llm(pool, q="50%_", fase=["initial"], hasil=["error"], provider=["gpt_%"], **KOSONG)
    sql, *params = pool.fetchval.call_args.args
    assert params == ["%50\\%\\_%", ["initial"], ["error"], ["%gpt\\_\\%%"]]
    assert "a.fase = ANY($2::text[])" in sql and "a.hasil = ANY($3::text[])" in sql
    assert "a.provider_model ILIKE ANY($4::text[])" in sql
    assert " OR a.provider_model ILIKE $1)" in sql  # q ikut mencari di provider_model
    assert "a.audit_id = ANY(ARRAY(SELECT al.id FROM audit_logs al WHERE al.prompt_text ILIKE $1" in sql  # q lewat indeks
    assert "50%" not in sql and "gpt_" not in sql and "initial" not in sql


@pytest.mark.anyio
async def test_sort_by_tidak_valid_ditolak_dan_urutan_whitelist():
    from app.services.galat_domain import PermintaanDitolak
    with pytest.raises(PermintaanDitolak):
        await svc.cari_llm(_pool(), sort_by="al.id; DROP TABLE x", **KOSONG)
    sql = await _urut(_pool(), "created_at")
    assert "ORDER BY al.created_at DESC NULLS LAST, al.id DESC, a.tab ASC, a.indeks ASC" in sql
    for arah in ("asc", "desc"):
        pool = _pool()
        await svc.cari_llm(pool, sort_by="durasi", sort_dir=arah, **KOSONG)
        assert f"ORDER BY a.durasi_ms {arah.upper()} NULLS LAST, al.id DESC, a.tab ASC, a.indeks ASC" \
            in pool.fetch.call_args.args[0]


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
    pool.fetch.return_value = [_row({"phase": "initial", "outcome": "response", "duration_ms": 5}, token_total=9)]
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
