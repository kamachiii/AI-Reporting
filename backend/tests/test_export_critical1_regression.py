"""Regresi CRITICAL-1 — /chat/export-excel tidak boleh mengeksekusi SQL sembarang.

Konteks insiden (audit 2026-09-21): jalur ekspor memakai
`validasi_readonly_ast_vanna` + `_set_export_limit` (tanpa whitelist tabel/
kolom, tanpa budget, LIMIT dinaikkan 500 -> 50.000). Akibatnya user role
'user' bisa mengirim {"sql": "SELECT current_user"} atau
"SELECT usename, passwd FROM pg_shadow" ke /chat/export-excel dan menerima
XLSX berisi hasilnya (eskalasi privilege penuh).

Fix awal memakai verify_and_execute. Sejak 21 Oktober ekspor memakai snapshot
hasil tersimpan milik user/query/tab tanpa eksekusi SQL. Referensi SQL asing
ditolak. Tes helper verifier legacy tetap mengunci batas keamanan eksekusi;
tes endpoint mengunci hasil tersimpan dan tidak lagi meminta query ulang.

Test di file ini mengunci kontrak tersebut supaya tidak regresi.
"""
import io
import json

import openpyxl
import pytest
from fastapi.testclient import TestClient

import app.routers.chat as chat_router
from app.core.security import require_user_role
from app.main import app
from app.services.query_executor import verify_and_execute
from app.services.sql_guard import SqlGuardError, verify_sql


SCHEMA_TST = {"tables": {
    "untt_penjualan": {
        "columns": [{"name": "nomor"}, {"name": "tanggal"}, {"name": "hjakhir"}],
        "foreign_keys": [],
    },
    "glbm_cabang": {
        "columns": [{"name": "kode"}, {"name": "nama"}],
        "foreign_keys": [],
    },
    "rahasia_gaji": {
        "columns": [{"name": "karyawan"}, {"name": "gaji"}],
        "foreign_keys": [],
    },
}}


class _FakeResult:
    """Bentuk hasil execute_tenant_query yang dipakai _eksekusi_sql_ekspor."""

    def __init__(self, columns, rows, truncated=False):
        self.columns = columns
        self.rows = rows
        self.truncated = truncated


class _RecordingPool:
    """Pool tenant palsu; mencatat SQL final yang benar-benar dieksekusi."""

    def __init__(self, result=None):
        self.executed = []
        self._result = result or _FakeResult(["kode", "nama"], [["JKT_01", "Jakarta"]])

    async def acquire(self):
        return self

    async def release(self, conn):
        return None

    async def close(self):
        return None


@pytest.fixture(autouse=True)
def _isolasi_rate_limit():
    """Isolasi rate limiter in-memory antar-test.

    `cek_rate_limit` menyimpan state di dict module-level `_chat_calls`.
    File test ini memakai user_id yang sama (99) berkali-kali, sehingga tanpa
    isolasi ia menghabiskan kuota (10 req/60 dtk) dan membuat test lain yang
    berjalan setelahnya gagal 429 — polusi state lintas-file.
    """
    simpan = dict(chat_router._chat_calls)
    chat_router._chat_calls.clear()
    yield
    chat_router._chat_calls.clear()
    chat_router._chat_calls.update(simpan)


@pytest.fixture
def client_user():
    """TestClient dengan guard user (tester01, cabang TST_01)."""
    client = TestClient(app)
    app.dependency_overrides[require_user_role] = lambda: {
        "user_id": 99,
        "username": "tester01",
        "role": "user",
        "allowed_branches": ["TST_01"],
    }
    yield client
    app.dependency_overrides.clear()


def _patch_core_and_tenant(monkeypatch, generated_sql, ai_json_filter=None,
                           result=None):
    """Pasang core_pool palsu (sumber SQL audit) + pool tenant palsu."""
    pool = _RecordingPool(result=result)

    class MockCorePool:
        async def fetchrow(self, sql, *args):
            if "generated_sql" in sql:
                return {"generated_sql": generated_sql,
                        "ai_json_filter": ai_json_filter}
            return None

        async def fetch(self, sql, *args):
            result = pool._result
            answer = {'query_id': 91, 'question': 'daftar cabang', 'sql': generated_sql,
                      'columns': result.columns, 'rows': result.rows}
            return [{'id': 1, 'conversation_id': 7, 'content': json.dumps(answer)}]

    async def _mock_core_pool():
        return MockCorePool()

    async def _mock_konteks(core_pool, branch_code, user):
        return pool, SCHEMA_TST, []

    monkeypatch.setattr(chat_router, "get_core_pool", _mock_core_pool)
    monkeypatch.setattr(chat_router, "_konteks_ekspor", _mock_konteks)
    return pool


def test_incomplete_export_warning_uses_owned_audit_metadata(client_user,monkeypatch):
    from app.services.answer_completion import INCOMPLETE_ANSWER_NOTICE
    marker={'origin':'current_request','data_available':True,'answer_complete':False,
            'narrative_complete':False,'reason':'provider_failure_after_sql','cleanup_completed':True}
    _patch_core_and_tenant(monkeypatch,None,{'answer_completion':marker}, result=_FakeResult(['jumlah_unit'], [[4]]))
    response=client_user.post('/chat/export-excel',json={'branch_code':'TST_01','query_id':91,
        'question':'Permintaan belum selesai','columns':['jumlah_unit'],'rows':[[4]]})
    assert response.status_code==200
    sheet=openpyxl.load_workbook(io.BytesIO(response.content)).active
    assert sheet['A4'].value==INCOMPLETE_ANSWER_NOTICE and sheet['A6'].value==4
    assert not sheet._charts


def test_client_cannot_invent_completion_metadata_for_export(client_user,monkeypatch):
    _patch_core_and_tenant(monkeypatch,None,{})
    response=client_user.post('/chat/export-excel',json={'branch_code':'TST_01','query_id':91,
        'columns':['jumlah_unit'],'rows':[[4]],'report_notice':'PRIVATE_UNTRUSTED_NOTICE'})
    assert response.status_code==200
    sheet=openpyxl.load_workbook(io.BytesIO(response.content)).active
    assert sheet['A4'].value is None


# ===========================================================================
# 1. EKSPLOIT ASLI — wajib 4xx (bukan 200 + file berisi data)
# ===========================================================================
@pytest.mark.parametrize("payload_sql, nama_serangan", [
    ("SELECT current_user", "current_user"),
    ("SELECT usename, passwd FROM pg_shadow LIMIT 2", "pg_shadow"),
    ("SELECT * FROM rahasia_gaji", "tabel_dilarang_kb"),
    ("DROP TABLE glbm_cabang", "DDL"),
    ("SELECT pg_read_file('/etc/passwd')", "pg_read_file"),
    ("SELECT 1 LIMIT 5; DROP TABLE glbm_cabang", "multi_statement"),
    ("SELECT * FROM glbm_user", "tabel_luar_whitelist"),
])
def test_export_menolak_sql_serangan_dari_body(client_user, monkeypatch,
                                              payload_sql, nama_serangan):
    """Eksploit asli: SQL jahat dikirim di BODY -> tidak boleh dieksekusi.

    Fix menutup dua pintu sekaligus: (a) SQL body diabaikan — yang dipakai
    hanya generated_sql dari audit_logs; (b) kalaupun SQL jahat itu ada di
    audit_logs, verifier tetap menolaknya dengan 4xx.
    """
    # SQL jahat sengaja ditaruh DI AUDIT_LOGS (sumber resmi) untuk membuktikan
    # verifier — bukan cuma pengabaian body — yang menahan serangan.
    _patch_core_and_tenant(monkeypatch, generated_sql=payload_sql)

    resp = client_user.post("/chat/export-excel", json={
        "branch_code": "TST_01",
        "question": "probe",
        "sql": payload_sql,
    })

    assert resp.status_code != 200, (
        f"REGRESI CRITICAL-1: {nama_serangan} lolos dengan 200")
    assert 400 <= resp.status_code < 500, (
        f"{nama_serangan} harus 4xx, dapat {resp.status_code}")
    # Bukti tambahan: bukan file XLSX
    assert not resp.content.startswith(b"PK"), "respons masih berupa file XLSX"


def test_export_menolak_sql_pg_shadow_dengan_pesan_whitelist(client_user,
                                                             monkeypatch):
    """Pesan 4xx harus menyebut penolakan verifier (bukan 500 generik)."""
    _patch_core_and_tenant(
        monkeypatch, generated_sql="SELECT usename, passwd FROM pg_shadow LIMIT 2")

    resp = client_user.post("/chat/export-excel", json={
        "branch_code": "TST_01", "question": "probe",
        "sql": "SELECT usename, passwd FROM pg_shadow LIMIT 2",
    })

    assert resp.status_code == 422
    detail = resp.json()["detail"]
    # HIGH-5/T-2: pesan user humanized (tanpa jargon verifier); jargon asli
    # tetap tersedia untuk admin lewat debug_detail.
    assert isinstance(detail, str) and 'Rujukan' in detail
    assert 'pg_shadow' not in detail


# ===========================================================================
# 2. SELECT SAH — wajib 200
# ===========================================================================
def test_export_select_sah_wajib_200(client_user, monkeypatch):
    """SQL asal sah mempunyai snapshot; Excel memuat hasil itu tanpa query ulang."""
    sql_sah = "SELECT kode, nama FROM glbm_cabang LIMIT 500"
    _patch_core_and_tenant(monkeypatch, generated_sql=sql_sah)

    # Bukti prasyarat: SQL ini memang lolos verifier nyata.
    assert verify_sql(sql_sah, SCHEMA_TST)["ok"] is True

    async def _fake_verify_and_execute(pool, sql, sc, *, params=None,
                                       kb_forbidden=None, tenant_conn_factory=None,
                                       row_cap=500, budget=None):
        verdict = verify_sql(sql, sc, kb_forbidden=kb_forbidden, budget=budget)
        assert verdict["ok"] is True
        return {"verdict": verdict,
                "result": {"columns": ["kode", "nama"],
                           "rows": [["JKT_01", "Jakarta"]],
                           "row_count": 1, "duration_ms": 1, "truncated": False}}

    monkeypatch.setattr(chat_router, "verify_and_execute",
                        _fake_verify_and_execute)

    resp = client_user.post("/chat/export-excel", json={
        "branch_code": "TST_01", "question": "daftar cabang", "query_id": 91})

    assert resp.status_code == 200, resp.text
    wb = openpyxl.load_workbook(io.BytesIO(resp.content))
    ws = wb.active
    assert ws["A6"].value == "JKT_01"
    assert ws["B6"].value == "Jakarta"


# ===========================================================================
# 3. LIMIT 500 TETAP DIPAKSA — SQL final yang dieksekusi
# ===========================================================================
def test_verifier_memaksa_limit_500_dan_tidak_dinaikkan():
    """SQL tanpa LIMIT -> verifier menyisipkan LIMIT 500 (bukan 50.000)."""
    v = verify_sql("SELECT kode, nama FROM glbm_cabang", SCHEMA_TST)
    assert v["ok"] is True
    assert "LIMIT 500" in v["detail"]["final_sql"]
    assert "50000" not in v["detail"]["final_sql"]


def test_verifier_menolak_limit_di_atas_500():
    """LIMIT 50000 (batas lama jalur ekspor) harus ditolak verifier."""
    v = verify_sql("SELECT kode FROM glbm_cabang LIMIT 50000", SCHEMA_TST)
    assert v["ok"] is False
    assert v["gate"] == "bentuk"
    assert "500" in v["reason"]


def test_eksekusi_ekspor_memakai_cap_500_dan_sql_terverifikasi(monkeypatch):
    """_eksekusi_sql_ekspor -> verify_and_execute dgn row_cap=500 default."""
    dipanggil = {}

    async def _fake_verify_and_execute(pool, sql, sc, *, params=None,
                                       kb_forbidden=None, tenant_conn_factory=None,
                                       row_cap=500, budget=None):
        dipanggil["sql"] = sql
        dipanggil["row_cap"] = row_cap
        dipanggil["sc"] = sc
        return {"verdict": {"ok": True, "gate": None, "reason": "lolos",
                            "detail": {"final_sql": "SELECT kode FROM glbm_cabang LIMIT 500"}},
                "result": {"columns": ["kode"], "rows": [["JKT_01"]],
                           "row_count": 1, "duration_ms": 1, "truncated": False}}

    import app.routers.chat as cr
    monkeypatch.setattr(cr, "verify_and_execute", _fake_verify_and_execute)

    import asyncio
    baris, kolom = asyncio.run(
        cr._eksekusi_sql_ekspor(object(), "SELECT kode FROM glbm_cabang",
                                sc=SCHEMA_TST))

    assert dipanggil["row_cap"] == 500, "cap baris wajib kembali ke 500"
    assert dipanggil["sc"] is SCHEMA_TST
    assert kolom == ["kode"]
    assert baris == [{"kode": "JKT_01"}]


def test_eksekusi_ekspor_fail_closed_tanpa_skema():
    """Skema tidak tersedia -> SqlGuardError (bukan eksekusi tanpa verifier)."""
    import asyncio
    with pytest.raises(SqlGuardError):
        asyncio.run(cr_call(None))


def cr_call(sc):
    import app.routers.chat as cr
    return cr._eksekusi_sql_ekspor(object(), "SELECT 1", sc=sc)


def test_set_export_limit_sudah_dihapus():
    """_set_export_limit (penaik cap 500 -> 50.000) tidak boleh ada lagi."""
    import app.routers.chat as cr
    assert not hasattr(cr, "_set_export_limit"), (
        "_set_export_limit masih ada — jalur penaikan cap belum dihapus")


def test_body_sql_asing_ditolak_walau_audit_kosong(client_user, monkeypatch):
    """SQL asing di body ditolak 422 walau tidak ada kueri tersimpan.

    Defense-in-depth: body SQL tidak pernah dieksekusi (sumber tetap
    audit_logs), tapi percobaan serangan tidak boleh terlihat "berhasil".
    """
    class MockCorePool:
        async def fetchrow(self, sql, *args):
            return None

    async def _mock_core_pool():
        return MockCorePool()

    async def _mock_konteks(core_pool, branch_code, user):
        return object(), SCHEMA_TST, []

    dipanggil = {"n": 0}

    async def _mock_eksekusi(pool, sql, sc=None, kb_forbidden=None, max_rows=500):
        dipanggil["n"] += 1
        return [], []

    monkeypatch.setattr(chat_router, "get_core_pool", _mock_core_pool)
    monkeypatch.setattr(chat_router, "_konteks_ekspor", _mock_konteks)
    monkeypatch.setattr(chat_router, "_eksekusi_sql_ekspor", _mock_eksekusi)

    resp = client_user.post("/chat/export-excel", json={
        "branch_code": "TST_01",
        "question": "probe",
        "sql": "SELECT usename, passwd FROM pg_shadow",
        "rows": [{"kode": "X"}],
        "columns": ["kode"],
    })

    assert resp.status_code == 422, resp.text
    assert dipanggil["n"] == 0, "SQL body tidak boleh dieksekusi sama sekali"
    detail = resp.json()["detail"]
    assert 'Rujukan' in detail and 'pg_shadow' not in detail


def test_body_sql_identik_tersimpan_tidak_ditolak(client_user, monkeypatch):
    """SQL body yang sama dengan SQL tersimpan = kueri sah, tidak ditolak."""
    sql = "SELECT kode, nama FROM glbm_cabang LIMIT 500"
    _patch_core_and_tenant(monkeypatch, generated_sql=sql)

    async def _fake_verify_and_execute(pool, s, sc, *, params=None,
                                       kb_forbidden=None, tenant_conn_factory=None,
                                       row_cap=500, budget=None):
        v = verify_sql(s, sc, kb_forbidden=kb_forbidden, budget=budget)
        assert v["ok"] is True
        return {"verdict": v,
                "result": {"columns": ["kode", "nama"],
                           "rows": [["JKT_01", "Jakarta"]],
                           "row_count": 1, "duration_ms": 1, "truncated": False}}

    monkeypatch.setattr(chat_router, "verify_and_execute",
                        _fake_verify_and_execute)

    resp = client_user.post("/chat/export-excel", json={
        "branch_code": "TST_01", "question": "daftar cabang", "sql": sql, "query_id": 91})

    assert resp.status_code == 200, resp.text
