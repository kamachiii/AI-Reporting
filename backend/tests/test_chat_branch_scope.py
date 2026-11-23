"""Role cabang saat chat dan jejak audit untuk penolakan akses."""
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.routers import chat


def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_akun_legacy_tanpa_penugasan_memakai_role_lama():
    """Login nyata akun lama memberi branch_roles kosong; chat harus tetap jalan."""
    user = {"user_id": 16, "role": "service_manager", "branch_roles": {}}
    assert await chat._user_for_branch(user, "TST_01") == user


@pytest.mark.anyio
async def test_branch_roles_tidak_ada_dianggap_legacy():
    user = {"user_id": 16, "role": "service_manager"}
    assert await chat._user_for_branch(user, "TST_01") == user


@pytest.mark.anyio
async def test_penugasan_perusahaan_memakai_role_cabang():
    user = {"user_id": 9, "role": "user",
            "branch_roles": {"TST_01": "service_manager"}}
    assert (await chat._user_for_branch(user, "TST_01"))["role"] == "service_manager"


@pytest.mark.anyio
async def test_cabang_tanpa_role_ditolak_dan_dicatat(monkeypatch):
    catat = AsyncMock()
    monkeypatch.setattr(chat, "catat_penolakan_chat", catat)
    user = {"user_id": 9, "role": "user",
            "branch_roles": {"TST_02": "sales_manager"}}
    with pytest.raises(HTTPException) as galat:
        await chat._user_for_branch(user, "TST_01")
    assert galat.value.status_code == 403
    catat.assert_awaited_once()
    assert catat.await_args.args[3] == "branch_role_missing"


@pytest.mark.anyio
async def test_penolakan_tetap_403_walau_pencatatan_gagal(monkeypatch):
    """Gangguan saat mencatat tidak boleh mengubah jawaban ke pengguna."""
    async def gagal(*args, **kwargs):
        raise RuntimeError("audit down")
    monkeypatch.setattr(chat, "get_core_pool", gagal)
    await chat.catat_penolakan_chat({"user_id": 9, "role": "user"}, "TST_01",
                                    "Role belum ditetapkan.", "branch_role_missing")


class _PoolCabang:
    def __init__(self, rows):
        self.rows = rows
        self.args = None

    async def fetch(self, sql, *args):
        self.args = args
        return self.rows


@pytest.mark.anyio
async def test_daftar_cabang_chat_multi_database_tanpa_kredensial(monkeypatch):
    """Akun multi-database melihat setiap cabang/sumbernya; host & password tidak ikut."""
    pool = _PoolCabang([
        {"code": "LCL_01", "name": "Lokal SQL Server", "company_code": "LCL",
         "company_name": "Lokal", "db_engine": "sqlserver", "connected": True},
        {"code": "TST_01", "name": "Tes PG", "company_code": "CMP_01",
         "company_name": "Company", "db_engine": "postgresql", "connected": True},
        {"code": "TST_09", "name": "Belum terhubung", "company_code": "CMP_01",
         "company_name": "Company", "db_engine": None, "connected": None},
    ])

    async def ambil_pool():
        return pool
    monkeypatch.setattr(chat, "get_core_pool", ambil_pool)
    user = {"user_id": 30, "role": "user",
            "allowed_branches": ["LCL_01", "TST_01", "TST_09"],
            "branch_roles": {"LCL_01": "direksi"}}
    hasil = await chat.chat_branches(user)
    assert pool.args == (["LCL_01", "TST_01", "TST_09"],)
    cabang = {c["code"]: c for c in hasil["branches"]}
    assert cabang["LCL_01"]["source_engine"] == "SQL Server"
    assert cabang["LCL_01"]["role"] == "direksi"
    assert cabang["TST_01"]["source_engine"] == "PostgreSQL"
    assert cabang["TST_01"]["role"] == "user"
    assert cabang["TST_09"] == {**cabang["TST_09"], "connected": False, "source_engine": None}
    for item in hasil["branches"]:
        assert not {"db_host", "db_password", "db_username", "db_name"} & set(item)


@pytest.mark.anyio
async def test_daftar_cabang_chat_kosong_tanpa_query(monkeypatch):
    async def tidak_boleh():
        raise AssertionError("pool tidak boleh dibuka tanpa cabang")
    monkeypatch.setattr(chat, "get_core_pool", tidak_boleh)
    assert await chat.chat_branches({"user_id": 1, "role": "user",
                                     "allowed_branches": []}) == {"branches": []}
