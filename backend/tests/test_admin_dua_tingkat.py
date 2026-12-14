"""Admin dua tingkat (migrasi 033): guard platform/perusahaan + router baru."""
import asyncio
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient

from app.core import database
from app.core.config import settings
from app.core.security import require_company_admin, require_platform_admin
from app.main import app
from app.routers.admin import delegasi as delegasi_router
from app.routers.admin import kategori as kategori_router
from app.routers.admin import perusahaan as perusahaan_router


def _token(user_id: int = 1, role: str = "user") -> str:
    return jwt.encode(
        {"sub": "uji", "user_id": user_id, "role": role,
         "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        settings.secret_key, algorithm=settings.algorithm)


def _creds(token: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


class PoolGuard:
    """Pool tiruan untuk guard admin.

    Sejak aturan tingkat disatukan di `app/services/akses_admin.py`, guard
    membaca tiga hal: baris akun (`fetchrow`), daftar penugasan perusahaan
    (`fetch`), dan keberadaan baris platform admin (`fetchval`).
    """

    def __init__(self, row):
        self.row = row

    async def fetchrow(self, query, *args):
        if "FROM users" in query:
            # Baris akun: guard butuh id/role/is_active.
            return {"id": 9, "role": (self.row or {}).get("role", "user"),
                    "is_active": True, "username": "uji"}
        return self.row

    async def fetch(self, query, *args):
        companies = (self.row or {}).get("companies") or []
        return [{"company_code": kode, "branch_codes": []} for kode in companies]

    async def fetchval(self, query, *args):
        if "platform_admins" in query:
            return 1 if (self.row or {}).get("platform_admin") else None
        return None


@pytest.fixture
def pool_guard(monkeypatch):
    def pasang(row):
        pool = PoolGuard(row)

        async def _pool():
            return pool
        monkeypatch.setattr(database, "get_core_pool", _pool)
        return pool
    return pasang


def test_guard_platform_menerima_delegasi(pool_guard):
    pool_guard({"role": "user", "is_active": True, "platform_admin": True,
                "companies": []})
    hasil = asyncio.run(require_platform_admin(_creds(_token(7))))
    assert hasil["is_platform_admin"] is True
    assert hasil["is_root_admin"] is False


def test_guard_platform_menolak_user_biasa(pool_guard):
    pool_guard({"role": "user", "is_active": True, "platform_admin": False,
                "companies": ["LCL"]})
    with pytest.raises(HTTPException) as e:
        asyncio.run(require_platform_admin(_creds(_token(7))))
    assert e.value.status_code == 403


def test_guard_platform_root_dari_role_admin(pool_guard):
    pool_guard({"role": "admin", "is_active": True, "platform_admin": False,
                "companies": []})
    hasil = asyncio.run(require_platform_admin(_creds(_token(1, "admin"))))
    assert hasil["is_root_admin"] is True


def test_guard_perusahaan_membatasi_daftar(pool_guard):
    pool_guard({"role": "user", "is_active": True, "platform_admin": False,
                "companies": ["LCL"]})
    hasil = asyncio.run(require_company_admin(_creds(_token(9))))
    assert hasil["companies"] == ["LCL"]
    assert hasil["is_company_admin"] is True
    assert hasil["is_platform_admin"] is False
    # Wilayah kosong = seluruh cabang perusahaan itu, bukan tanpa cabang.
    assert hasil["admin_branches"] == []


def test_guard_perusahaan_tolak_tanpa_penugasan(pool_guard):
    pool_guard({"role": "user", "is_active": True, "platform_admin": False,
                "companies": None})
    with pytest.raises(HTTPException) as e:
        asyncio.run(require_company_admin(_creds(_token(9))))
    assert e.value.status_code == 403


def _jalur_log_aktivitas(monkeypatch, pool_guard, row):
    """Guard asli (bukan override) di depan rute Log Aktivitas, dengan pool inti palsu."""
    from unittest.mock import AsyncMock, MagicMock
    pool_guard(row)
    data = MagicMock(fetchval=AsyncMock(return_value=0), fetch=AsyncMock(return_value=[]),
                     fetchrow=AsyncMock(return_value=None))
    monkeypatch.setattr("app.routers.admin.audit_logs.get_core_pool", AsyncMock(return_value=data))
    app.dependency_overrides.clear()
    return TestClient(app), {"Authorization": f"Bearer {_token(7)}"}


@pytest.mark.parametrize("path", ["/admin/audit-logs", "/admin/audit-logs/options"])
def test_log_aktivitas_terbuka_untuk_admin_sistem_delegasi(monkeypatch, pool_guard, path):
    # Tab Log Aktivitas tampil untuk semua admin sistem (bolehTab), jadi API-nya tidak boleh
    # menuntut role 'admin' saja: admin sistem hasil delegasi platform_admins ikut berhak.
    client, header = _jalur_log_aktivitas(monkeypatch, pool_guard, {
        "role": "user", "is_active": True, "platform_admin": True, "companies": []})
    assert client.get(path, headers=header).status_code == 200


@pytest.mark.parametrize("path", ["/admin/audit-logs", "/admin/audit-logs/options", "/admin/audit-logs/1"])
def test_log_aktivitas_tertutup_untuk_admin_perusahaan(monkeypatch, pool_guard, path):
    client, header = _jalur_log_aktivitas(monkeypatch, pool_guard, {
        "role": "user", "is_active": True, "platform_admin": False, "companies": ["LCL"]})
    assert client.get(path, headers=header).status_code == 403


def test_guard_tolak_token_palsu(pool_guard):
    pool_guard({"role": "admin", "is_active": True, "platform_admin": True,
                "companies": []})
    with pytest.raises(HTTPException) as e:
        asyncio.run(require_platform_admin(_creds("bukan-token")))
    assert e.value.status_code == 401


class PoolRouter:
    """Pool palsu berpola: cocokkan fragmen query -> hasil."""

    def __init__(self):
        self.fetch_map = []
        self.fetchrow_map = []
        self.fetchval_map = []
        self.executed = []

    def on_fetch(self, frag, hasil):
        self.fetch_map.append((frag, hasil))

    def on_fetchrow(self, frag, hasil):
        self.fetchrow_map.append((frag, hasil))

    def on_fetchval(self, frag, hasil):
        self.fetchval_map.append((frag, hasil))

    async def fetch(self, query, *args):
        for frag, hasil in sorted(self.fetch_map, key=lambda x: -len(x[0])):
            if frag in query:
                return hasil(*args) if callable(hasil) else hasil
        return []

    async def fetchrow(self, query, *args):
        for frag, hasil in sorted(self.fetchrow_map, key=lambda x: -len(x[0])):
            if frag in query:
                return hasil(*args) if callable(hasil) else hasil
        return None

    async def fetchval(self, query, *args):
        for frag, hasil in sorted(self.fetchval_map, key=lambda x: -len(x[0])):
            if frag in query:
                return hasil(*args) if callable(hasil) else hasil
        return None

    async def execute(self, query, *args):
        self.executed.append((query, args))
        return "OK"

    # Endpoint delegasi memakai satu koneksi bertransaksi (review 1.16): pool palsu ini berperan juga sebagai
    # koneksi dan transaksinya.
    def acquire(self):
        return self

    def transaction(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


@pytest.fixture
def client_kategori(monkeypatch):
    pool = PoolRouter()
    async def _pool():
        return pool
    monkeypatch.setattr(kategori_router, "get_core_pool", _pool)
    app.dependency_overrides[require_platform_admin] = lambda: {
        "user_id": 1, "role": "admin", "is_root_admin": True,
        "is_platform_admin": True, "companies": []}
    client = TestClient(app)
    yield client, pool
    app.dependency_overrides.clear()


def test_kategori_pohon_dengan_jumlah(client_kategori):
    client, pool = client_kategori
    pool.on_fetch("FROM kategori", [
        {"id": 1, "kode": "unit", "nama": "Unit", "deskripsi": "",
         "parent_id": None, "urutan": 0, "is_active": True},
        {"id": 2, "kode": "unit/spk", "nama": "SPK", "deskripsi": "",
         "parent_id": 1, "urutan": 0, "is_active": True},
    ])
    pool.on_fetch("FROM kategori_objek", [{"kategori_id": 2, "jumlah": 5}])
    resp = client.get("/admin/kategori")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 2
    akar = data["items"][0]
    assert akar["children"][0]["objek_jumlah"] == 5


def test_kategori_hapus_tidak_ada_404(client_kategori):
    client, pool = client_kategori
    pool.on_fetchrow("FROM kategori WHERE id = $1", None)
    resp = client.delete("/admin/kategori/999")
    assert resp.status_code == 404


def test_kategori_tolak_tanpa_token():
    app.dependency_overrides.clear()
    client = TestClient(app)
    resp = client.get("/admin/kategori")
    assert resp.status_code in (401, 403)


@pytest.fixture
def client_delegasi(monkeypatch):
    pool = PoolRouter()
    async def _pool():
        return pool
    monkeypatch.setattr(delegasi_router, "get_core_pool", _pool)
    app.dependency_overrides[require_platform_admin] = lambda: {
        "user_id": 1, "role": "admin", "is_root_admin": True,
        "is_platform_admin": True, "companies": []}
    client = TestClient(app)
    yield client, pool
    app.dependency_overrides.clear()


def test_platform_admin_hanya_root(client_delegasi):
    client, _ = client_delegasi
    app.dependency_overrides[require_platform_admin] = lambda: {
        "user_id": 3, "role": "user", "is_root_admin": False,
        "is_platform_admin": True, "companies": []}
    try:
        resp = client.post("/admin/platform-admins", json={"user_id": 5})
        assert resp.status_code == 403
    finally:
        app.dependency_overrides[require_platform_admin] = lambda: {
            "user_id": 1, "role": "admin", "is_root_admin": True,
            "is_platform_admin": True, "companies": []}


def test_platform_admin_angkat_ok(client_delegasi):
    client, pool = client_delegasi
    pool.on_fetchrow("FROM users", {"id": 5, "username": "budi",
                                    "is_active": True})
    resp = client.post("/admin/platform-admins", json={"user_id": 5})
    assert resp.status_code == 201
    assert resp.json()["username"] == "budi"
    assert any("INSERT INTO platform_admins" in q for q, _ in pool.executed)


def test_company_admin_validasi_perusahaan(client_delegasi):
    client, pool = client_delegasi
    pool.on_fetchrow("FROM users", {"id": 5, "username": "budi",
                                    "is_active": True})
    pool.on_fetchval("FROM companies", None)
    resp = client.post("/admin/company-admins",
                       json={"user_id": 5, "company_code": "TIDAK_ADA"})
    assert resp.status_code == 404


@pytest.fixture
def client_perusahaan(monkeypatch):
    pool = PoolRouter()
    async def _pool():
        return pool
    monkeypatch.setattr(perusahaan_router, "get_core_pool", _pool)
    app.dependency_overrides[require_company_admin] = lambda: {
        "user_id": 9, "role": "user", "is_root_admin": False,
        "is_platform_admin": False, "companies": ["LCL"]}
    client = TestClient(app)
    yield client, pool
    app.dependency_overrides.clear()


def test_perusahaan_tolak_scope_lain(client_perusahaan):
    client, _ = client_perusahaan
    resp = client.put("/admin/perusahaan/roles/sales/kategori", json={
        "company_code": "JKT", "kategori_ids": [1]})
    assert resp.status_code == 403


def test_perusahaan_katalog_tanpa_objek(client_perusahaan):
    client, pool = client_perusahaan
    pool.on_fetch("FROM kategori", [
        {"id": 1, "kode": "unit", "nama": "Unit", "deskripsi": "",
         "parent_id": None, "urutan": 0, "is_active": True}])
    resp = client.get("/admin/perusahaan/katalog-kategori")
    assert resp.status_code == 200
    node = resp.json()["items"][0]
    assert "objek" not in node and "objek_jumlah" not in node
    assert node["nama"] == "Unit"


def test_pratinjau_aktivasi_meneruskan_cabang(client_kategori, monkeypatch):
    """Cabang yang dipilih harus dipakai saat menghitung dampak aktivasi."""
    client, pool = client_kategori
    pool.on_fetchval("FROM branches", 1)
    terekam = {}

    async def skema_palsu(pool_, db_connection_id):
        return {"untt_penjualan": ["id"]}

    async def pratinjau_palsu(pool_, **kwargs):
        terekam.update(kwargs)
        return {"items": [], "ringkas": {}, "cabang": []}

    monkeypatch.setattr(kategori_router.svc, "skema_tabel_sumber", skema_palsu)
    monkeypatch.setattr(kategori_router.svc, "pratinjau_aktivasi", pratinjau_palsu)
    resp = client.get(
        "/admin/kategori/sumber/17/pratinjau-aktivasi?branch_code=TST_01")
    assert resp.status_code == 200
    assert terekam["branch_code"] == "TST_01"


def test_pratinjau_aktivasi_cabang_tidak_dikenal_404(client_kategori):
    client, pool = client_kategori
    pool.on_fetchval("FROM branches", None)
    resp = client.get(
        "/admin/kategori/sumber/17/pratinjau-aktivasi?branch_code=XXX")
    assert resp.status_code == 404


def test_katalog_kategori_satu_pohon_tanpa_lapisan(client_kategori, monkeypatch):
    """Katalog admin perusahaan tidak lagi menandai kolom sensitif sebagai lapisan.

    Kolom kini ikut kategori tabelnya, jadi tidak ada penanda "topik vs kolom"
    yang perlu dibaca UI.
    """
    pool = PoolRouter()

    async def _pool():
        return pool

    monkeypatch.setattr(perusahaan_router, "get_core_pool", _pool)
    app.dependency_overrides[require_company_admin] = lambda: {
        "user_id": 1, "role": "admin", "is_company_admin": True,
        "companies": ["CMP_01"]}
    pool.on_fetch("FROM kategori", [
        {"id": 1, "kode": "unit", "nama": "Unit", "deskripsi": "",
         "parent_id": None, "urutan": 0, "is_active": True},
        {"id": 2, "kode": "unit/kredit", "nama": "Kredit", "deskripsi": "",
         "parent_id": 1, "urutan": 1, "is_active": True},
    ])
    try:
        resp = TestClient(app).get("/admin/perusahaan/katalog-kategori")
    finally:
        app.dependency_overrides.clear()
    assert resp.status_code == 200
    assert all("lapisan" not in n for n in resp.json()["items"])


def test_angkat_platform_admin_mengunci_baris_user(client_delegasi):
    client, pool = client_delegasi
    kueri = []
    pool.on_fetchrow("FROM users", lambda *a: kueri.append(a) or {"id": 5, "username": "budi",
                                                                  "role": "user", "is_active": True})
    assert client.post("/admin/platform-admins", json={"user_id": 5}).status_code == 201
    from app.routers.admin import delegasi
    assert delegasi._SQL_KUNCI_TARGET.endswith("FOR UPDATE")


@pytest.mark.parametrize("role,platform", [("admin", None), ("user", 1)])
def test_admin_sistem_tidak_boleh_diangkat_admin_perusahaan(client_delegasi, monkeypatch, role, platform):
    client, pool = client_delegasi
    pool.on_fetchrow("FROM users", {"id": 5, "username": "budi", "role": role, "is_active": True})
    pool.on_fetchval("FROM companies", 1)
    pool.on_fetchval("FROM platform_admins", platform)

    async def _wilayah(*a):
        return []
    import app.services.wilayah_admin as wa
    monkeypatch.setattr(wa, "validasi_cabang_perusahaan", _wilayah)
    resp = client.post("/admin/company-admins", json={"user_id": 5, "company_code": "TST"})
    assert resp.status_code == 400 and "admin sistem" in resp.json()["detail"]
    assert not any("INSERT INTO company_admin_assignments" in q for q, _ in pool.executed)


def test_pengguna_biasa_boleh_diangkat_admin_perusahaan(client_delegasi, monkeypatch):
    client, pool = client_delegasi
    pool.on_fetchrow("FROM users", {"id": 5, "username": "budi", "role": "user", "is_active": True})
    pool.on_fetchval("FROM companies", 1)
    pool.on_fetchval("FROM platform_admins", None)

    async def _wilayah(*a):
        return []
    import app.services.wilayah_admin as wa
    monkeypatch.setattr(wa, "validasi_cabang_perusahaan", _wilayah)
    resp = client.post("/admin/company-admins", json={"user_id": 5, "company_code": "TST"})
    assert resp.status_code == 201
    assert any("INSERT INTO company_admin_assignments" in q for q, _ in pool.executed)


def test_angkat_platform_admin_gagal_bila_audit_gagal(client_delegasi):
    # Review 2.5: aksi istimewa dan auditnya satu transaksi. Audit gagal = pengangkatan tidak berlaku.
    client, pool = client_delegasi
    pool.on_fetchrow("FROM users", {"id": 5, "username": "budi", "role": "user", "is_active": True})

    def gagal(*a):
        raise RuntimeError("audit_logs penuh")
    pool.on_fetchval("INSERT INTO audit_logs", gagal)
    # Review 3.15: galat diteruskan ke middleware galat terpusat -> 500 seragam tanpa isi galat.
    resp = client.post("/admin/platform-admins", json={"user_id": 5})
    assert resp.status_code == 500
    assert resp.json() == {"detail": "Internal server error"}


class _PoolRole:
    """Pool inti palsu: role akun target dibaca lewat fetchval."""

    def __init__(self, role):
        self.role = role

    async def fetchval(self, query, *args):
        return self.role


@pytest.mark.parametrize("aktor,target,role_baru,lolos", [
    ({"is_root_admin": False}, "user", "admin", False),   # delegasi tidak boleh mengangkat root
    ({"is_root_admin": False}, "admin", None, False),     # atau menyentuh akun root
    ({"is_root_admin": False}, "admin", "user", False),   # termasuk menurunkannya
    ({"is_root_admin": False}, "user", "user", True),
    ({"is_root_admin": False}, "user", None, True),
    ({"is_root_admin": True}, "admin", "admin", True),    # root bebas
])
def test_akun_root_hanya_dikelola_root(aktor, target, role_baru, lolos):
    from app.services import pengguna_admin as svc
    jalan = svc.pastikan_boleh_menyentuh_root(_PoolRole(target), aktor, target_id=5, role_baru=role_baru)
    if lolos:
        asyncio.run(jalan)
    else:
        with pytest.raises(HTTPException) as e:
            asyncio.run(jalan)
        assert e.value.status_code == 403


def test_endpoint_pengguna_menolak_delegasi_menyentuh_root(monkeypatch):
    from unittest.mock import AsyncMock, MagicMock
    from app.routers.admin import users as users_router
    pool = _PoolRole("admin")
    monkeypatch.setattr(users_router, "get_core_pool", AsyncMock(return_value=pool))
    monkeypatch.setattr("app.services.admin_audit.get_core_pool",
                        AsyncMock(return_value=MagicMock(execute=AsyncMock())))
    app.dependency_overrides[require_platform_admin] = lambda: {
        "user_id": 3, "role": "user", "is_root_admin": False, "is_platform_admin": True, "companies": []}
    try:
        client = TestClient(app, raise_server_exceptions=False)
        assert client.put("/admin/users/5", json={"email": "a@b.co"}).status_code == 403
        assert client.put("/admin/users/5/status", json={"is_active": False}).status_code == 403
        assert client.delete("/admin/users/5").status_code == 403
        baru = {"username": "akunbaru", "password": "Sandi-Panjang-123", "role": "admin"}
        assert client.post("/admin/users", json=baru).status_code == 403
    finally:
        app.dependency_overrides.clear()
