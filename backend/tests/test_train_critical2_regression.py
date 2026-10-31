"""Regresi CRITICAL-2 — /chat/train wajib admin-only + verifier sebelum simpan.

Konteks insiden (audit 2026-09-21): endpoint POST /chat/train dapat dipanggil
role 'user' dan menyimpan SQL APA PUN ke tenant_vector_kb sebagai
`sql_example` — tanpa verifier apa pun. Akibatnya `DROP TABLE glbm_cabang`,
`SELECT pg_read_file('/etc/passwd')`, dan
`SELECT * FROM information_schema.tables` semuanya tersimpan dengan
{"status": "success"} (terbukti runtime: id 2514/2515/2516).

Dampak: poisoning Knowledge Base — contoh berbahaya masuk korpus few-shot/RAG
dan dapat ter-retrieve ke prompt LLM (vektor serangan yang sudah tercatat di
docs/PERANCANGAN-REVISI-v3.md §10 PoC K1b).

Fix (dua lapis):
1. Guard endpoint /chat/train: require_user_role -> require_admin_role.
2. latih_pertanyaan_sql WAJIB lolos verify_sql (#1-#4) + whitelist tabel
   tenant sebelum menyimpan apa pun (fail-closed).
"""
import pytest
from unittest.mock import AsyncMock
pytestmark = pytest.mark.usefixtures('mock_admin_audit_pool')
from fastapi.testclient import TestClient

import app.routers.chat as chat_router
from app.core.security import require_admin_role, require_user_role
from app.main import app
from app.services.vanna_pgvector import (
    LatihSqlDitolak,
    ambil_skema_untuk_latih,
    latih_pertanyaan_sql,
    validasi_sql_latih,
)


SKEMA = {"tables": {
    "untt_penjualan": {"columns": [
        {"name": "nomor"}, {"name": "tanggal"}, {"name": "hjakhir"}],
        "foreign_keys": []},
    "glbm_cabang": {"columns": [
        {"name": "kode"}, {"name": "nama"}], "foreign_keys": []},
    "rahasia_gaji": {"columns": [
        {"name": "karyawan"}, {"name": "gaji"}], "foreign_keys": []},
}}


class _PoolLatih:
    """Pool inti palsu: melacak berapa kali INSERT vektor benar-benar terjadi."""

    def __init__(self, ada_tenant=True, skema=SKEMA):
        self.inserts = []
        self._ada = ada_tenant
        self._skema = skema

    async def fetchrow(self, sql, *args):
        if "FROM tenants" in sql:
            if not self._ada:
                return None
            return {"schema_config_json": self._skema,
                    "knowledge_base": {"tabel_dilarang": ["rahasia_gaji"]}}
        if "INSERT INTO tenant_vector_kb" in sql:
            self.inserts.append(args)
            return {"id": 777}
        return None


def _admin_client():
    c = TestClient(app)
    app.dependency_overrides[require_admin_role] = lambda: {
        "user_id": 1, "username": "admin", "role": "admin"}
    return c


def _user_client():
    c = TestClient(app)
    app.dependency_overrides[require_user_role] = lambda: {
        "user_id": 5, "username": "tester02", "role": "user",
        "allowed_branches": ["TST_01"]}
    return c


@pytest.fixture(autouse=True)
def _bersihkan_override():
    yield
    app.dependency_overrides.pop(require_admin_role, None)
    app.dependency_overrides.pop(require_user_role, None)


# ===========================================================================
# 1. EKSPLOIT ASLI via HTTP — role 'user' harus 4xx (bukan 200/success)
# ===========================================================================
@pytest.mark.parametrize("sql, label", [
    ("DROP TABLE glbm_cabang", "EKSPLOIT ASLI: DROP TABLE"),
    ("SELECT pg_read_file('/etc/passwd')", "pg_read_file"),
    ("SELECT * FROM information_schema.tables", "information_schema"),
    ("WITH x AS (DELETE FROM untt_penjualan RETURNING nomor) SELECT * FROM x",
     "CTE DELETE (non-SELECT)"),
    ("SELECT pg_sleep(10)", "pg_sleep"),
    ("SELECT * FROM users", "tabel luar whitelist"),
    ("SELECT gaji FROM rahasia_gaji", "tabel_dilarang KB"),
    ("SELECT 1; DROP TABLE glbm_cabang", "multi-statement"),
])
def test_train_ditolak_untuk_role_user(sql, label):
    """Role 'user' TIDAK boleh mengakses /chat/train sama sekali (403)."""
    client = _user_client()
    pool = _PoolLatih()

    async def _mock_pool():
        return pool

    chat_router_get = chat_router.get_core_pool
    chat_router.get_core_pool = _mock_pool
    try:
        resp = client.post("/chat/train", json={
            "branch_code": "TST_01", "question": "probe", "sql": sql})
        assert resp.status_code == 403, (
            f"REGRESI CRITICAL-2: {label} tidak ditolak (dapat "
            f"{resp.status_code}: {resp.text[:200]})")
        assert pool.inserts == [], "tidak boleh ada INSERT ke tenant_vector_kb"
    finally:
        chat_router.get_core_pool = chat_router_get


def test_train_eksploit_asli_drop_table_4xx():
    """Reproduksi persis eksploit asli: tester02 + DROP TABLE -> 4xx."""
    client = _user_client()
    resp = client.post("/chat/train", json={
        "branch_code": "TST_01",
        "question": "zz-probe",
        "sql": "DROP TABLE glbm_cabang",
    })
    assert resp.status_code in (401, 403, 422), resp.status_code
    assert resp.status_code != 200
    assert "success" not in resp.text.lower()


# ===========================================================================
# 2. LAPIS SERVICE — verifier tetap menahan walau guard di-bypass
# ===========================================================================
@pytest.mark.anyio
@pytest.mark.parametrize("sql, gate", [
    ("DROP TABLE glbm_cabang", "bentuk"),
    ("SELECT pg_read_file('/etc/passwd')", "profil"),
    ("SELECT * FROM information_schema.tables", "whitelist"),
    ("SELECT pg_sleep(10)", "profil"),
    ("SELECT * FROM glbm_user", "whitelist"),
    ("SELECT gaji FROM rahasia_gaji", "whitelist"),
    ("SELECT 1; DROP TABLE glbm_cabang", "bentuk"),
])
async def test_service_latih_menolak_sql_berbahaya(sql, gate):
    """latih_pertanyaan_sql menolak + TIDAK menyimpan (defense-in-depth)."""
    pool = _PoolLatih()
    with pytest.raises(LatihSqlDitolak) as exc:
        await latih_pertanyaan_sql(
            pool, branch_code="TST_01", question="probe", sql=sql)
    assert exc.value.gate == gate, f"gate={exc.value.gate} untuk {sql}"
    assert pool.inserts == [], "SQL berbahaya tidak boleh tersimpan"


@pytest.mark.anyio
async def test_service_latih_menyimpan_select_sah():
    """SELECT sah di tabel whitelist -> tersimpan (status success)."""
    pool = _PoolLatih()
    import app.services.vanna_pgvector as vp
    from unittest.mock import patch

    with patch.object(vp, "hitung_embedding", return_value=[0.1] * 384):
        res = await latih_pertanyaan_sql(
            pool, branch_code="TST_01", question="Total penjualan",
            sql="SELECT COUNT(*) FROM untt_penjualan")
    assert res["status"] == "success"
    assert len(pool.inserts) == 1, "SELECT sah harus tersimpan"


@pytest.mark.anyio
async def test_service_latih_fail_closed_tanpa_tenant():
    """Tenant tidak ada -> ditolak, bukan disimpan tanpa whitelist."""
    pool = _PoolLatih(ada_tenant=False)
    with pytest.raises(LatihSqlDitolak):
        await latih_pertanyaan_sql(
            pool, branch_code="NOPE", question="x",
            sql="SELECT kode FROM glbm_cabang")
    assert pool.inserts == []


@pytest.mark.anyio
async def test_service_latih_fail_closed_skema_kosong():
    """Skema tenant kosong -> ditolak (whitelist tak bisa ditegakkan)."""
    pool = _PoolLatih(skema={"tables": {}})
    with pytest.raises(LatihSqlDitolak):
        await latih_pertanyaan_sql(
            pool, branch_code="TST_01", question="x",
            sql="SELECT kode FROM glbm_cabang")
    assert pool.inserts == []


def test_validasi_sql_latih_memakai_verifier_yang_sama():
    """Gerbang memakai verify_sql: SELECT sah ok, DDL tidak."""
    assert validasi_sql_latih(
        "SELECT kode, nama FROM glbm_cabang", SKEMA,
        kb_forbidden=["rahasia_gaji"])["ok"] is True
    v = validasi_sql_latih("DROP TABLE glbm_cabang", SKEMA)
    assert v["ok"] is False
    assert v["gate"] == "bentuk"


# ===========================================================================
# 3. ADMIN — SELECT sah tetap 200/success
# ===========================================================================
def test_train_missing_optional_module_returns_503(monkeypatch):
    client = _admin_client()
    original_import = __import__

    def import_without_training_module(name, *args, **kwargs):
        if name == 'app.services.vanna_pgvector':
            raise ImportError('optional training module unavailable')
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr('builtins.__import__', import_without_training_module)
    response = client.post('/chat/train', json={
        'branch_code': 'TST_01', 'question': 'probe', 'sql': 'SELECT 1'})
    assert response.status_code == 503
    assert response.json()['detail'] == 'Fitur pelatihan AI sedang tidak tersedia.'


def test_train_admin_select_sah_200(monkeypatch):
    """Admin + SELECT sah -> 200 success, dan vektor TERSIMPAN."""
    client = _admin_client()
    pool = _PoolLatih()

    async def _mock_pool():
        return pool

    monkeypatch.setattr(chat_router, "get_core_pool", _mock_pool)

    import app.services.vanna_pgvector as vp
    from unittest.mock import patch

    with patch.object(vp, "hitung_embedding", return_value=[0.1] * 384):
        resp = client.post("/chat/train", json={
            "branch_code": "TST_01",
            "question": "Total penjualan",
            "sql": "SELECT COUNT(*) FROM untt_penjualan",
        })

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "success"
    assert len(pool.inserts) == 1


def test_train_admin_sql_berbahaya_422(monkeypatch):
    """Admin pun TIDAK boleh menyimpan SQL berbahaya -> 422 beralasan."""
    client = _admin_client()
    pool = _PoolLatih()

    async def _mock_pool():
        return pool

    monkeypatch.setattr(chat_router, "get_core_pool", _mock_pool)

    resp = client.post("/chat/train", json={
        "branch_code": "TST_01",
        "question": "probe",
        "sql": "DROP TABLE glbm_cabang",
    })

    assert resp.status_code == 422, resp.text
    detail = resp.json()["detail"]
    assert detail["gate"] == "bentuk"
    assert pool.inserts == [], "admin pun tidak boleh menyimpan DDL"


def test_train_admin_pg_shadow_422(monkeypatch):
    """Admin + pg_shadow -> 422 gate whitelist."""
    client = _admin_client()
    pool = _PoolLatih()
    monkeypatch.setattr('app.routers.chat.get_core_pool', AsyncMock(return_value=pool))
    resp = client.post("/chat/train", json={
        "branch_code": "TST_01", "question": "probe",
        "sql": "SELECT usename, passwd FROM pg_shadow"})
    assert resp.status_code == 422
    assert resp.json()["detail"]["gate"] == "whitelist"


def test_admin_vanna_train_juga_tervalidasi(monkeypatch):
    """/admin/vanna/train memakai service yang sama -> ikut tervalidasi."""
    from fastapi.testclient import TestClient as TC
    import app.routers.admin.vanna_training as vt

    client = TC(app)
    app.dependency_overrides[require_admin_role] = lambda: {
        "user_id": 1, "username": "admin", "role": "admin"}
    pool = _PoolLatih()

    async def _mock_pool():
        return pool

    monkeypatch.setattr(vt, "get_core_pool", _mock_pool)

    resp = client.post("/admin/vanna/train", json={
        "branch_code": "TST_01", "question": "probe",
        "sql": "DROP TABLE glbm_cabang"})

    # Router admin memetakan exception ke 500; yang penting: TIDAK tersimpan.
    assert resp.status_code != 200
    assert pool.inserts == [], "jalur admin pun tidak boleh menyimpan DDL"
