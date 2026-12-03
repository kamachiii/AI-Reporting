"""Review 4.5 (CR-M18): token sesi browser di cookie HttpOnly plus CSRF.

Kontrak:
- login memasang cookie HttpOnly (bukan token yang disimpan JS) dan memberi token CSRF;
- cookie sesi saja cukup untuk GET, tetapi metode yang mengubah data wajib membawa X-CSRF-Token yang cocok;
- token CSRF terikat ke token sesi (token CSRF sesi lain ditolak) dan tidak bisa ditebak tanpa secret;
- header Bearer (klien non-browser) tetap jalan tanpa CSRF karena browser tidak mengirimnya otomatis;
- logout menghapus cookie; `/auth/me` mengembalikan token CSRF hanya untuk sesi cookie.
"""
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core import database, security
from app.core.config import settings
from app.main import app
from app.routers import auth as auth_router

pytestmark = pytest.mark.contract


def _token(user_id: int = 31) -> str:
    return jwt.encode(
        {"sub": str(user_id), "user_id": user_id, "role": "user", "allowed_branches": ["LCL_01"],
         "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        settings.secret_key, algorithm=settings.algorithm)


def _mini() -> TestClient:
    mini = FastAPI()

    @mini.api_route("/x", methods=["GET", "POST", "PUT", "DELETE"])
    async def x(kredensial=Depends(security.oauth2_scheme)):
        return {"token": kredensial.credentials if kredensial else None}

    return TestClient(mini)


def test_cookie_cukup_untuk_get():
    klien = _mini()
    klien.cookies.set(security.NAMA_COOKIE_SESI, "tok-a")
    assert klien.get("/x").json() == {"token": "tok-a"}


@pytest.mark.parametrize("metode", ["post", "put", "delete"])
def test_cookie_tanpa_csrf_ditolak_untuk_perubahan(metode):
    klien = _mini()
    klien.cookies.set(security.NAMA_COOKIE_SESI, "tok-a")
    r = getattr(klien, metode)("/x")
    assert r.status_code == 403 and "CSRF" in r.json()["detail"]


def test_cookie_dengan_csrf_cocok_lolos():
    klien = _mini()
    klien.cookies.set(security.NAMA_COOKIE_SESI, "tok-a")
    r = klien.post("/x", headers={security.HEADER_CSRF: security.token_csrf("tok-a")})
    assert r.status_code == 200 and r.json() == {"token": "tok-a"}


def test_csrf_sesi_lain_atau_palsu_ditolak():
    klien = _mini()
    klien.cookies.set(security.NAMA_COOKIE_SESI, "tok-a")
    for palsu in (security.token_csrf("tok-b"), "0" * 64, "tok-a"):
        assert klien.post("/x", headers={security.HEADER_CSRF: palsu}).status_code == 403


def test_bearer_tetap_jalan_tanpa_csrf_dan_menang_atas_cookie():
    klien = _mini()
    klien.cookies.set(security.NAMA_COOKIE_SESI, "tok-cookie")
    r = klien.post("/x", headers={"Authorization": "Bearer tok-header"})
    assert r.status_code == 200 and r.json() == {"token": "tok-header"}


def test_tanpa_kredensial_tetap_none_supaya_guard_menjawab_403():
    assert _mini().post("/x").json() == {"token": None}
    assert TestClient(app).get("/auth/me").status_code == 403


def test_skema_tetap_turunan_httpbearer_untuk_openapi():
    from fastapi.security import HTTPBearer
    assert isinstance(security.oauth2_scheme, HTTPBearer)


class _PoolMe:
    def __init__(self):
        self.user = {"id": 31, "username": "u31", "role": "user", "is_active": True, "token_version": 0}

    async def fetch(self, *a):
        return []

    async def fetchval(self, *a):
        return None

    async def fetchrow(self, query, *a):
        return self.user if "FROM users" in query else None


@pytest.fixture
def pool_me(monkeypatch):
    obj = _PoolMe()

    async def _pool():
        return obj
    monkeypatch.setattr(database, "get_core_pool", _pool)
    monkeypatch.setattr(auth_router, "get_core_pool", _pool)
    return obj


def test_me_lewat_cookie_mengembalikan_csrf_dan_bearer_tidak(pool_me):
    token = _token()
    klien = TestClient(app)
    klien.cookies.set(security.NAMA_COOKIE_SESI, token)
    r = klien.get("/auth/me")
    assert r.status_code == 200, r.text
    assert r.json()["csrf_token"] == security.token_csrf(token)
    r = TestClient(app).get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200 and r.json()["csrf_token"] is None


@pytest.fixture
def login_tiruan(monkeypatch, pool_me):
    async def tidak(*a, **k):
        return False

    async def kosong(*a, **k):
        return None

    async def akun(pool, username):
        return {"id": 31, "username": username, "password_hash": "x", "role": "user", "is_active": True,
                "token_version": 0}

    async def cabang(pool, user_id):
        return ["LCL_01"]

    async def akses(pool, user):
        return {"is_root_admin": False, "is_platform_admin": False, "is_company_admin": False,
                "companies": [], "admin_branches": []}
    from app.services import akun_login_data, user_company_scope
    monkeypatch.setattr(auth_router, "_login_diblokir", tidak)
    monkeypatch.setattr(auth_router, "_reset_login_berhasil", kosong)
    monkeypatch.setattr(auth_router, "verify_password", lambda *a: True)
    monkeypatch.setattr(auth_router, "_muat_akses_admin", akses)
    monkeypatch.setattr(akun_login_data, "ambil_akun_login", akun)
    monkeypatch.setattr(akun_login_data, "cabang_penugasan", cabang)
    monkeypatch.setattr(user_company_scope, "resolve_company_role_scope", kosong)


def test_login_memasang_cookie_httponly_dan_token_csrf(login_tiruan):
    r = TestClient(app).post("/auth/login", json={"username": "u31", "password": "p"})
    assert r.status_code == 200, r.text
    cookie = r.headers["set-cookie"]
    assert cookie.startswith(f"{security.NAMA_COOKIE_SESI}=")
    atribut = cookie.lower()
    assert "httponly" in atribut and "samesite=lax" in atribut and "path=/" in atribut
    assert f"max-age={settings.access_token_expire_minutes * 60}" in atribut
    data = r.json()
    nilai = cookie.split(";", 1)[0].split("=", 1)[1]
    assert nilai == data["access_token"]
    assert data["csrf_token"] == security.token_csrf(nilai)


def test_cookie_secure_mengikuti_konfigurasi(login_tiruan, monkeypatch):
    monkeypatch.setattr(settings, "auth_cookie_secure", True)
    r = TestClient(app).post("/auth/login", json={"username": "u31", "password": "p"})
    assert "secure" in r.headers["set-cookie"].lower()


def test_sesi_cookie_dari_login_dipakai_ulang_dan_logout_menghapusnya(login_tiruan):
    klien = TestClient(app)
    data = klien.post("/auth/login", json={"username": "u31", "password": "p"}).json()
    assert klien.get("/auth/me").json()["csrf_token"] == data["csrf_token"]
    r = klien.post("/auth/logout")
    assert r.status_code == 200
    hapus = r.headers["set-cookie"].lower()
    assert hapus.startswith(f"{security.NAMA_COOKIE_SESI}=") and "max-age=0" in hapus and "httponly" in hapus
    assert security.NAMA_COOKIE_SESI not in klien.cookies
    assert klien.get("/auth/me").status_code == 403
