"""Endpoint Query SQL: baris dibaca dari tabel anak `audit_sql_percobaan` (percobaan `sql_attempts`, baris fan-out,
dan baris tunggal dari `generated_sql`) dengan pool palsu yang merekam SQL + parameter. Kueri terhadap PostgreSQL
nyata diuji di `test_audit_log_turunan_integrasi.py`."""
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
from app.services.audit_nilai import hasil_sql
from tests.test_admin_dua_tingkat import _token, pool_guard  # noqa: F401  (fixture guard asli, pool tiruan)

WAKTU = datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc)
KOSONG = dict(page=1, per_page=20)
APP = Path(__file__).parents[1] / "app"


def _row(elem, log_id=7, indeks=0, tunggal=False, tab="", **ganti):
    """Baris hasil SELECT tabel anak: kolom turunan dibaca dari `elem` seperti penulis (`audit_struktur.baris_sql`)."""
    isi = elem if isinstance(elem, dict) else {}
    teks = lambda nilai: nilai if isinstance(nilai, str) else None  # noqa: E731
    baris = {"log_id": log_id, "tab": tab, "indeks": indeks, "created_at": WAKTU, "branch_code": "TST_01",
             "user_name": "tester01", "sql": teks(isi.get("sql")), "final_sql": teks(isi.get("final_sql")),
             "gate": teks(isi.get("gate")) or None, "hasil": hasil_sql(isi), "alasan": teks(isi.get("reason")),
             "meta": isi.get("meta") is True, "duplikat": isi.get("duplicate_rejection") is True, "tunggal": tunggal,
             "elemen": json.dumps(elem) if not isinstance(elem, str) else elem}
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


def test_hasil_yang_ditulis_pengurai_selalu_nilai_sah_filter():
    # Kolom `hasil` tabel anak diisi pengurai (`audit_struktur.baris_sql`) dari `hasil_sql`/`hasil_tunggal`; filter
    # `hasil` di API menerima persis himpunan HASIL_SQL_VALID, jadi tak boleh ada nilai di luarnya.
    from app.services.audit_struktur import baris_sql
    ai = {"sql_attempts": [{"ok": True}, {"ok": False, "gate": "eksekusi"}, {"gate": "intent"}, 5]}
    ditulis = {b.hasil for b in baris_sql(ai_json=ai, generated_sql=None, status="success")}
    ditulis |= {b.hasil for b in baris_sql(ai_json={}, generated_sql="SELECT 1", status="error")}
    ditulis |= {b.hasil for b in baris_sql(ai_json={}, generated_sql="SELECT 1", status="success")}
    assert ditulis == set(svc.HASIL_SQL_VALID)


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
    assert list(pertama) == ["id", "log_id", "tab", "indeks", "created_at", "branch_code", "user_name", "sql",
                             "final_sql", "gate", "hasil", "alasan", "meta", "duplikat", "tunggal", "attempt"]
    assert pertama["id"] == "7:0" and pertama["log_id"] == 7 and pertama["indeks"] == 0 and pertama["tab"] == ""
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
    assert "FROM audit_sql_percobaan a JOIN audit_logs al ON al.id = a.audit_id LEFT JOIN users u ON u.id = al.user_id" in sql
    assert "jsonb_array_elements" not in sql and "UNION" not in sql and "ai_json_filter" not in sql
    sqlglot.parse_one(sql.replace("$", ":p"), read="postgres")  # sintaks dasar masih sah


@pytest.mark.anyio
async def test_baris_tunggal_dari_generated_sql_dipetakan_seperti_dulu():
    pool = _pool([_row({"sql": "SELECT 9"}, log_id=11, tunggal=True, hasil="lolos"),
                  _row({"sql": "SELECT 10"}, log_id=12, tunggal=True, hasil="gagal_eksekusi")], total=2)
    hasil = await svc.cari_sql(pool, **KOSONG)
    satu, dua = hasil["data"]
    assert satu["id"] == "11:0" and satu["indeks"] == 0 and satu["tunggal"] is True and satu["gate"] is None
    assert (satu["sql"], satu["hasil"], satu["meta"], satu["duplikat"], satu["final_sql"]) == (
        "SELECT 9", "lolos", False, False, None)
    assert dua["hasil"] == "gagal_eksekusi" and dua["alasan"] is None and dua["attempt"] == {"sql": "SELECT 10"}
    # baris tunggal dibuat penulis (bukan kueri): kueri tab tidak lagi punya cabang UNION atau btrim
    sql = pool.fetch.call_args.args[0]
    assert "btrim" not in sql and "generated_sql" not in sql


@pytest.mark.anyio
async def test_baris_fanout_membawa_tab_dan_id_bersandi():
    pool = _pool([_row({"sql": "SELECT 1", "ok": True}, log_id=5, indeks=2, tab="Stok/Gudang: \u00e9"),
                  _row({"sql": "SELECT 2", "ok": True}, log_id=5, indeks=2)], total=2)
    fanout, biasa = (await svc.cari_sql(pool, **KOSONG))["data"]
    assert fanout["tab"] == "Stok/Gudang: \u00e9" and fanout["id"] == "5:Stok%2FGudang%3A%20%C3%A9:2"
    assert fanout["log_id"] == 5 and fanout["indeks"] == 2
    assert biasa["tab"] == "" and biasa["id"] == "5:2"


@pytest.mark.anyio
async def test_jumlah_baris_sama_dengan_count_pada_from_where_yang_sama():
    # Tiap baris tabel anak menjadi satu baris tanpa menyaring meta/duplikat; COUNT dan data berbagi FROM/WHERE.
    pool = _pool([_row({"sql": f"SELECT {i}", "ok": i % 2 == 0, "meta": i == 1}, indeks=i) for i in range(5)])
    hasil = await svc.cari_sql(pool, branch_code="TST_01", **KOSONG)
    assert hasil["total"] == len(hasil["data"]) == 5
    assert [b["indeks"] for b in hasil["data"]] == list(range(5))
    sql = pool.fetch.call_args.args[0]
    assert "meta" not in sql.split(" WHERE ", 1)[1] and "duplikat" not in sql.split(" WHERE ", 1)[1]
    hitung = pool.fetchval.call_args.args[0]
    assert hitung.startswith("SELECT COUNT(*) FROM audit_sql_percobaan a JOIN audit_logs al")
    assert sql.split(" FROM ", 1)[1].split(" ORDER BY")[0] == hitung.split(" FROM ", 1)[1]


@pytest.mark.anyio
async def test_elemen_buruk_tidak_galat():
    pool = _pool([_row("bukan json"), _row("[1,2]"), _row(None, elemen=None)])
    hasil = (await svc.cari_sql(pool, **KOSONG))["data"]
    assert [b["attempt"] for b in hasil] == [{}, {}, {}]


@pytest.mark.anyio
async def test_log_mengalahkan_sumber():
    pool = _pool([], total=0)
    await svc.cari_sql(pool, sumber="pengguna", log=42, **KOSONG)
    sql, *params = pool.fetchval.call_args.args
    assert "al.id = $1" in sql and params == [42]
    assert "golden_set_eval" not in sql and "'pengguna'" not in sql
    await svc.cari_sql(pool, sumber="pengguna", **KOSONG)
    sql, *params = pool.fetchval.call_args.args
    assert "al.kelas = 'pengguna'" in sql and "golden_set_eval" not in sql and params == []  # kolom kelas nyata
    assert sql.count("= 'pengguna'") == 1
    await svc.cari_sql(pool, sumber="semua", **KOSONG)
    assert "al.kelas" not in pool.fetchval.call_args.args[0]


@pytest.mark.anyio
async def test_halaman_lewat_total_kosong():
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
    assert "a.hasil = ANY($2::text[])" in sql and "a.gate = ANY($3::text[])" in sql
    assert sql.count(" OR a.sql ILIKE $1)") == 1  # q mencari di teks SQL
    assert "a.audit_id = ANY(ARRAY(SELECT al.id FROM audit_logs al WHERE al.prompt_text ILIKE $1" in sql  # q lewat indeks
    assert "50%" not in sql and "intent" not in sql and "'lolos'" not in sql


@pytest.mark.anyio
async def test_sort_by_tidak_valid_ditolak_dan_urutan_whitelist():
    from app.services.galat_domain import PermintaanDitolak
    with pytest.raises(PermintaanDitolak):
        await svc.cari_sql(_pool(), sort_by="al.id; DROP TABLE x", **KOSONG)
    with pytest.raises(PermintaanDitolak):
        await svc.cari_sql(_pool(), sort_by="durasi", **KOSONG)  # tidak ada durasi per percobaan
    pool = _pool()
    await svc.cari_sql(pool, sort_by="created_at", sort_dir="asc", **KOSONG)
    assert "ORDER BY al.created_at ASC NULLS LAST, al.id DESC, a.tab ASC, a.indeks ASC" in pool.fetch.call_args.args[0]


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
async def test_log_tanpa_baris_anak_tidak_menghasilkan_baris_dan_tanpa_cast_json():
    # Log dengan ai_json_filter NULL/bukan objek tidak punya baris anak: daftar kosong, bukan galat. Kueri tidak
    # membuka JSON log sama sekali, jadi tidak ada cast yang bisa gagal per baris.
    pool = _pool([], total=0)
    assert (await svc.cari_sql(pool, **KOSONG))["data"] == []
    sql = pool.fetch.call_args.args[0]
    assert "::numeric" not in sql and "::bigint" not in sql and "ai_json_filter" not in sql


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


# --- carry-over: penolong parameter dipakai bersama, alias mati dihapus ---

def test_penolong_parameter_dipakai_bersama_oleh_semua_router_audit():
    from app.routers.admin import _audit_param, audit_logs, audit_logs_turunan
    assert audit_logs_turunan.bersihkan is _audit_param.bersihkan
    assert audit_logs_turunan.rentang is _audit_param.rentang
    assert audit_logs.bersihkan is _audit_param.bersihkan and audit_logs.rentang is _audit_param.rentang
    assert _audit_param.bersihkan([" a ", "a", "", None, "b"]) == ["a", "b"] and _audit_param.bersihkan(None) == []
    for modul in (audit_logs, audit_logs_turunan):
        assert not hasattr(modul, "_bersihkan") and not hasattr(modul, "_clean_filter_values")
        assert not hasattr(modul, "_rentang")


def test_alias_escape_like_lama_dihapus():
    isi = (APP / "services/audit_log_filter.py").read_text(encoding="utf-8")
    assert "_escape_like" not in isi and "escape_like(q)" in isi
