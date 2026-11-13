"""Role cabang saat chat: legacy tanpa penugasan vs penugasan perusahaan."""
import pytest
from fastapi import HTTPException

from app.routers.chat import _user_for_branch


def test_akun_legacy_tanpa_penugasan_memakai_role_lama():
    """Login nyata akun lama memberi branch_roles kosong; chat harus tetap jalan."""
    user = {"user_id": 16, "role": "service_manager", "branch_roles": {}}
    assert _user_for_branch(user, "TST_01") == user


def test_branch_roles_tidak_ada_dianggap_legacy():
    user = {"user_id": 16, "role": "service_manager"}
    assert _user_for_branch(user, "TST_01") == user


def test_penugasan_perusahaan_memakai_role_cabang():
    user = {"user_id": 9, "role": "user",
            "branch_roles": {"TST_01": "service_manager"}}
    assert _user_for_branch(user, "TST_01")["role"] == "service_manager"


def test_cabang_tanpa_role_ditolak():
    user = {"user_id": 9, "role": "user",
            "branch_roles": {"TST_02": "sales_manager"}}
    with pytest.raises(HTTPException) as galat:
        _user_for_branch(user, "TST_01")
    assert galat.value.status_code == 403