import pytest
from fastapi import HTTPException

from app.services.user_company_scope import (
    CompanyRoleScopeUnavailable,
    replace_company_role_assignments,
    resolve_company_role_scope,
)


@pytest.mark.anyio
async def test_scope_tidak_dikonfigurasi_tetap_legacy():
    class Pool:
        async def fetchval(self, query, *_args):
            assert "user_company_role_settings" in query
            return None

    assert await resolve_company_role_scope(Pool(), 7) is None


@pytest.mark.anyio
async def test_scope_dikonfigurasi_kosong_tidak_mewarisi_akses_lama():
    class Pool:
        async def fetchval(self, query, *_args):
            return True

        async def fetch(self, query, *_args):
            assert "user_company_roles" in query
            return []

    assert await resolve_company_role_scope(Pool(), 7) == {
        "allowed_branches": [], "branch_roles": {}, "company_codes": []
    }


@pytest.mark.anyio
async def test_role_per_perusahaan_dengan_cabang_terpilih_dan_semua_cabang():
    class Pool:
        async def fetchval(self, query, *_args):
            return True

        async def fetch(self, query, *args):
            if "user_company_roles" in query:
                return [
                    {"company_code": "CO_A", "role": "sales_manager",
                     "branch_codes": ["A1"], "company_active": True,
                     "allowed_branches_mode": "own", "registry_active": True},
                    {"company_code": "CO_B", "role": "direksi",
                     "branch_codes": [], "company_active": True,
                     "allowed_branches_mode": "all", "registry_active": True},
                ]
            if "ANY($1::text[])" in query:
                assert args == (["A1"], "CO_A")
                return [{"code": "A1"}]
            assert args == ("CO_B",)
            return [{"code": "B1"}, {"code": "B2"}]

    scope = await resolve_company_role_scope(Pool(), 9)
    assert scope == {
        "allowed_branches": ["A1", "B1", "B2"],
        "branch_roles": {"A1": "sales_manager", "B1": "direksi", "B2": "direksi"},
        "company_codes": ["CO_A", "CO_B"],
    }


@pytest.mark.anyio
async def test_gagal_validasi_assignment_gagal_tertutup():
    class Pool:
        async def fetchval(self, query, *_args):
            return True

        async def fetch(self, query, *args):
            if "user_company_roles" in query:
                return [{"company_code": "CO_A", "role": "sales_manager",
                         "branch_codes": ["B1"], "company_active": True,
                         "allowed_branches_mode": "own", "registry_active": True}]
            return []

    with pytest.raises(CompanyRoleScopeUnavailable, match="branch_outside_company_or_inactive"):
        await resolve_company_role_scope(Pool(), 10)


@pytest.mark.anyio
async def test_replace_company_roles_persist_explicit_configuration():
    from app.services.user_company_scope import replace_company_role_assignments

    operations = []

    class Pool:
        async def fetchrow(self, query, *args):
            assert "FROM companies" in query
            assert args == ("CO_A",)
            return {"code": "CO_A"}

        async def fetchval(self, query, *args):
            assert "role_registry" in query
            assert args == ("sales_manager",)
            return True

        async def fetch(self, query, *args):
            assert "FROM branches" in query
            assert args == (["A1"], "CO_A")
            return [{"code": "A1"}]

    class Conn:
        async def execute(self, query, *args):
            operations.append((query, args))

    await replace_company_role_assignments(
        Conn(), Pool(), 11,
        [{"company_code": "CO_A", "role": "sales_manager", "branch_codes": ["A1"]}],
    )
    assert "user_company_role_settings" in operations[0][0]
    assert "DELETE FROM user_company_roles" in operations[1][0]
    assert "INSERT INTO user_company_roles" in operations[2][0]
    assert operations[2][1] == (11, "CO_A", "sales_manager", ["A1"])


@pytest.mark.anyio
async def test_replace_rejects_branch_from_another_company_without_mutating():
    operations = []

    class Pool:
        async def fetchrow(self, _query, *_args):
            return {"code": "CO_A"}

        async def fetchval(self, _query, *_args):
            return True

        async def fetch(self, _query, *_args):
            return []

    class Conn:
        async def execute(self, query, *args):
            operations.append((query, args))

    with pytest.raises(HTTPException) as error:
        await replace_company_role_assignments(
            Conn(), Pool(), 11,
            [{"company_code": "CO_A", "role": "sales_manager", "branch_codes": ["B1"]}],
        )
    assert error.value.status_code == 400
    assert operations == []
