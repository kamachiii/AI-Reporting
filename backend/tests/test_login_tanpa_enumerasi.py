"""Review 1.14: login tidak membocorkan username mana yang terdaftar atau nonaktif."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from app.core.security import hash_password
from app.routers import auth as auth_mod

PW = hash_password("rahasia123")


class PoolLogin:
    def __init__(self, user):
        self.user = user

    async def fetchrow(self, q, *a):
        return self.user if "FROM users" in q else None


async def _login(user, password, host):
    auth_mod._login_attempts.clear()
    with patch("app.routers.auth.get_core_pool", return_value=PoolLogin(user)):
        await auth_mod.login(SimpleNamespace(username="x", password=password),
                             SimpleNamespace(client=SimpleNamespace(host=host)))


@pytest.mark.anyio
async def test_username_tak_dikenal_tetap_menjalankan_bcrypt():
    panggilan = []
    asli = auth_mod.verify_password
    with patch("app.routers.auth.verify_password", side_effect=lambda p, h: panggilan.append(h) or asli(p, h)):
        with pytest.raises(HTTPException) as galat:
            await _login(None, "apa-saja", "10.0.0.1")
    assert galat.value.status_code == 401 and panggilan and panggilan[0].startswith("$2")


@pytest.mark.anyio
async def test_akun_nonaktif_dengan_password_salah_sama_dengan_salah_biasa():
    user = {"id": 5, "username": "x", "password_hash": PW, "role": "user", "is_active": False}
    with pytest.raises(HTTPException) as galat:
        await _login(user, "salah", "10.0.0.2")
    assert galat.value.status_code == 401 and galat.value.detail == "Username atau password salah"


@pytest.mark.anyio
async def test_akun_nonaktif_dengan_password_benar_diberi_tahu():
    user = {"id": 5, "username": "x", "password_hash": PW, "role": "user", "is_active": False}
    with pytest.raises(HTTPException) as galat:
        await _login(user, "rahasia123", "10.0.0.3")
    assert galat.value.status_code == 403
