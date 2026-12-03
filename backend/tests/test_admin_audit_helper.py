"""Review 2.5: satu helper audit admin. catat_admin best-effort, catat_admin_wajib menaikkan galat."""
import inspect
from pathlib import Path

import pytest

from app.services import admin_audit


class _PoolGagal:
    async def execute(self, *a):
        raise RuntimeError("db mati")

    async def fetchval(self, *a):
        raise RuntimeError("db mati")


@pytest.mark.anyio
async def test_catat_admin_tidak_menggagalkan_operasi():
    await admin_audit.catat_admin(_PoolGagal(), {"user_id": 1}, "uji", "x")


@pytest.mark.anyio
async def test_catat_admin_wajib_menaikkan_galat():
    with pytest.raises(RuntimeError):
        await admin_audit.catat_admin_wajib(_PoolGagal(), {"user_id": 1}, "uji", "x")


def test_tidak_ada_salinan_helper_audit_di_router_admin():
    akar = Path(__file__).resolve().parents[1] / "app" / "routers" / "admin"
    salinan = [b.name for b in akar.glob("*.py")
               if "async def _audit(pool, user, aksi: str, target: str" in b.read_text(encoding="utf-8")]
    assert salinan == []


def test_aksi_istimewa_memakai_audit_wajib():
    # Review 4.3: transaksi delegasi dan hapus permanen tenant (dan audit wajibnya) pindah ke service.
    from app.services import delegasi_admin as delegasi
    from app.services import tenant_admin_data
    for fungsi in (delegasi.angkat_platform_admin, delegasi.cabut_platform_admin,
                   delegasi.angkat_company_admin, delegasi.cabut_company_admin, tenant_admin_data.hapus_permanen):
        assert "catat_admin_wajib(conn" in inspect.getsource(inspect.unwrap(fungsi)), fungsi.__name__
