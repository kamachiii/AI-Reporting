"""Test tenant_pool (F2.4) — LRU, reuse, close_all, tanpa DB nyata.

Connector di-inject (fake) sehingga create_pool tidak pernah menyentuh
jaringan. pytest-asyncio tidak tersedia — asyncio.run.
"""
import asyncio

import pytest

try:
    from app.core.config import settings
    from app.core.security import encrypt_credential
    from app.services.tenant_pool import TenantPoolError, TenantPoolManager
    HAS_POOL = True
except ImportError:
    HAS_POOL = False


def _run(coro):
    return asyncio.run(coro)


class FakePoolObj:
    def __init__(self, label):
        self.label = label
        self.closed = False

    async def close(self):
        self.closed = True


class FakeConnector:
    """Mencatat kwargs pemanggilan & menghitung pool yang dibuat."""

    def __init__(self):
        self.panggilan = []
        self.pools = []

    async def __call__(self, **kwargs):
        self.panggilan.append(kwargs)
        pool = FakePoolObj(f"pool-{len(self.pools) + 1}")
        self.pools.append(pool)
        return pool


def _row(cid, password=None, **extra):
    # default: password Fernet-valid seperti hasil encrypt_credential onboarding
    if password is None:
        password = encrypt_credential("rahasia-plain")
    row = {
        "id": cid, "db_host": f"host-{cid}", "db_port": 5432,
        "db_name": f"db-{cid}", "db_username": "u_ro",
        "db_password": password, "is_active": True,
    }
    row.update(extra)
    return row


@pytest.mark.skipif(not HAS_POOL, reason="tenant_pool belum ada")
class TestTenantPoolManager:
    def test_pool_dibuat_dengan_kredensial_terdekripsi(self):
        connector = FakeConnector()
        mgr = TenantPoolManager(connector=connector)
        row = _row(1, password=encrypt_credential("password-asli"))
        pool = _run(mgr.get_pool(row))
        assert pool is connector.pools[0]
        kwargs = connector.panggilan[0]
        assert kwargs["password"] == "password-asli"  # Fernet didekripsi
        assert kwargs["database"] == "db-1"
        assert kwargs["host"] == "host-1"
        assert kwargs["max_size"] == settings.tenant_pool_max_size  # default pool

    def test_reuse_pool_per_id(self):
        connector = FakeConnector()
        mgr = TenantPoolManager(connector=connector)
        _run(mgr.get_pool(_row(1)))
        pool2 = _run(mgr.get_pool(_row(1)))
        assert len(connector.panggilan) == 1  # connector hanya sekali
        assert pool2 is connector.pools[0]
        assert mgr.jumlah_pool == 1

    def test_lru_evict_maks_pool(self):
        connector = FakeConnector()
        mgr = TenantPoolManager(connector=connector, max_pools=2)
        _run(mgr.get_pool(_row(1)))
        _run(mgr.get_pool(_row(2)))
        _run(mgr.get_pool(_row(1)))  # id 1 naik ke depan (LRU)
        _run(mgr.get_pool(_row(3)))  # evict id 2 (paling lama tak dipakai)
        assert connector.pools[1].closed is True   # id 2 tertutup
        assert connector.pools[0].closed is False  # id 1 masih hidup
        assert connector.pools[2].closed is False
        assert mgr.jumlah_pool == 2

    def test_close_all_menutup_semua(self):
        connector = FakeConnector()
        mgr = TenantPoolManager(connector=connector)
        _run(mgr.get_pool(_row(1)))
        _run(mgr.get_pool(_row(2)))
        _run(mgr.close_all())
        assert all(p.closed for p in connector.pools)
        assert mgr.jumlah_pool == 0

    def test_idle_timeout_sweep(self):
        import time
        connector = FakeConnector()
        mgr = TenantPoolManager(connector=connector, idle_timeout_seconds=10.0)
        _run(mgr.get_pool(_row(1)))
        # paksa pool id-1 "idle" lebih lama dari timeout
        mgr._pools[1]["terakhir"] = time.monotonic() - 20.0
        _run(mgr.get_pool(_row(2)))
        assert connector.pools[0].closed is True
        assert mgr.jumlah_pool == 1

    def test_is_active_false_ditolak(self):
        mgr = TenantPoolManager(connector=FakeConnector())
        with pytest.raises(TenantPoolError) as exc:
            _run(mgr.get_pool(_row(1, is_active=False)))
        assert "tidak aktif" in str(exc.value)

    def test_password_tidak_bisa_didekripsi(self):
        mgr = TenantPoolManager(connector=FakeConnector())
        with pytest.raises(TenantPoolError) as exc:
            _run(mgr.get_pool(_row(1, password="bukan-fernet")))
        assert "FERNET_KEY" in str(exc.value)

    def test_row_tanpa_id_ditolak(self):
        mgr = TenantPoolManager(connector=FakeConnector())
        with pytest.raises(TenantPoolError):
            _run(mgr.get_pool({"db_host": "x"}))

    def test_connector_gagal_propagasi_jelas(self):
        async def connector_gagal(**kwargs):
            raise RuntimeError("db down")
        mgr = TenantPoolManager(connector=connector_gagal)
        with pytest.raises(TenantPoolError) as exc:
            _run(mgr.get_pool(_row(1)))
        assert "gagal membuat pool" in str(exc.value)


class PoolMacet(FakePoolObj):
    """close() menunggu selamanya, seperti pool dengan koneksi yang tidak pernah dikembalikan."""

    def __init__(self, label):
        super().__init__(label)
        self.mulai_tutup = asyncio.Event()

    async def close(self):
        self.mulai_tutup.set()
        await asyncio.Event().wait()


@pytest.mark.skipif(not HAS_POOL, reason="tenant_pool belum ada")
class TestLockGlobalTidakMemblokir:
    """Review 3.8: koneksi bocor atau sumber lambat di satu tenant tidak memblokir tenant lain."""

    def test_pool_lama_yang_macet_ditutup_tidak_memblokir_tenant_lain(self):
        async def uji():
            macet = PoolMacet("macet")
            biasa = []

            async def connector(**kw):
                if kw["database"] == "db-1" and not biasa:
                    biasa.append(macet)
                    return macet
                pool = FakePoolObj(kw["database"])
                biasa.append(pool)
                return pool
            mgr = TenantPoolManager(connector=connector, batas_tunggu_tutup_detik=0.05)
            await mgr.get_pool(_row(1))
            pool2 = await mgr.get_pool(_row(2))
            # Rotasi kredensial tenant 1: pool lama harus ditutup, tetapi close()-nya macet.
            rotasi = asyncio.create_task(mgr.get_pool(_row(1, db_username="u_baru")))
            await asyncio.wait_for(macet.mulai_tutup.wait(), 1)
            assert await asyncio.wait_for(mgr.get_pool(_row(2)), 0.5) is pool2
            baru = await asyncio.wait_for(rotasi, 1)  # pemicu berhenti menunggu, penutupan lanjut di latar
            assert baru is not macet and mgr.jumlah_pool == 2
            await asyncio.wait_for(mgr.close_all(), 1)  # shutdown tidak menggantung
        _run(uji())

    def test_sumber_lambat_dibuat_tidak_memblokir_cache_hit_tenant_lain(self):
        async def uji():
            lepas = asyncio.Event()
            dibuat = []

            async def connector(**kw):
                if kw["database"] == "db-1":
                    await lepas.wait()
                dibuat.append(kw["database"])
                return FakePoolObj(kw["database"])
            mgr = TenantPoolManager(connector=connector)
            pool2 = await mgr.get_pool(_row(2))
            lambat = [asyncio.create_task(mgr.get_pool(_row(1))) for _ in range(3)]
            await asyncio.sleep(0)
            assert await asyncio.wait_for(mgr.get_pool(_row(2)), 0.5) is pool2
            lepas.set()
            hasil = await asyncio.gather(*lambat)
            assert len({id(p) for p in hasil}) == 1 and dibuat.count("db-1") == 1  # dibuat sekali
        _run(uji())
