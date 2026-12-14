"""Penjaga cabang: menonaktifkan/menghapus cabang yang masih dirujuk ditolak.

Dua rujukan yang selama ini lolos:

- `company_admin_assignments.branch_codes` — admin cabang yang wilayahnya
  menunjuk cabang mati kehilangan seluruh wewenangnya tanpa penjelasan.
- `role_kategori.branch_code` — barisnya `ON DELETE CASCADE`, jadi menghapus
  cabang menghapus pemberian kategorinya tanpa jejak.

Penjaganya di `wilayah_admin.pastikan_cabang_tidak_dipakai`, dipanggil dari tiga
jalur: PUT /admin/branches/{code}, PUT /admin/branches/{code}/status, dan
DELETE /admin/branches/{code}. Diuji lewat rute sebenarnya, bukan hanya fungsi
bantuannya, supaya terbukti penjaganya benar-benar terpasang.
"""
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.security import require_platform_admin
from app.main import app
from app.services.wilayah_admin import pastikan_cabang_tidak_dipakai


def _pool(*, admin_rows=None, kategori=0, ada_cabang=True, ada_tenant=False):
    """Pool tiruan: cukup untuk ketiga rute cabang."""
    async def _fetchval(query, *args):
        if "FROM tenants" in query:
            return 1 if ada_tenant else None
        if "FROM branches" in query:
            return 1 if ada_cabang else None
        if "role_kategori" in query:
            return kategori
        return None

    return SimpleNamespace(
        fetchval=AsyncMock(side_effect=_fetchval),
        fetchrow=AsyncMock(return_value={"is_active": True}),
        fetch=AsyncMock(return_value=admin_rows or []),
        execute=AsyncMock(return_value=None),
    )


def _client(pool):
    """TestClient TANPA context manager: lifespan aplikasi membuka pool
    sungguhan, dan conftest melarangnya di unit test."""
    app.dependency_overrides[require_platform_admin] = lambda: {
        "role": "admin", "user_id": 1, "is_platform_admin": True, "companies": []}
    return TestClient(app)


def rute_pool(pool):
    return patch("app.routers.admin.companies.get_core_pool", AsyncMock(return_value=pool))


def audit_pool(pool):
    """Dekorator @audit_admin meminta pool-nya sendiri; tanpa ini pytest
    menembak PostgreSQL sungguhan lewat conftest."""
    return patch("app.services.admin_audit.get_core_pool", AsyncMock(return_value=pool))


# --- fungsi penjaga ----------------------------------------------------------

@pytest.mark.anyio
async def test_cabang_tanpa_rujukan_boleh_dinonaktifkan():
    await pastikan_cabang_tidak_dipakai(_pool(), "LCL_CH_02")


@pytest.mark.anyio
async def test_penugasan_admin_menghalangi():
    pool = _pool(admin_rows=[{"username": "adminOp"}, {"username": "lclch02"}])
    with pytest.raises(Exception) as galat:
        await pastikan_cabang_tidak_dipakai(pool, "LCL_CH_02")
    pesan = galat.value.detail
    assert "dinonaktifkan" in pesan
    assert "adminOp" in pesan and "lclch02" in pesan


@pytest.mark.anyio
async def test_kategori_per_cabang_menghalangi():
    with pytest.raises(Exception) as galat:
        await pastikan_cabang_tidak_dipakai(_pool(kategori=12), "LCL_CH_02")
    assert "12 pemberian kategori" in galat.value.detail


@pytest.mark.anyio
async def test_pesan_menyebut_aksi_yang_benar():
    with pytest.raises(Exception) as galat:
        await pastikan_cabang_tidak_dipakai(_pool(kategori=1), "LCL_CH_02", "dihapus")
    assert "sebelum cabang dihapus" in galat.value.detail


# --- rute yang memakainya ----------------------------------------------------

@pytest.mark.parametrize("jalur,muatan", [
    ("/admin/branches/LCL_CH_02/status", {"is_active": False}),
    ("/admin/branches/LCL_CH_02", {"name": "Chery 02", "address": "", "is_active": False}),
])
def test_rute_menolak_nonaktif_bila_masih_dipakai(jalur, muatan):
    pool = _pool(admin_rows=[{"username": "lclch02"}])
    with ExitStack() as tumpuk:
        tumpuk.enter_context(audit_pool(pool))
        tumpuk.enter_context(rute_pool(pool))
        klien = _client(pool)
        try:
            jawab = klien.put(jalur, json=muatan)
        finally:
            app.dependency_overrides.pop(require_platform_admin, None)
    assert jawab.status_code == 400
    assert "lclch02" in jawab.json()["detail"]
    pool.execute.assert_not_awaited()


def test_rute_mengizinkan_nonaktif_bila_tidak_dipakai():
    pool = _pool()
    with ExitStack() as tumpuk:
        tumpuk.enter_context(audit_pool(pool))
        tumpuk.enter_context(rute_pool(pool))
        klien = _client(pool)
        try:
            jawab = klien.put("/admin/branches/LCL_CH_02/status", json={"is_active": False})
        finally:
            app.dependency_overrides.pop(require_platform_admin, None)
    assert jawab.status_code == 200
    pool.execute.assert_awaited()


def test_rute_mengizinkan_aktif_kembali_tanpa_cek():
    """Mengaktifkan tidak pernah merusak rujukan, jadi tidak perlu dicek."""
    pool = _pool(kategori=5)
    with ExitStack() as tumpuk:
        tumpuk.enter_context(audit_pool(pool))
        tumpuk.enter_context(rute_pool(pool))
        klien = _client(pool)
        try:
            jawab = klien.put("/admin/branches/LCL_CH_02/status", json={"is_active": True})
        finally:
            app.dependency_overrides.pop(require_platform_admin, None)
    assert jawab.status_code == 200


def test_hapus_cabang_ditolak_bila_kategori_masih_ada():
    pool = _pool(kategori=3)
    with ExitStack() as tumpuk:
        tumpuk.enter_context(audit_pool(pool))
        tumpuk.enter_context(rute_pool(pool))
        klien = _client(pool)
        try:
            jawab = klien.delete("/admin/branches/LCL_CH_02")
        finally:
            app.dependency_overrides.pop(require_platform_admin, None)
    assert jawab.status_code == 400
    assert "3 pemberian kategori" in jawab.json()["detail"]
