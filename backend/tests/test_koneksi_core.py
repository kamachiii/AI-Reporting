"""Review 2.3: koneksi core memakai argumen kata kunci (password ber-@/%/: aman) dan punya batas waktu."""
import asyncio
from pathlib import Path

import pytest

from app.core import database
from app.core.config import settings


def test_password_karakter_khusus_diteruskan_apa_adanya(monkeypatch):
    monkeypatch.setattr(settings, "core_db_password", "p@ss:w/rd%40")
    opsi = database.opsi_koneksi_core()
    assert opsi["password"] == "p@ss:w/rd%40"
    assert opsi["timeout"] == settings.core_db_connect_timeout > 0
    assert opsi["command_timeout"] == settings.core_db_command_timeout > 0


@pytest.mark.anyio
async def test_pool_dibuat_dengan_opsi_kata_kunci(monkeypatch):
    diterima = {}

    async def create_pool(*args, **kw):
        diterima.update(kw, args=args)
        return object()
    monkeypatch.setattr(database.asyncpg, "create_pool", create_pool)
    monkeypatch.setattr(database, "core_pool", None)
    await database.get_core_pool()
    assert diterima["args"] == () and "command_timeout" in diterima and "password" in diterima
    monkeypatch.setattr(database, "core_pool", None)


def test_tidak_ada_dsn_fstring_tersisa():
    akar = Path(__file__).resolve().parents[1]
    for berkas in [akar / "init_db.py", *akar.glob("app/**/*.py"), *akar.glob("scripts/*.py")]:
        assert 'f"postgresql://{' not in berkas.read_text(encoding="utf-8"), berkas.name


@pytest.mark.integration
def test_command_timeout_memotong_kueri_macet():
    import asyncpg

    async def uji():
        if settings.core_db_host not in {"localhost", "127.0.0.1"}:
            pytest.skip("Hanya core lokal/CI.")
        opsi = {**database.opsi_koneksi_core(), "command_timeout": 1}
        try:
            conn = await asyncpg.connect(**opsi)
        except Exception:
            pytest.skip("Core PostgreSQL tidak aktif.")
        try:
            with pytest.raises(asyncio.TimeoutError):
                await conn.execute("SELECT pg_sleep(3)")
        finally:
            conn.terminate()
    asyncio.run(uji())
