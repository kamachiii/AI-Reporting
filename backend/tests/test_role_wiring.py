"""Test wiring RBAC Fase C K2 (guard, skema berperan, login all-branch)."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.role_guard import RoleDitolak


def _tenant_dua_tabel():
    return {"tenant_id": 3, "branch_code": "TST_01",
            "knowledge_base": {},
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
    import jwt
    from fastapi import HTTPException
    from app.core import security as sec
    from app.core.config import settings

    async def _pool(role, aktif=True):
        p = AsyncMock()

        async def _fr(q, *a):
            if "role_permissions" in q:
                return dict(SALES_ROW)
            return {"role": role, "is_active": aktif}
        p.fetchrow = _fr
        p.fetch = AsyncMock(return_value=[])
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
async def test_require_roles_hentikan_dan_audit_scope_role_tidak_tersedia():
    import jwt
    from fastapi import HTTPException
    from app.core import security as sec
    from app.core.config import settings
    from app.services.role_guard import RolePermissionUnavailable

    pool = AsyncMock()
    pool.fetchrow = AsyncMock(return_value={"role": "sales_manager", "is_active": True})
    audit = AsyncMock(return_value=123)
    token = jwt.encode({"user_id": 7, "role": "sales_manager"},
                       settings.secret_key, algorithm=settings.algorithm)
    credentials = MagicMock(credentials=token)
    with patch("app.core.database.get_core_pool", return_value=pool), \
         patch("app.services.role_guard.ambil_izin_role",
               side_effect=RolePermissionUnavailable("sales_manager", "permission_read_failed")), \
         patch("app.services.role_guard.catat_gagal_scope_role", audit):
        with pytest.raises(HTTPException) as exc:
            await sec.require_roles("sales_manager")(credentials)
    assert exc.value.status_code == 503
    audit.assert_awaited_once()


@pytest.mark.anyio
async def test_require_user_role_tolak_admin_terima_7():
    import jwt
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
            if "role_permissions" in q:
                return dict(SALES_ROW)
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
async def test_sc_berperan_role_explicit_allows_schema_over_150_tables():
    from app.services.vanna_engine import _sc_berperan
    tables = {
        f"table_{index}": {"columns": [{"name": "id"}]}
        for index in range(200)
    }
    tenant = {
        "tenant_id": 3, "branch_code": "TST_01", "knowledge_base": {},
        "schema_config_json": {"tables": tables},
    }
    role_permissions = {
        "permission_mode": "unrestricted", "allowed_tables": [],
        "denied_tables": [], "denied_columns": [],
        "allowed_branches_mode": "own",
    }
    with patch("app.services.vanna_engine.muat_kb_gabungan",
               return_value={"tabel_dilarang": []}), \
         patch("app.services.vanna_engine.ambil_izin_role",
               return_value=role_permissions):
        schema, _, scoped, _, _ = await _sc_berperan(
            AsyncMock(), tenant,
            {"user_id": 1, "username": "t", "role": "sales_manager"})
    assert scoped is True
    assert set(schema["tables"]) == set(tables)


@pytest.mark.anyio
async def test_sc_berperan_role_rusak_fail_closed():
    from app.services.sql_guard import SqlGuardError
    from app.services.vanna_engine import _sc_berperan
    with patch("app.services.vanna_engine.muat_kb_gabungan",
               return_value={"tabel_dilarang": []}), \
         patch("app.services.vanna_engine.ambil_izin_role",
               return_value={"allowed_tables": [], "denied_columns": [],
                             "allowed_branches_mode": "own"}):
        from app.services.role_guard import RolePermissionUnavailable
        with pytest.raises(RolePermissionUnavailable):
            await _sc_berperan(
                AsyncMock(), _tenant_dua_tabel(),
                {"user_id": 1, "username": "t", "role": "sales_manager"})


@pytest.mark.anyio
@pytest.mark.parametrize("rusak", ["{bukan json", "[1, 2]"])
async def test_sc_berperan_snapshot_rusak_adalah_kegagalan_teknis(rusak):
    """Review 3.4: snapshot skema rusak tidak boleh menjadi skema kosong diam-diam."""
    from app.services.sql_guard import SqlGuardError
    from app.services.vanna_engine import _sc_berperan
    tenant = {**_tenant_dua_tabel(), "schema_config_json": rusak}
    with patch("app.services.vanna_engine.muat_kb_gabungan", return_value={"tabel_dilarang": []}):
        with pytest.raises(SqlGuardError, match="rusak"):
            await _sc_berperan(AsyncMock(), tenant, {"user_id": 1, "username": "t"})


_TANPA_ATURAN_SUMBER = {
    "permission_mode": "allow", "allowed_tables": [], "denied_tables": [],
    "denied_columns": [], "allowed_branches_mode": "own", "mapping_missing": True,
}


@pytest.mark.anyio
async def test_sc_berperan_role_baru_tanpa_aturan_sumber_ditolak():
    """Review 3.19 (K4): role kustom tanpa aturan untuk sumber mode lama tidak bisa query."""
    from app.services.role_guard import RolePermissionUnavailable
    from app.services.vanna_engine import _sc_berperan
    with patch("app.services.vanna_engine.muat_kb_gabungan",
               return_value={"tabel_dilarang": []}),          patch("app.services.vanna_engine.ambil_izin_role",
               return_value=dict(_TANPA_ATURAN_SUMBER)):
        with pytest.raises(RolePermissionUnavailable) as galat:
            await _sc_berperan(
                AsyncMock(), _tenant_dua_tabel(),
                {"user_id": 1, "username": "t", "role": "regional_analyst"})
    assert galat.value.reason_code == "source_mapping_missing"


@pytest.mark.anyio
async def test_sc_berperan_role_tanpa_aturan_sumber_tetap_dapat_akses_lewat_kategori():
    """Sumber mode kategori: pemberian kategori tetap berlaku walau aturan role per sumber belum ada."""
    from app.services.kategori_grant import gabung_izin_kategori
    from app.services.vanna_engine import _sc_berperan

    async def lewat_kategori(pool, *, role, db_connection_id, branch_code, izin_lama, nama_tabel_skema):
        return gabung_izin_kategori({"allowed_tables": ["srvt_wo"], "denied_columns": []},
                                    izin_lama, nama_tabel_skema)
    with patch("app.services.vanna_engine.muat_kb_gabungan",
               return_value={"tabel_dilarang": []}),          patch("app.services.vanna_engine.ambil_izin_role",
               return_value=dict(_TANPA_ATURAN_SUMBER)),          patch("app.services.kategori_akses.izin_efektif_sumber", side_effect=lewat_kategori):
        sc, _, dibatasi, _, _ = await _sc_berperan(
            AsyncMock(), _tenant_dua_tabel(),
            {"user_id": 1, "username": "t", "role": "regional_analyst"})
    assert set(sc["tables"]) == {"srvt_wo"} and dibatasi is True


# --- login branches-all ------------------------------------------------------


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
                return {"allowed_tables": ["untt_penjualan"],
                        "denied_columns": [], "allowed_branches_mode": "all"}
            return None

        async def fetchval(self, q, *a):
            if "user_company_role_settings" in q:
                return None
            return None

        async def fetch(self, q, *a):
            if "target.company_code = c.code" in q:
                assert "anchor.company_code" in q
                return [{"code": "TST_01"}, {"code": "TST_02"}]
            if "user_branches" in q:
                return [{"code": "TST_01"}]
            return []

    with patch("app.routers.auth.get_core_pool", return_value=PoolLogin()):
        req = SimpleNamespace(username="dir", password="rahasia123")
        web = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))
        out = await auth_mod.login(req, web)
    assert set(out.allowed_branches) == {"TST_01", "TST_02"}


@pytest.mark.anyio
async def test_login_hentikan_dan_audit_izin_role_yang_hilang():
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.core.security import hash_password
    from app.routers import auth as auth_mod

    pw = hash_password("rahasia123")
    pool = AsyncMock()

    async def fetchrow(query, *args):
        if "FROM users" in query:
            return {"id": 9, "username": "sales", "password_hash": pw,
                    "role": "sales_manager", "is_active": True}
        if "role_permissions" in query:
            return None
        return None

    pool.fetchrow = fetchrow
    audit = AsyncMock(return_value=124)
    request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))
    with patch("app.routers.auth.get_core_pool", return_value=pool), \
         patch("app.services.role_guard.catat_gagal_scope_role", audit):
        with pytest.raises(HTTPException) as exc:
            await auth_mod.login(
                SimpleNamespace(username="sales", password="rahasia123"), request)
    assert exc.value.status_code == 503
    audit.assert_awaited_once()


@pytest.mark.anyio
async def test_direksi_all_cabang_dibatasi_ke_perusahaan_assignment_di_guard():
    import jwt
    from app.core import security as sec
    from app.core.config import settings

    pool = AsyncMock()
    pool.fetchrow = AsyncMock(side_effect=[
        {"role": "direksi", "is_active": True},
        {"allowed_tables": ["untt_penjualan"], "denied_columns": [],
         "allowed_branches_mode": "all"},
    ])

    async def fetch(sql, *args):
        assert args == (9,)
        assert "anchor.company_code" in sql
        assert "target.company_code = c.code" in sql
        assert "target_company.is_active = true" in sql
        return [{"code": "A1"}, {"code": "A2"}]

    pool.fetch = fetch
    pool.fetchval = AsyncMock(return_value=None)
    token = jwt.encode({"user_id": 9, "role": "direksi"},
                       settings.secret_key, algorithm=settings.algorithm)
    credentials = MagicMock(credentials=token)
    with patch("app.core.database.get_core_pool", return_value=pool):
        result = await sec.require_roles("direksi")(credentials)
    assert result["allowed_branches"] == ["A1", "A2"]


@pytest.mark.anyio
async def test_company_role_assignment_overrides_legacy_scope_and_sets_effective_role():
    import jwt
    from app.core import security as sec
    from app.core.config import settings

    pool = AsyncMock()
    pool.fetchrow = AsyncMock(return_value={"role": "user", "is_active": True})

    async def fetchval(query, *_args):
        if "user_company_role_settings" in query:
            return True
        return None

    async def fetch(query, *args):
        if "FROM user_branches" in query:
            return [{"code": "LEGACY"}]
        if "FROM user_company_roles" in query:
            return [{"company_code": "CO_A", "role": "sales_manager",
                     "branch_codes": ["A1"], "company_active": True,
                     "allowed_branches_mode": "own", "registry_active": True}]
        assert args == (["A1"], "CO_A")
        return [{"code": "A1"}]

    pool.fetchval = fetchval
    pool.fetch = fetch
    token = jwt.encode({"user_id": 9, "role": "user", "allowed_branches": ["FORGED"]},
                       settings.secret_key, algorithm=settings.algorithm)
    with patch("app.core.database.get_core_pool", return_value=pool):
        result = await sec.require_roles("user")(MagicMock(credentials=token))
    assert result["allowed_branches"] == ["A1"]
    assert result["branch_roles"] == {"A1": "sales_manager"}
    assert result["company_codes"] == ["CO_A"]


@pytest.mark.anyio
async def test_user_branch_scope_read_failure_is_audited_and_denied():
    import jwt
    from fastapi import HTTPException
    from app.core import security as sec
    from app.core.config import settings

    pool = AsyncMock()
    pool.fetchrow = AsyncMock(return_value={"role": "user", "is_active": True})
    pool.fetch = AsyncMock(side_effect=RuntimeError("database unavailable"))
    audit = AsyncMock(return_value=125)
    token = jwt.encode({"user_id": 11, "role": "user"},
                       settings.secret_key, algorithm=settings.algorithm)
    credentials = MagicMock(credentials=token)
    with patch("app.core.database.get_core_pool", return_value=pool), \
         patch("app.services.role_guard.catat_gagal_scope_role", audit):
        with pytest.raises(HTTPException) as error:
            await sec.require_user_role(credentials)
    assert error.value.status_code == 503
    audit.assert_awaited_once()
    assert audit.await_args.kwargs["reason_code"] == "branch_scope_read_failed"


@pytest.mark.anyio
async def test_login_user_branch_scope_read_failure_is_audited_and_denied():
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.core.security import hash_password
    from app.routers import auth as auth_mod

    password_hash = hash_password("rahasia123")
    pool = AsyncMock()
    pool.fetchrow = AsyncMock(return_value={
        "id": 12, "username": "legacy-user", "password_hash": password_hash,
        "role": "user", "is_active": True,
    })
    pool.fetch = AsyncMock(side_effect=RuntimeError("database unavailable"))
    audit = AsyncMock(return_value=126)
    request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))
    with patch("app.routers.auth.get_core_pool", return_value=pool), \
         patch("app.services.role_guard.catat_gagal_scope_role", audit):
        with pytest.raises(HTTPException) as error:
            await auth_mod.login(
                SimpleNamespace(username="legacy-user", password="rahasia123"),
                request)
    assert error.value.status_code == 503
    audit.assert_awaited_once()
    assert audit.await_args.kwargs["reason_code"] == "branch_scope_read_failed"
