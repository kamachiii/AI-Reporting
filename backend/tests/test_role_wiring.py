"""Test wiring RBAC Fase C K2 (guard, sc berperilaku, replay anti-poison, login all-branch)."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.role_guard import RoleDitolak


def _tenant_dua_tabel():
    return {"tenant_id": 3, "branch_code": "TST_01",
            "knowledge_base": "kb",
            "schema_config_json": {"tables": {
                "untt_penjualan": {"columns": [{"name": "nomor"}, {"name": "hjakhir"}]},
                "srvt_wo": {"columns": [{"name": "nomor"}]}}}}


SALES_ROW = {"allowed_tables": ["untt_penjualan"],
             "denied_columns": [], "allowed_branches_mode": "own"}


class _Ctx:
    def __init__(self, v):
        self.v = v

    async def __aenter__(self):
        return self.v

    async def __aexit__(self, *a):
        pass


# --- require_roles -----------------------------------------------------------
@pytest.mark.anyio
async def test_require_roles_terima_bisnis_tolak_admin():
    from jose import jwt
    from fastapi import HTTPException
    from app.core import security as sec
    from app.core.config import settings

    async def _pool(role, aktif=True):
        p = AsyncMock()

        async def _fr(q, *a):
            return {"role": role, "is_active": aktif}
        p.fetchrow = _fr
        return p

    async def _panggil(guard, db_role, token_role="user", aktif=True):
        tok = jwt.encode({"user_id": 7, "role": token_role},
                         settings.secret_key, algorithm=settings.algorithm)
        cred = MagicMock()
        cred.credentials = tok
        with patch("app.core.database.get_core_pool",
                   return_value=await _pool(db_role, aktif)):
            return await guard(cred)

    guard = sec.require_roles("user", "sales_manager")
    out = await _panggil(guard, "sales_manager")
    assert out["user_id"] == 7
    # klaim basi disegarkan dari DB
    out2 = await _panggil(guard, "sales_manager", token_role="direksi")
    assert out2["role"] == "sales_manager"
    with pytest.raises(HTTPException) as e:
        await _panggil(guard, "admin")
    assert e.value.status_code == 403
    with pytest.raises(HTTPException):
        await _panggil(guard, "sales_manager", aktif=False)
    with pytest.raises(HTTPException):
        await _panggil(guard, "superhero")


@pytest.mark.anyio
async def test_require_user_role_tolak_admin_terima_7():
    from jose import jwt
    from fastapi import HTTPException
    from app.core import security as sec
    from app.core.config import settings

    async def _panggil(db_role):
        tok = jwt.encode({"user_id": 7, "role": "user"},
                         settings.secret_key, algorithm=settings.algorithm)
        cred = MagicMock()
        cred.credentials = tok
        p = AsyncMock()

        async def _fr(q, *a):
            return {"role": db_role, "is_active": True}
        p.fetchrow = _fr
        with patch("app.core.database.get_core_pool", return_value=p):
            return await sec.require_user_role(cred)

    for r in ["user", "sales_manager", "direksi", "service_manager",
              "sales_supervisor", "finance_manager", "accounting_manager",
              "admin_head"]:
        out = await _panggil(r)
        assert out["role"] == r
    with pytest.raises(HTTPException) as e:
        await _panggil("admin")
    assert e.value.status_code == 403


# --- _sc_berperan ------------------------------------------------------------
@pytest.mark.anyio
async def test_sc_berperan_legacy_paritas():
    from app.services.vanna_engine import _sc_berperan
    with patch("app.services.vanna_engine.muat_kb_gabungan",
               return_value={"tabel_dilarang": []}):
        sc, kbf, dibatasi, _, _ = await _sc_berperan(
            AsyncMock(), _tenant_dua_tabel(), {"user_id": 1, "username": "t"})
    assert set(sc["tables"].keys()) == {"untt_penjualan", "srvt_wo"}
    assert dibatasi is False


@pytest.mark.anyio
async def test_sc_berperan_role_menyempit():
    from app.services.vanna_engine import _sc_berperan
    with patch("app.services.vanna_engine.muat_kb_gabungan",
               return_value={"tabel_dilarang": []}), \
         patch("app.services.vanna_engine.ambil_izin_role",
               return_value=dict(SALES_ROW)):
        sc, kbf, dibatasi, _, _ = await _sc_berperan(
            AsyncMock(), _tenant_dua_tabel(),
            {"user_id": 1, "username": "t", "role": "sales_manager"})
    assert set(sc["tables"].keys()) == {"untt_penjualan"}
    assert dibatasi is True


@pytest.mark.anyio
async def test_sc_berperan_role_rusak_fail_closed():
    from app.services.sql_guard import SqlGuardError
    from app.services.vanna_engine import _sc_berperan
    with patch("app.services.vanna_engine.muat_kb_gabungan",
               return_value={"tabel_dilarang": []}), \
         patch("app.services.vanna_engine.ambil_izin_role",
               return_value={"allowed_tables": [], "denied_columns": [],
                             "allowed_branches_mode": "own"}):
        with pytest.raises(SqlGuardError):
            await _sc_berperan(
                AsyncMock(), _tenant_dua_tabel(),
                {"user_id": 1, "username": "t", "role": "sales_manager"})


# --- replay anti-poison ------------------------------------------------------
@pytest.mark.anyio
async def test_replay_lintas_role_miss_tanpa_stale():
    """Memori scope lain: MISS, baris bersama TIDAK di-stale-kan."""
    from app.services.vanna_engine import _replay_memory_terverifikasi

    async def _verify(pool, sql, sc, **kw):
        # skema-efektif-role (tanpa srvt_wo) -> gagal; skema penuh -> lolos
        ok = "srvt_wo" in (sc.get("tables") or {})
        if ok:
            return {"verdict": {"ok": True, "gate": None, "reason": "lolos",
                                "detail": {}},
                    "result": {"columns": ["a"], "rows": [[1]],
                               "row_count": 1, "duration_ms": 1,
                               "truncated": False}}
        return {"verdict": {"ok": False, "gate": "whitelist",
                            "reason": "di luar izin role"}, "result": None}

    exec_calls = []

    class PoolEksekusi(AsyncMock):
        async def execute(self, q, *a):
            exec_calls.append(q)

    with patch("app.services.vanna_engine.muat_kb_gabungan",
               return_value={"tabel_dilarang": []}), \
         patch("app.services.vanna_engine.ambil_izin_role",
               return_value=dict(SALES_ROW)), \
         patch("app.services.vanna_engine.verify_and_execute",
               side_effect=_verify):
        out = await _replay_memory_terverifikasi(
            PoolEksekusi(), AsyncMock(), _tenant_dua_tabel(), 77,
            "SELECT nomor FROM srvt_wo",
            {"user_id": 1, "username": "t", "role": "sales_manager"})
    assert out is None
    assert not any("stale" in q for q in exec_calls)


@pytest.mark.anyio
async def test_replay_basi_beneran_tetap_stale():
    """Gagal di skema penuh juga -> stale seperti K1 (meski user ber-role)."""
    from app.services.vanna_engine import _replay_memory_terverifikasi

    async def _verify_gagal(pool, sql, sc, **kw):
        return {"verdict": {"ok": False, "gate": "profil",
                            "reason": "fungsi dilarang"}, "result": None}

    exec_calls = []

    class PoolEksekusi(AsyncMock):
        async def execute(self, q, *a):
            exec_calls.append(q)

    with patch("app.services.vanna_engine.muat_kb_gabungan",
               return_value={"tabel_dilarang": []}), \
         patch("app.services.vanna_engine.ambil_izin_role",
               return_value=dict(SALES_ROW)), \
         patch("app.services.vanna_engine.verify_and_execute",
               side_effect=_verify_gagal):
        out = await _replay_memory_terverifikasi(
            PoolEksekusi(), AsyncMock(), _tenant_dua_tabel(), 77,
            "SELECT pg_sleep(1)",
            {"user_id": 1, "username": "t", "role": "sales_manager"})
    assert out is None
    assert any("stale" in q for q in exec_calls)


# --- login branches-all ------------------------------------------------------
@pytest.mark.anyio
async def test_prompt_role_tanpa_ddl_terlarang():
    """Fase C: prompt LLM user ber-role tak memuat DDL/contoh tabel terlarang."""
    from app.services.vanna_engine import jalankan_mode_vanna

    tertangkap = {}

    async def fake_llm(sys_msg, prompt, cfg):
        tertangkap["prompt"] = prompt
        return "```sql\nSELECT nomor FROM untt_penjualan;\n```"

    fake_core_pool = AsyncMock()
    fake_core_pool.fetchrow = AsyncMock(return_value=None)
    fake_core_pool.fetch = AsyncMock(return_value=[])
    fake_core_pool.execute = AsyncMock()

    ctx = ("Table untt_penjualan columns: nomor.\n\n"
           "Table srvt_wo columns: nomor.\n\n"
           "Example SQL: SELECT nomor FROM srvt_wo.")
    tenant = {"tenant_id": 3, "branch_code": "TST_01",
              "knowledge_base": "kb",
              "schema_config_json": {"tables": {
                  "untt_penjualan": {"columns": [{"name": "nomor"}]},
                  "srvt_wo": {"columns": [{"name": "nomor"}]}}}}
    with patch("app.services.vanna_engine.resolve_tenant", return_value=tenant), \
         patch("app.services.vanna_engine.resolve_ai_config", return_value={"model": "t"}), \
         patch("app.services.vanna_engine.ambil_konteks_vanna", return_value=(ctx, [])), \
         patch("app.services.vanna_engine.muat_kb_gabungan", return_value={"tabel_dilarang": []}), \
         patch("app.services.vanna_engine.ambil_izin_role", return_value=dict(SALES_ROW)), \
         patch("app.services.vanna_engine.verify_and_execute", return_value={
             "verdict": {"ok": True, "gate": None, "reason": "lolos", "detail": {}},
             "result": {"columns": ["nomor"], "rows": [["X1"]],
                        "row_count": 1, "duration_ms": 1, "truncated": False}}), \
         patch("app.services.vanna_engine._is_explanatory_question", return_value=False), \
         patch("app.services.vanna_engine._is_conversational_question", return_value=False), \
         patch("app.services.vanna_engine._is_data_cutoff_question", return_value=None), \
         patch("app.services.vanna_engine.is_schema_map_question", return_value=False), \
         patch("app.services.vanna_engine.deteksi_topik_eksplisit", return_value=None), \
         patch("app.services.vanna_engine.deteksi_topik_riwayat_percakapan", new=AsyncMock(return_value=None)):
        res = await jalankan_mode_vanna(
            fake_core_pool, AsyncMock(),
            {"user_id": 1, "username": "t", "role": "sales_manager"},
            "tampilkan nomor penjualan saring konteks xyz", "TST_01",
            llm_call_fn=fake_llm)
    assert res["source"] == "vanna"
    assert "srvt_wo" not in tertangkap["prompt"]
    assert "untt_penjualan" in tertangkap["prompt"]


@pytest.mark.anyio
async def test_prompt_legacy_tanpa_saring():
    """Paritas: tanpa role, konteks diteruskan utuh."""
    from app.services.vanna_engine import jalankan_mode_vanna

    tertangkap = {}

    async def fake_llm(sys_msg, prompt, cfg):
        tertangkap["prompt"] = prompt
        return "```sql\nSELECT nomor FROM srvt_wo;\n```"

    fake_core_pool = AsyncMock()
    fake_core_pool.fetchrow = AsyncMock(return_value=None)
    fake_core_pool.fetch = AsyncMock(return_value=[])
    fake_core_pool.execute = AsyncMock()

    ctx = ("Table untt_penjualan columns: nomor.\n\n"
           "Table srvt_wo columns: nomor.")
    tenant = {"tenant_id": 3, "branch_code": "TST_01",
              "knowledge_base": "kb",
              "schema_config_json": {"tables": {
                  "untt_penjualan": {"columns": [{"name": "nomor"}]},
                  "srvt_wo": {"columns": [{"name": "nomor"}]}}}}
    with patch("app.services.vanna_engine.resolve_tenant", return_value=tenant), \
         patch("app.services.vanna_engine.resolve_ai_config", return_value={"model": "t"}), \
         patch("app.services.vanna_engine.ambil_konteks_vanna", return_value=(ctx, [])), \
         patch("app.services.vanna_engine.muat_kb_gabungan", return_value={"tabel_dilarang": []}), \
         patch("app.services.vanna_engine.verify_and_execute", return_value={
             "verdict": {"ok": True, "gate": None, "reason": "lolos", "detail": {}},
             "result": {"columns": ["nomor"], "rows": [["X1"]],
                        "row_count": 1, "duration_ms": 1, "truncated": False}}), \
         patch("app.services.vanna_engine._is_explanatory_question", return_value=False), \
         patch("app.services.vanna_engine._is_conversational_question", return_value=False), \
         patch("app.services.vanna_engine._is_data_cutoff_question", return_value=None), \
         patch("app.services.vanna_engine.is_schema_map_question", return_value=False), \
         patch("app.services.vanna_engine.deteksi_topik_eksplisit", return_value=None), \
         patch("app.services.vanna_engine.deteksi_topik_riwayat_percakapan", new=AsyncMock(return_value=None)):
        res = await jalankan_mode_vanna(
            fake_core_pool, AsyncMock(),
            {"user_id": 1, "username": "t"},
            "tampilkan nomor wo legacy xyz", "TST_01",
            llm_call_fn=fake_llm)
    assert res["source"] == "vanna"
    assert "srvt_wo" in tertangkap["prompt"]


@pytest.mark.anyio
async def test_prompt_memuat_glosarium_kb():
    """Glosarium tenant sampai ke prompt vanna (kasus 20000km)."""
    from app.services.vanna_engine import jalankan_mode_vanna

    tertangkap = {}

    async def fake_llm(sys_msg, prompt, cfg):
        tertangkap["prompt"] = prompt
        return "```sql\nSELECT w.nomor FROM srvt_wo w WHERE w.tanggal >= DATE '2024-01-01' AND w.tanggal < DATE '2025-01-01' AND EXISTS (SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor AND d.nama_tasklist ILIKE '% 20.000%');\n```"

    fake_core_pool = AsyncMock()
    fake_core_pool.fetchrow = AsyncMock(return_value=None)
    fake_core_pool.fetch = AsyncMock(return_value=[])
    fake_core_pool.execute = AsyncMock()
    tenant = {"tenant_id": 3, "branch_code": "TST_01",
              "knowledge_base": "kb",
              "schema_config_json": {"tables": {
                  "srvt_wo": {"columns": [{"name": "nomor"},{"name":"tanggal"}]},
                  "srvt_wodetail": {"columns": [{"name":"nomor_wo"},{"name":"nama_tasklist"}]}}}}
    kb = {"tabel_dilarang": [],
          "glossary": [{"istilah": "service 20000km",
                        "arti": "Tertulis '20.000 KM', filter '%20.000%'."}]}
    with patch("app.services.vanna_engine.resolve_tenant", return_value=tenant), \
         patch("app.services.vanna_engine.resolve_ai_config", return_value={"model": "t"}), \
         patch("app.services.vanna_engine.ambil_konteks_vanna", return_value=("ctx", [])), \
         patch("app.services.vanna_engine.muat_kb_gabungan", return_value=kb), \
         patch("app.services.vanna_engine.verify_and_execute", return_value={
             "verdict": {"ok": True, "gate": None, "reason": "lolos", "detail": {}},
             "result": {"columns": ["nomor"], "rows": [["X1"]],
                        "row_count": 1, "duration_ms": 1, "truncated": False}}), \
         patch("app.services.vanna_engine._is_explanatory_question", return_value=False), \
         patch("app.services.vanna_engine._is_conversational_question", return_value=False), \
         patch("app.services.vanna_engine._is_data_cutoff_question", return_value=None), \
         patch("app.services.vanna_engine.is_schema_map_question", return_value=False), \
         patch("app.services.vanna_engine.deteksi_topik_eksplisit", return_value=None), \
         patch("app.services.vanna_engine.deteksi_topik_riwayat_percakapan", new=AsyncMock(return_value=None)):
        res = await jalankan_mode_vanna(
            fake_core_pool, AsyncMock(),
            {"user_id": 1, "username": "t"},
            "berapa service 20000km tahun 2024?", "TST_01",
            llm_call_fn=fake_llm)
    assert res["source"] == "vanna"
    assert "20.000 KM" in tertangkap["prompt"]


@pytest.mark.anyio
async def test_login_direksi_dapat_semua_cabang():
    from types import SimpleNamespace
    from app.core.security import hash_password
    from app.routers import auth as auth_mod

    pw = hash_password("rahasia123")

    class PoolLogin(AsyncMock):
        async def fetchrow(self, q, *a):
            if "FROM users" in q:
                return {"id": 9, "username": "dir", "password_hash": pw,
                        "role": "direksi", "is_active": True}
            if "role_permissions" in q:
                return {"allowed_branches_mode": "all"}
            return None

        async def fetch(self, q, *a):
            if "user_branches" in q:
                return [{"code": "TST_01"}]
            if "FROM branches" in q:
                return [{"code": "TST_01"}, {"code": "TST_02"}]
            return []

    with patch("app.routers.auth.get_core_pool", return_value=PoolLogin()):
        req = SimpleNamespace(username="dir", password="rahasia123")
        web = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))
        out = await auth_mod.login(req, web)
    assert set(out.allowed_branches) == {"TST_01", "TST_02"}
