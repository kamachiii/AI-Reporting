"""Status kesehatan run eval disimpan dan ditampilkan lewat API (migrasi 040)."""
import asyncio
import datetime
from types import SimpleNamespace

import asyncpg
import pytest

from app.routers.admin import eval as eval_router
from app.services.eval_runner import simpan_metrik

OK = {"status": "persis"}
TEKNIS = {"status": "gagal", "alasan": "Layanan AI gagal memproses permintaan."}


def _hasil(detail):
    return {"total": len(detail), "lulus": sum(c["status"] == "persis" for c in detail),
            "pelanggaran_verifier": 0, "pass_rate": 0.5, "detail": detail, "engine": "vanna"}


class PoolPalsu:
    def __init__(self, tolak_kolom_baru=False):
        self.tolak = tolak_kolom_baru
        self.sql = []
        self.args = []

    async def fetchval(self, sql, *args):
        if "FROM tenants" in sql or sql.startswith("SELECT id FROM tenants"):
            return 7
        self.sql.append(sql)
        self.args.append(args)
        if self.tolak and "kesehatan" in sql:
            raise asyncpg.UndefinedColumnError("kolom tidak ada")
        return 123


def test_simpan_menyertakan_status_kesehatan():
    pool = PoolPalsu()
    hasil = asyncio.run(simpan_metrik(pool, "TST_01", _hasil([OK] * 30 + [TEKNIS] * 8)))
    assert hasil["kesehatan"] == "tidak_sah" and hasil["run_id"] == 123
    assert "kesehatan" in pool.sql[-1] and pool.args[-1][-1] == "tidak_sah"


def test_simpan_run_bersih_sah():
    pool = PoolPalsu()
    assert asyncio.run(simpan_metrik(pool, "TST_01", _hasil([OK] * 38)))["kesehatan"] == "sah"


def test_simpan_tetap_berhasil_bila_migrasi_belum_diterapkan():
    pool = PoolPalsu(tolak_kolom_baru=True)
    hasil = asyncio.run(simpan_metrik(pool, "TST_01", _hasil([OK] * 38)))
    assert hasil["run_id"] == 123 and hasil["kesehatan"] is None
    assert "kesehatan" not in pool.sql[-1]


class PoolRiwayat:
    def __init__(self, tolak=False):
        self.tolak = tolak

    async def fetch(self, sql, *args):
        if "kesehatan" in sql and self.tolak:
            raise asyncpg.UndefinedColumnError("kolom tidak ada")
        baris = {"id": 1, "total": 38, "lulus": 29, "pelanggaran_verifier": 0, "pass_rate": 0.76,
                 "dijalankan_oleh": "tester01", "engine": "vanna",
                 "created_at": datetime.datetime(2026, 11, 27, 10, 0)}
        if "kesehatan" in sql:
            baris["kesehatan"] = "diragukan"
        return [_Baris(baris)]


class _Baris(dict):
    def get(self, k, d=None):
        return super().get(k, d)


@pytest.mark.parametrize("tolak,harapan", [(False, "diragukan"), (True, None)])
def test_api_riwayat_menampilkan_kesehatan(monkeypatch, tolak, harapan):
    async def pool_palsu():
        return PoolRiwayat(tolak)

    async def tenant_palsu(pool, kode):
        return {"tenant_id": 7}

    monkeypatch.setattr(eval_router, "get_core_pool", pool_palsu)
    monkeypatch.setattr(eval_router, "_resolve_tenant_atau_404", tenant_palsu)
    hasil = asyncio.run(eval_router.get_eval_runs("TST_01", limit=5, user={"role": "admin"}))
    assert hasil[0]["kesehatan"] == harapan and hasil[0]["lulus"] == 29
