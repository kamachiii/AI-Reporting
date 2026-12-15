"""Endpoint Query SQL: baris diturunkan dari `sql_attempts` (+ baris tunggal dari `generated_sql`) dengan pool palsu
yang merekam SQL + parameter. Pengamanan bentuk JSON ada di SQL (tanpa cast yang bisa gagal), konversi di Python."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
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
APP = Path(__file__).parents[1] / "app"


def _row(elem, log_id=7, indeks=0, tunggal=False, status_log="success", **extra):
    return {"log_id": log_id, "indeks": indeks, "created_at": WAKTU, "branch_code": "TST_01",
            "user_name": "tester01", "elem": json.dumps(elem) if not isinstance(elem, str) else elem,
            "tunggal": tunggal, "status_log": status_log, **extra}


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


@pytest.mark.parametrize("elem, harapan", [
    ({"ok": True, "gate": ""}, "lolos"),
    ({"ok": False, "gate": "eksekusi"}, "gagal_eksekusi"),
    ({"ok": False, "gate": "intent"}, "ditolak_gerbang"),
    ({"gate": "eksekusi"}, "gagal_eksekusi"),  # ok hilang -> bukan lolos; gate eksekusi tetap gagal eksekusi
    ({"sql": "SELECT 1"}, "ditolak_gerbang"),  # ok dan gate hilang
    ({"ok": "true", "gate": "intent"}, "ditolak_gerbang"),  # hanya boolean true yang lolos
    ({"ok": 1}, "ditolak_gerbang"),
])
def test_hasil_sql_tiga_nilai(elem, harapan):
    assert svc.hasil_sql(elem) == harapan
    assert harapan in svc.HASIL_SQL_VALID


def test_hasil_tunggal_dari_status_log():
    assert svc.hasil_tunggal("success") == "lolos"
    assert svc.hasil_tunggal("error") == "gagal_eksekusi" and svc.hasil_tunggal(None) == "gagal_eksekusi"


def test_konstanta_sql_hasil_dibangun_dari_nilai_python():
    # CASE untuk filter di SQL memakai nama hasil yang sama dengan hasil_sql (satu sumber: HASIL_*).
    for nilai in svc.HASIL_SQL_VALID:
        assert f"'{nilai}'" in svc.HASIL_ATTEMPT_SQL or f"'{nilai}'" in svc.HASIL_TUNGGAL_SQL
    assert "t.elem->'ok' = 'true'::jsonb" in svc.HASIL_ATTEMPT_SQL
    assert "t.elem->>'gate' = 'eksekusi'" in svc.HASIL_ATTEMPT_SQL
    assert "al.status = 'success'" in svc.HASIL_TUNGGAL_SQL


@pytest.mark.anyio
async def test_baris_per_elemen_sql_attempts_termasuk_meta_dan_duplikat():
    attempts = [
        {"sql": "SELECT 1", "ok": True, "meta": False, "gate": "", "reason": "", "final_sql": "SELECT 1 LIMIT 10"},
        {"sql": "SELECT * FROM information_schema.tables", "ok": True, "meta": True, "gate": "", "reason": ""},
        {"sql": "SELECT 2", "ok": False, "meta": False, "gate": "intent", "reason": "bentuk salah",
         "duplicate_rejection": True},
        {"sql": "SELECT 3", "ok": False, "gate": "eksekusi", "reason": "eksekusi gagal"},
    ]
    pool = _pool([_row(a, indeks=i) for i, a in enumerate(attempts)], total=4)
    hasil = await svc.cari_sql(pool, **KOSONG)
    assert hasil["total"] == 4 and hasil["page"] == 1 and hasil["per_page"] == 20 and len(hasil["data"]) == 4
    pertama, meta, duplikat, gagal = hasil["data"]
    assert pertama["id"] == "7:0" and pertama["log_id"] == 7 and pertama["indeks"] == 0
    assert (pertama["sql"], pertama["final_sql"], pertama["hasil"], pertama["tunggal"]) == (
        "SELECT 1", "SELECT 1 LIMIT 10", "lolos", False)
    assert pertama["gate"] is None  # penulis mengisi "" untuk percobaan lolos
    assert pertama["branch_code"] == "TST_01" and pertama["user_name"] == "tester01"
    assert meta["meta"] is True and meta["duplikat"] is False and meta["hasil"] == "lolos"
    assert duplikat["duplikat"] is True and duplikat["meta"] is False
    assert (duplikat["gate"], duplikat["hasil"], duplikat["alasan"]) == ("intent", "ditolak_gerbang", "bentuk salah")
    assert (gagal["hasil"], gagal["gate"]) == ("gagal_eksekusi", "eksekusi")
    assert [b["attempt"] for b in hasil["data"]] == attempts  # elemen apa adanya
    sql = pool.fetch.call_args.args[0]
    assert "WITH ORDINALITY" in sql and "jsonb_array_elements" in sql and "UNION ALL" in sql
    sqlglot.parse_one(sql.replace("$", ":p"), read="postgres")  # sintaks dasar masih sah


@pytest.mark.anyio
async def test_log_tanpa_sql_attempts_tetapi_ada_generated_sql_menjadi_satu_baris_tunggal():
    pool = _pool([_row({"sql": "SELECT 9"}, log_id=11, tunggal=True, status_log="success"),
                  _row({"sql": "SELECT 10"}, log_id=12, tunggal=True, status_log="error")], total=2)
    hasil = await svc.cari_sql(pool, **KOSONG)
    satu, dua = hasil["data"]
    assert satu["id"] == "11:0" and satu["indeks"] == 0 and satu["tunggal"] is True and satu["gate"] is None
    assert (satu["sql"], satu["hasil"], satu["meta"], satu["duplikat"], satu["final_sql"]) == (
        "SELECT 9", "lolos", False, False, None)
    assert dua["hasil"] == "gagal_eksekusi" and dua["alasan"] is None
    sql = pool.fetch.call_args.args[0]
    cabang_tunggal = sql.split("UNION ALL", 1)[1]
    assert f"jsonb_array_length({svc.larik_aman('a.j')}) = 0" in cabang_tunggal
    assert svc.SQL_TUNGGAL_ADA in cabang_tunggal and "WITH ORDINALITY" not in cabang_tunggal
    assert svc.HASIL_TUNGGAL_SQL in cabang_tunggal
    assert svc.HASIL_ATTEMPT_SQL in sql.split("UNION ALL", 1)[0]


@pytest.mark.anyio
async def test_baris_tunggal_hanya_untuk_generated_sql_yang_tidak_kosong(jalur_penuh):
    # `vanna_engine` menulis generated_sql = '' untuk jawaban tanpa SQL; itu bukan baris (sama dengan
    # `auditSqlCount` di frontend yang memangkas spasi). COUNT dan data berbagi satu FROM/WHERE.
    assert svc.SQL_TUNGGAL_ADA == "NULLIF(btrim(al.generated_sql), '') IS NOT NULL"
    pool = _pool([_row({"sql": "SELECT 9"}, log_id=11, tunggal=True)], total=1)
    await svc.cari_sql(pool, **KOSONG)
    sql, hitung = pool.fetch.call_args.args[0], pool.fetchval.call_args.args[0]
    for teks in (sql, hitung):
        assert "NULLIF(btrim(al.generated_sql), '') IS NOT NULL" in teks.split("UNION ALL", 1)[1]
        assert "al.generated_sql IS NOT NULL" not in teks
    # pemetaan baris tunggal ke Python tidak berubah
    baris = (await svc.cari_sql(pool, **KOSONG))["data"][0]
    assert (baris["id"], baris["tunggal"], baris["sql"], baris["hasil"], baris["gate"]) == (
        "11:0", True, "SELECT 9", "lolos", None)


@pytest.mark.anyio
async def test_jumlah_baris_sama_dengan_panjang_sql_attempts_untuk_fixture(jalur_penuh):
    # Tiap elemen objek menjadi satu baris tanpa menyaring meta/duplikat; COUNT dan data berbagi FROM/WHERE.
    pool = _pool([_row({"sql": f"SELECT {i}", "ok": i % 2 == 0, "meta": i == 1}, indeks=i) for i in range(5)])
    hasil = await svc.cari_sql(pool, **KOSONG)
    assert hasil["total"] == len(hasil["data"]) == 5
    assert [b["indeks"] for b in hasil["data"]] == list(range(5))
    sql = pool.fetch.call_args.args[0]
    cabang_atp = sql.split("UNION ALL", 1)[0]
    assert "jsonb_typeof(t.elem) = 'object'" in cabang_atp
    assert "meta" not in cabang_atp.split("WHERE", 1)[1] and "duplicate" not in cabang_atp.split("WHERE", 1)[1]
    hitung = pool.fetchval.call_args.args[0]
    assert sql.split(" FROM ", 1)[1].split(" ORDER BY")[0] == hitung.split(" FROM ", 1)[1]
    assert svc.larik_aman("a.j") in cabang_atp
    # jalur JSON ditulis sekali (di dalam LATERAL ... OFFSET 0), bukan tiga kali di dalam larik_aman
    assert cabang_atp.count(svc.JALUR_ATTEMPTS) == 1 and "OFFSET 0) a" in cabang_atp


@pytest.mark.anyio
async def test_elemen_buruk_tidak_galat():
    pool = _pool([_row({"sql": 5, "ok": "ya", "gate": ["x"], "reason": {"a": 1}, "meta": "ya",
                        "duplicate_rejection": 1, "final_sql": 3}),
                  _row("bukan json"), _row("[1,2]"), _row(None)])
    for baris in (await svc.cari_sql(pool, **KOSONG))["data"]:
        assert baris["sql"] is None and baris["final_sql"] is None and baris["gate"] is None
        assert baris["alasan"] is None and baris["meta"] is False and baris["duplikat"] is False
        assert baris["hasil"] == "ditolak_gerbang"
    assert (await svc.cari_sql(pool, **KOSONG))["data"][1]["attempt"] == {}


@pytest.mark.anyio
async def test_log_mengalahkan_sumber(jalur_penuh):
    pool = _pool([], total=0)
    await svc.cari_sql(pool, sumber="pengguna", log=42, **KOSONG)
    sql, *params = pool.fetchval.call_args.args
    assert "al.id = $1" in sql and params == [42]
    assert "golden_set_eval" not in sql and "'pengguna'" not in sql
    await svc.cari_sql(pool, sumber="pengguna", **KOSONG)
    sql, *params = pool.fetchval.call_args.args
    assert "al.kelas = 'pengguna'" in sql and "golden_set_eval" not in sql and params == []  # kolom kelas nyata
    assert sql.count("= 'pengguna'") == 2  # kedua cabang UNION memakai klausa yang sama
    await svc.cari_sql(pool, sumber="semua", **KOSONG)
    assert "al.kelas" not in pool.fetchval.call_args.args[0]


@pytest.mark.anyio
async def test_halaman_lewat_total_kosong(jalur_penuh):
    pool = _pool([], total=3)
    hasil = await svc.cari_sql(pool, page=9, per_page=10)
    assert hasil == {"data": [], "total": 3, "page": 9, "per_page": 10}
    assert pool.fetch.call_args.args[-2:] == (10, 80)
    sql = pool.fetch.call_args.args[0]
    assert "LIMIT $1 OFFSET $2" in sql
    assert sql.split(" FROM ", 1)[1].split(" ORDER BY")[0] == pool.fetchval.call_args.args[0].split(" FROM ", 1)[1]


@pytest.mark.anyio
async def test_filter_hasil_gerbang_dan_q_terikat_parameter():
    pool = _pool([], total=0)
    await svc.cari_sql(pool, q="50%_", hasil=["lolos"], gerbang=["intent", "bentuk"], **KOSONG)
    sql, *params = pool.fetchval.call_args.args
    assert params == ["%50\\%\\_%", ["lolos"], ["intent", "bentuk"]]
    assert "b.hasil = ANY($2::text[])" in sql and "b.gate = ANY($3::text[])" in sql
    assert sql.count("COALESCE(t.elem->>'sql', '') ILIKE $1") == 2  # q mencari di teks SQL, kedua cabang
    assert "50%" not in sql and "intent" not in sql and "'lolos'" not in sql.split("WHERE b.")[-1]


@pytest.mark.anyio
async def test_sort_by_tidak_valid_ditolak_dan_urutan_whitelist():
    from app.services.galat_domain import PermintaanDitolak
    with pytest.raises(PermintaanDitolak):
        await svc.cari_sql(_pool(), sort_by="al.id; DROP TABLE x", **KOSONG)
    with pytest.raises(PermintaanDitolak):
        await svc.cari_sql(_pool(), sort_by="durasi", **KOSONG)  # tidak ada durasi per percobaan
    pool = _pool()
    await svc.cari_sql(pool, sort_by="created_at", sort_dir="asc", **KOSONG)
    assert "ORDER BY b.created_at ASC NULLS LAST, b.log_id DESC, b.indeks ASC" in pool.fetch.call_args.args[0]


def test_hasil_tidak_valid_422_dan_q_cari_di_teks_sql_dengan_escape(klien):
    client, pool = klien
    for qs in ("hasil=bukan_hasil", "hasil=response", "gerbang=gerbang_ngawur", "gerbang=" + "x" * 101,
               "sumber=semuanya", "log=0", "log=2147483648", "per_page=5", "period=abc"):
        assert client.get(f"/admin/audit-logs/sql?{qs}").status_code == 422, qs
    assert client.get("/admin/audit-logs/sql?sort_by=nama").status_code == 400
    assert pool.fetch.await_count == 0
    for hasil in svc.HASIL_SQL_VALID:
        assert client.get(f"/admin/audit-logs/sql?hasil={hasil}").status_code == 200
    for gerbang in svc.GERBANG_VALID:
        assert client.get(f"/admin/audit-logs/sql?gerbang={gerbang}").status_code == 200
    res = client.get("/admin/audit-logs/sql?q=a%25b_c")
    assert res.status_code == 200
    assert pool.fetchval.call_args.args[1] == "%a\\%b\\_c%"


def test_hasil_sql_valid_tepat_tiga_nilai():
    assert svc.HASIL_SQL_VALID == ("lolos", "ditolak_gerbang", "gagal_eksekusi")


def test_gerbang_valid_sama_dengan_gate_yang_ditulis_kode():
    # `sql_attempts[].gate` berasal dari catatan verifier agen (`vanna_agen.py`) dan verdict `sql_guard`/
    # `query_verifier`. Himpunan sah harus persis nilai literal yang ditulis di sana (tanpa nilai karangan,
    # tanpa nilai tertinggal); gate baru di kode memaksa konstanta diperbarui.
    pola = re.compile(r"""(?:["']gate["']\s*:\s*|\bgate\s*=\s*|_verdict\(False,\s*|_GATE_EXPLAIN\s*=\s*)["']([a-z_]+)["']""")
    ditulis: set[str] = set()
    for rel in ("services/agen/vanna_agen.py", "services/sql_guard.py", "services/query_verifier.py"):
        ditulis |= set(pola.findall((APP / rel).read_text(encoding="utf-8")))
    assert ditulis and ditulis == set(svc.GERBANG_VALID), ditulis ^ set(svc.GERBANG_VALID)
    assert len(svc.GERBANG_VALID) == len(set(svc.GERBANG_VALID))
    assert "eksekusi" in svc.GERBANG_VALID  # dipakai aturan hasil `gagal_eksekusi`


def test_percobaan_audit_menulis_gate_apa_adanya_sebagai_teks():
    # Penulis jejak (`vanna_audit._percobaan_sql_untuk_audit`) mengisi gate kosong "" untuk yang lolos dan
    # tidak pernah menulis `gate` selain str; `hasil_sql` bergantung pada bentuk itu.
    from app.services.vanna_audit import _percobaan_sql_untuk_audit
    ditulis = _percobaan_sql_untuk_audit({"verdict_per_sql": [
        {"sql": "SELECT 1", "ok": True}, {"sql": "x", "ok": False, "gate": "eksekusi", "reason": "rahasia"}]})
    assert [(svc.hasil_sql(a), a["gate"]) for a in ditulis] == [("lolos", ""), ("gagal_eksekusi", "eksekusi")]


@pytest.mark.anyio
async def test_ai_json_filter_null_tidak_galat():
    # NULL -> larik_aman -> '[]': tanpa baris attempts; cabang tunggal hanya bila generated_sql ada.
    pool = _pool([], total=0)
    assert (await svc.cari_sql(pool, **KOSONG))["data"] == []
    sql = pool.fetch.call_args.args[0]
    assert "ELSE '[]'::jsonb END" in sql
    assert "::numeric" not in sql and "::bigint" not in sql  # tanpa cast pada isi JSON yang bisa gagal


def test_tanggal_dan_rentang_divalidasi_seperti_aktivitas(klien):
    client, pool = klien
    assert client.get("/admin/audit-logs/sql?period=custom&date_from=2026-12-02&date_to=2026-12-01").status_code == 400
    assert client.get("/admin/audit-logs/sql?date_from=besok").status_code == 400
    assert client.get("/admin/audit-logs/sql?period=custom&date_from=9999-12-31&date_to=9999-12-31").status_code == 400
    assert client.get("/admin/audit-logs/sql?period=custom&date_from=2026-12-01&date_to=2026-12-02").status_code == 200
    assert client.get("/admin/audit-logs/sql?log=5&per_page=10&page=2").json() == {
        "data": [], "total": 0, "page": 2, "per_page": 10}


def test_respons_endpoint_membawa_baris_turunan_dan_tidak_ditelan_rute_audit_id(klien):
    client, pool = klien
    pool.fetch.return_value = [_row({"sql": "SELECT 1", "ok": True, "gate": ""})]
    pool.fetchval.return_value = 1
    res = client.get("/admin/audit-logs/sql")
    assert res.status_code == 200, res.text
    isi = res.json()
    assert isi["total"] == 1 and isi["data"][0]["id"] == "7:0" and isi["data"][0]["hasil"] == "lolos"
    assert isi["data"][0]["created_at"].startswith("2026-12-01")


@pytest.fixture
def jalur_guard(monkeypatch, pool_guard):
    pool = _pool()
    monkeypatch.setattr("app.routers.admin.audit_logs_turunan.get_core_pool", AsyncMock(return_value=pool))
    app.dependency_overrides.clear()
    return TestClient(app), {"Authorization": f"Bearer {_token(7)}"}, pool_guard


def test_tanpa_token_ditolak_dan_admin_perusahaan_403(jalur_guard):
    client, header, pool_guard = jalur_guard
    assert client.get("/admin/audit-logs/sql").status_code in (401, 403)
    pool_guard({"role": "user", "is_active": True, "platform_admin": False, "companies": ["LCL"]})
    assert client.get("/admin/audit-logs/sql", headers=header).status_code == 403
    pool_guard({"role": "user", "is_active": True, "platform_admin": True, "companies": []})
    assert client.get("/admin/audit-logs/sql", headers=header).status_code == 200


# --- carry-over: penolong parameter dipakai bersama, CASE usage bertingkat, alias mati dihapus ---

def test_penolong_parameter_dipakai_bersama_oleh_semua_router_audit():
    from app.routers.admin import _audit_param, audit_logs, audit_logs_turunan
    assert audit_logs_turunan.bersihkan is _audit_param.bersihkan
    assert audit_logs_turunan.rentang is _audit_param.rentang
    assert audit_logs.bersihkan is _audit_param.bersihkan and audit_logs.rentang is _audit_param.rentang
    assert _audit_param.bersihkan([" a ", "a", "", None, "b"]) == ["a", "b"] and _audit_param.bersihkan(None) == []
    for modul in (audit_logs, audit_logs_turunan):
        assert not hasattr(modul, "_bersihkan") and not hasattr(modul, "_clean_filter_values")
        assert not hasattr(modul, "_rentang")


def test_usage_selaras_bertingkat_array_length_hanya_setelah_keduanya_array():
    sql = svc.USAGE_SELARAS_SQL
    luar, dalam = sql.split(" THEN CASE WHEN ", 1)
    assert "jsonb_array_length" not in luar and luar.count("= 'array'") == 2
    assert dalam.count("jsonb_array_length") == 2 and "->((t.ord - 1)::int)" in dalam
    assert sql.count("CASE") == 2 and sql.endswith(" END END") and "ELSE" not in sql


def test_alias_escape_like_lama_dihapus():
    isi = (APP / "services/audit_log_filter.py").read_text(encoding="utf-8")
    assert "_escape_like" not in isi and "escape_like(q)" in isi
