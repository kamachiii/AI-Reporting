"""Tingkat admin: admin perusahaan bukan admin sistem.

Latar: akun `adminOp` terdaftar di `platform_admins` (warisan DB asal) sekaligus
ditugaskan sebagai admin perusahaan LCL. Karena tingkat tertinggi selalu menang,
ia melihat seluruh menu admin sistem, padahal maksudnya hanya mengelola role
perusahaannya. Aturan yang diuji di sini: satu akun hanya memegang satu tingkat,
dan penugasan perusahaan menang atas baris `platform_admins`.

Tes ini menguji fungsi murni `_muat_akses_admin` (tanpa HTTP) dan `/auth/me`
(lewat HTTP dengan pool tiruan), karena inilah satu-satunya tempat aturan itu
diputuskan.
"""
import asyncio
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient

from app.core import database
from app.core.config import settings
from app.main import app
from app.routers import auth as auth_router
from app.routers.auth import _muat_akses_admin


def _token(user_id: int = 31) -> str:
    return jwt.encode(
        {"sub": str(user_id), "user_id": user_id, "role": "user",
         "allowed_branches": ["LCL_01"],
         "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        settings.secret_key, algorithm=settings.algorithm)


def _creds(token: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


class PoolAkses:
    """Pool tiruan untuk query tingkat admin.

    Menirukan tiga bentuk query yang dipakai `_muat_akses_admin`: daftar
    penugasan perusahaan (`fetch`), keberadaan baris platform_admin
    (`fetchval`), dan baris akun saat `/auth/me` (`fetchrow`).
    """

    def __init__(self, platform=False, companies=None, user=None, branches=None):
        self.platform = platform
        self.companies = companies or []
        # branches: {company_code: [kode cabang]}; kosong = seluruh perusahaan.
        self.branches = branches or {}
        self.user = user

    async def fetch(self, query, *args):
        if "company_admin_assignments" in query:
            return [{"company_code": kode,
                     "branch_codes": list(self.branches.get(kode) or [])}
                    for kode in self.companies]
        return []

    async def fetchval(self, query, *args):
        if "platform_admins" in query:
            return 1 if self.platform else None
        return None

    async def fetchrow(self, query, *args):
        if "FROM users" in query:
            return self.user
        return None


@pytest.fixture
def pool(monkeypatch):
    def pasang(**kwargs):
        obj = PoolAkses(**kwargs)

        async def _pool():
            return obj
        # `auth.py` mengimpor get_core_pool langsung, jadi menambal modul
        # database saja tidak cukup: nama di modul auth sudah terikat.
        monkeypatch.setattr(database, "get_core_pool", _pool)
        monkeypatch.setattr(auth_router, "get_core_pool", _pool)
        return obj
    return pasang


def _akses(pool_obj, role="user", user_id=31):
    return asyncio.run(_muat_akses_admin(pool_obj, {"id": user_id, "role": role}))


# --- Aturan inti -------------------------------------------------------------

def test_admin_perusahaan_bukan_admin_sistem(pool):
    """Kasus adminOp: baris platform_admins ada, tapi ditugaskan di perusahaan."""
    hasil = _akses(pool(platform=True, companies=["LCL"]))
    assert hasil["is_company_admin"] is True
    assert hasil["is_platform_admin"] is False
    assert hasil["companies"] == ["LCL"]


def test_delegasi_platform_tanpa_perusahaan_tetap_admin_sistem(pool):
    hasil = _akses(pool(platform=True, companies=[]))
    assert hasil["is_platform_admin"] is True
    assert hasil["is_company_admin"] is False
    assert hasil["companies"] == []


def test_root_admin_tetap_admin_sistem_meski_punya_perusahaan(pool):
    """Akun `role='admin'` yang mengangkat admin perusahaan tidak kehilangan hak."""
    hasil = _akses(pool(platform=False, companies=["LCL"]), role="admin")
    assert hasil["is_root_admin"] is True
    assert hasil["is_platform_admin"] is True


def test_user_biasa_tanpa_penugasan_bukan_admin(pool):
    hasil = _akses(pool(platform=False, companies=[]))
    assert hasil == {"is_root_admin": False, "is_platform_admin": False,
                     "is_company_admin": False, "companies": [],
                     "admin_branches": []}


def test_admin_perusahaan_tidak_mendapat_daftar_perusahaan_lain(pool):
    """Admin perusahaan hanya milik perusahaannya, bukan semua perusahaan."""
    hasil = _akses(pool(platform=True, companies=["LCL"]))
    assert hasil["companies"] == ["LCL"]
    assert hasil["is_platform_admin"] is False


# --- Endpoint /auth/me -------------------------------------------------------

def test_me_mengembalikan_keadaan_dari_db_bukan_token(pool):
    """Token dibuat saat login; /auth/me harus membaca DB, bukan mempercayai token."""
    pool(platform=True, companies=["LCL"],
         user={"id": 31, "username": "adminOp", "role": "user", "is_active": True})
    klien = TestClient(app)
    r = klien.get("/auth/me", headers={"Authorization": f"Bearer {_token(31)}"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["is_company_admin"] is True
    assert data["is_platform_admin"] is False
    assert data["username"] == "adminOp"


def test_me_menolak_akun_nonaktif(pool):
    pool(platform=False, companies=[],
         user={"id": 31, "username": "adminOp", "role": "user", "is_active": False})
    klien = TestClient(app)
    r = klien.get("/auth/me", headers={"Authorization": f"Bearer {_token(31)}"})
    assert r.status_code == 401


def test_me_menolak_tanpa_token():
    r = TestClient(app).get("/auth/me")
    assert r.status_code in (401, 403)
