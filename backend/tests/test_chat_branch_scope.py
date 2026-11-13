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
