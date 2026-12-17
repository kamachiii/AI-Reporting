"""Review 1.12: kunci API / password tersimpan hanya dipakai untuk tujuan yang sama dengan saat disimpan.

Tanpa aturan ini, sesi admin yang dicuri bisa mengirim kredensial tersimpan ke host penyerang (dan endpoint uji
menjadi jalan SSRF). Mengganti base_url, tipe API, host, port, atau engine mewajibkan kredensial diisi ulang.
"""
import asyncio
from contextlib import asynccontextmanager

import pytest

from app.services.galat_domain import GalatDomain
from fastapi import HTTPException

from app.routers.admin import ai_configs, db_connections


class PoolAI:
    def __init__(self, base_url="https://router.contoh/v1", api_type="openai"):
        self.row = {"api_key": "terenkripsi", "base_url": base_url, "api_type": api_type}

    async def fetchrow(self, sql, *args):
        return self.row


def test_kunci_tersimpan_dipakai_untuk_tujuan_sama(monkeypatch):
    monkeypatch.setattr(ai_configs, "decrypt_credential", lambda v: "kunci-asli")
    hasil = asyncio.run(ai_configs._kunci_tersimpan(PoolAI(), 1, "https://router.contoh/v1/", "openai"))
    assert hasil == "kunci-asli"  # garis miring akhir tidak dianggap tujuan baru


@pytest.mark.parametrize("base_url,api_type", [("https://penyerang.contoh/v1", "openai"),
                                               ("http://10.0.0.5/v1", "openai"),
                                               ("https://router.contoh/v1", "anthropic")])
def test_kunci_tersimpan_ditolak_untuk_tujuan_baru(monkeypatch, base_url, api_type):
    monkeypatch.setattr(ai_configs, "decrypt_credential", lambda v: pytest.fail("kunci tidak boleh didekripsi"))
    with pytest.raises(HTTPException) as galat:
        asyncio.run(ai_configs._kunci_tersimpan(PoolAI(), 1, base_url, api_type))
    assert galat.value.status_code == 400


class _Koneksi:
    def __init__(self, lama):
        self.lama, self.update = lama, None

    async def fetchrow(self, sql, *args):
        return self.lama

    async def execute(self, sql, *args):
        self.update = args

    @asynccontextmanager
    async def transaction(self):
        yield


class PoolDB:
    def __init__(self, lama):
        self.koneksi = _Koneksi(lama)

    @asynccontextmanager
    async def acquire(self):
        yield self.koneksi

    async def fetchrow(self, sql, *args):
        return self.koneksi.lama

    async def fetchval(self, sql, *args):
        return None


LAMA = {"id": 3, "name": "TST", "db_host": "10.1.1.1", "db_port": 5432, "db_name": "dms", "db_username": "ro",
        "db_password": "enkripsi-lama", "db_engine": "postgresql", "db_schemas": ["public"],
        "connection_options": {}}


def _ubah(monkeypatch, pool, **ubah):
    from unittest.mock import AsyncMock
    monkeypatch.setattr(db_connections, "get_core_pool", AsyncMock(return_value=pool))
    from app.services import source_probe
    monkeypatch.setattr(source_probe, "periksa_akun_calon", AsyncMock(return_value={"status": "disconnected"}))
    data = {"name": "TST", "db_host": "10.1.1.1", "db_port": 5432, "db_name": "dms", "db_username": "ro",
            "db_password": "", **ubah}
    payload = db_connections.DbConnectionCreate(**data)
    return asyncio.run(db_connections.update_db_connection(3, payload, user={"user_id": 1, "role": "admin"}))


def test_host_baru_tanpa_password_ditolak(monkeypatch, mock_admin_audit_pool):
    pool = PoolDB(dict(LAMA))
    with pytest.raises(GalatDomain) as galat:
        _ubah(monkeypatch, pool, db_host="penyerang.contoh")
    assert galat.value.status_code == 400 and pool.koneksi.update is None


def test_ubah_nama_saja_mempertahankan_password(monkeypatch, mock_admin_audit_pool):
    pool = PoolDB(dict(LAMA))
    _ubah(monkeypatch, pool, name="TST baru")
    assert "enkripsi-lama" in pool.koneksi.update


def test_host_baru_dengan_password_baru_diterima(monkeypatch, mock_admin_audit_pool):
    monkeypatch.setattr(db_connections, "encrypt_credential", lambda v: "enkripsi-baru")
    pool = PoolDB(dict(LAMA))
    _ubah(monkeypatch, pool, db_host="10.2.2.2", db_password="rahasia-baru")
    assert "enkripsi-baru" in pool.koneksi.update
