"""Review 3.9: batas laju chat/login dibagi antar worker lewat Redis, IP proxy tepercaya."""
import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.routers import auth as auth_mod
from app.routers import chat as chat_mod
from app.services import batas_laju


class RedisTiruan:
    """Cukup untuk INCR/EXPIRE dalam pipeline, GET, dan DELETE."""

    def __init__(self):
        self.data = {}

    def pipeline(self, transaction=True):
        induk = self

        class Pipa:
            def __init__(self):
                self.ops = []

            def incr(self, k):
                self.ops.append(("incr", k))

            def expire(self, k, s):
                self.ops.append(("expire", k))

            async def execute(self):
                hasil = []
                for op, k in self.ops:
                    if op == "incr":
                        induk.data[k] = induk.data.get(k, 0) + 1
                        hasil.append(induk.data[k])
                    else:
                        hasil.append(True)
                return hasil
        return Pipa()

    async def get(self, k):
        return self.data.get(k)

    async def delete(self, k):
        self.data.pop(k, None)


@pytest.fixture
def redis_bersama(monkeypatch):
    redis = RedisTiruan()

    async def klien():
        return redis
    monkeypatch.setattr(settings, "rate_limit_backend", "redis")
    monkeypatch.setattr(batas_laju, "_klien", klien)
    chat_mod._chat_calls.clear()
    auth_mod._login_attempts.clear()
    yield redis
    chat_mod._chat_calls.clear()
    auth_mod._login_attempts.clear()


def test_dua_worker_berbagi_batas_chat(redis_bersama):
    async def uji():
        for _ in range(3):
            await chat_mod.cek_rate_limit(7, max_panggilan=3, window_seconds=60)
        chat_mod._chat_calls.clear()  # worker lain: memori prosesnya kosong
        with pytest.raises(HTTPException) as galat:
            await chat_mod.cek_rate_limit(7, max_panggilan=3, window_seconds=60)
        assert galat.value.status_code == 429
        await chat_mod.cek_rate_limit(8, max_panggilan=3, window_seconds=60)  # user lain tidak terdampak
    asyncio.run(uji())


def test_redis_mati_jatuh_ke_memori_tanpa_mematikan_chat(monkeypatch):
    async def mati():
        raise batas_laju.RedisTidakTersedia("ConnectionError")
    monkeypatch.setattr(settings, "rate_limit_backend", "redis")
    monkeypatch.setattr(batas_laju, "_klien", mati)
    chat_mod._chat_calls.clear()

    async def uji():
        await chat_mod.cek_rate_limit(9, max_panggilan=1, window_seconds=60)
        with pytest.raises(HTTPException):
            await chat_mod.cek_rate_limit(9, max_panggilan=1, window_seconds=60)
    asyncio.run(uji())
    chat_mod._chat_calls.clear()


def _request(host, xff=None):
    return SimpleNamespace(client=SimpleNamespace(host=host),
                           headers={"x-forwarded-for": xff} if xff else {})


def test_ip_klien_mengabaikan_xff_tanpa_proxy_tepercaya(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxy_ips", "")
    assert batas_laju.ip_klien(_request("203.0.113.5", "1.2.3.4")) == "203.0.113.5"


def test_ip_klien_dari_proxy_tepercaya_memakai_alamat_tak_tepercaya_paling_kanan(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxy_ips", "10.0.0.0/8")
    # Klien memalsukan entri paling kiri; proxy menambahkan IP asli klien di kanan.
    assert batas_laju.ip_klien(_request("10.0.0.2", "9.9.9.9, 198.51.100.7, 10.0.0.3")) == "198.51.100.7"
    # Koneksi langsung bukan dari proxy: header diabaikan.
    assert batas_laju.ip_klien(_request("198.51.100.8", "9.9.9.9")) == "198.51.100.8"


def test_lockout_tidak_bisa_dipicu_lewat_ip_proxy(redis_bersama, monkeypatch):
    """Penyerang di balik proxy yang sama tidak mengunci pengguna lain lewat IP proxy."""
    monkeypatch.setattr(settings, "trusted_proxy_ips", "10.0.0.1")
    penyerang = batas_laju.ip_klien(_request("10.0.0.1", "198.51.100.66"))
    korban = batas_laju.ip_klien(_request("10.0.0.1", "198.51.100.77"))

    async def uji():
        for i in range(40):
            await auth_mod._catat_login_gagal(f"akun{i}", penyerang)
        assert await auth_mod._login_diblokir("akun_baru", penyerang)  # batas per IP penyerang
        assert not await auth_mod._login_diblokir("akun_baru", korban)
    asyncio.run(uji())


def test_batas_login_per_username_dan_per_username_ip(redis_bersama):
    async def uji():
        for _ in range(5):
            await auth_mod._catat_login_gagal("budi", "198.51.100.1")
        assert await auth_mod._login_diblokir("budi", "198.51.100.1")
        assert not await auth_mod._login_diblokir("budi", "198.51.100.2")
        for i in range(15):
            await auth_mod._catat_login_gagal("budi", f"198.51.100.{10 + i}")
        assert await auth_mod._login_diblokir("budi", "198.51.100.200")  # 20 gagal lintas IP
        await auth_mod._reset_login_berhasil("budi", "198.51.100.1")
        assert await auth_mod._login_diblokir("budi", "198.51.100.1")  # batas per username tetap
    asyncio.run(uji())
