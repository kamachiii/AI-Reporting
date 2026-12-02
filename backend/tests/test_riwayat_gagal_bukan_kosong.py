"""Review 1.10: galat database saat memuat riwayat dilaporkan, bukan diganti riwayat kosong.

Riwayat kosong membuat pertanyaan lanjutan ("bagaimana kalau cabang B") kehilangan cakupan warisan dan dijawab sebagai
topik baru. Yang tetap ditoleransi hanya isi pesan lama yang tidak bisa dibaca sebagai JSON.
"""
import asyncio

import pytest

from app.services import vanna_engine


class PoolRusak:
    async def fetch(self, *a, **k):
        raise ConnectionError("core DB putus")

    async def fetchrow(self, *a, **k):
        raise ConnectionError("core DB putus")


class PoolPesanLama:
    async def fetch(self, *a, **k):
        return [{"role": "assistant", "content": "teks biasa, bukan JSON"},
                {"role": "user", "content": "berapa omzet 2025?"}]


def test_galat_database_riwayat_tidak_ditelan():
    with pytest.raises(ConnectionError):
        asyncio.run(vanna_engine.ambil_riwayat_percakapan_terakhir(PoolRusak(), 7))


def test_galat_database_bukti_putaran_tidak_ditelan():
    with pytest.raises(ConnectionError):
        asyncio.run(vanna_engine._bukti_putaran_sebelumnya(PoolRusak(), 7, 4, "TST_01"))


def test_pesan_lama_bukan_json_tetap_terbaca():
    hasil = asyncio.run(vanna_engine.ambil_riwayat_percakapan_terakhir(PoolPesanLama(), 7))
    assert [m["role"] for m in hasil] == ["user", "assistant"]
    assert hasil[1]["text"] == "teks biasa, bukan JSON"
