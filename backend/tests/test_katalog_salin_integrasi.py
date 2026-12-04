"""Review 4.7: salin katalog lintas sumber terhadap core PostgreSQL nyata (CI: database dari init_db).

Berjalan di satu koneksi dalam transaksi yang selalu di-rollback; transaksi layanan menjadi savepoint. Katalog skema
dipalsukan (dua sumber berskema sama) agar tidak bergantung pada snapshot tenant.
"""
import asyncio
import uuid
from contextlib import asynccontextmanager

import pytest

from app.core.config import settings
from app.services import katalog_data as svc

pytestmark = pytest.mark.integration

KATALOG = {"untt_penjualan": {"nama": "untt_penjualan", "tipe": "tabel",
                              "kolom": ["nomor", "tanggal", "hjakhir", "batal"]}}


class _PoolSatuKoneksi:
    def __init__(self, conn):
        self.conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self.conn

    def __getattr__(self, nama):
        return getattr(self.conn, nama)


def test_salin_katalog_ke_sumber_berskema_sama(monkeypatch):
    import asyncpg

    async def katalog(pool, sid):
        return KATALOG

    monkeypatch.setattr(svc, "katalog_tabel_sumber", katalog)

    async def utama():
        if settings.core_db_host not in {"localhost", "127.0.0.1"}:
            pytest.skip("Integrasi katalog hanya untuk core DB lokal/CI.")
        try:
            conn = await asyncpg.connect(
                host=settings.core_db_host, port=settings.core_db_port, user=settings.core_db_user,
                password=settings.core_db_password, database=settings.core_db_name, timeout=5)
        except Exception:
            pytest.skip("Core PostgreSQL tidak aktif.")
        tx = conn.transaction()
        await tx.start()
        try:
            if not await conn.fetchval("SELECT to_regclass('public.dataset') IS NOT NULL"):
                pytest.skip("Migrasi 043 belum diterapkan.")
            pool = _PoolSatuKoneksi(conn)
            akhiran = uuid.uuid4().hex[:8]
            sumber, tujuan = [await conn.fetchval(
                "INSERT INTO db_connections (name, db_host, db_name, db_username, db_password) "
                "VALUES ($1, 'localhost', 'x', 'x', 'x') RETURNING id", f"uji-salin-{n}-{akhiran}")
                for n in ("a", "b")]
            d = await svc.buat_dataset(pool, sumber, {
                "kode": "penjualan", "nama": "Penjualan", "grain": "satu unit",
                "sumber_sql_from": "untt_penjualan p", "kolom_tanggal": "tanggal",
                "filter_wajib": [{"kolom": "batal", "operator": "bukan_benar"}]}, None)
            m = await svc.buat_metrik(pool, d["id"], {"kode": "omzet", "nama": "Omzet", "ekspresi": "SUM(hjakhir)",
                                                      "aditif": True, "satuan": "rupiah"}, None)
            await svc.sahkan_metrik(pool, m["id"], None)
            await svc.simpan_deskripsi(pool, sumber, "untt_penjualan", "hjakhir", "harga jual final", None)

            pratinjau = await svc.salin_katalog(pool, sumber, tujuan, None)
            assert pratinjau["ringkasan"] == {"siap": 3, "sudah_ada": 0, "tidak_valid": 0}
            assert await svc.daftar_dataset(pool, tujuan) == []

            hasil = await svc.salin_katalog(pool, sumber, tujuan, None, terapkan=True)
            assert hasil["diterapkan"] and hasil["ringkasan"]["siap"] == 3
            [salinan] = await svc.daftar_dataset(pool, tujuan)
            detail = await svc.detail_dataset(pool, salinan["id"])
            asal = await svc.detail_dataset(pool, d["id"])
            # Validasi otomatis lulus di tujuan dan SQL tersusun sama dengan sumber asal.
            assert detail["galat"] is None and detail["sql"] == asal["sql"] and detail["versi"] == 1
            [metrik] = detail["metrik"]
            assert (metrik["kode"], metrik["status"], metrik["versi"]) == ("omzet", "draf", 1)
            assert (await svc.detail_metrik(pool, metrik["id"]))["galat"] is None
            assert [r["versi"] for r in await svc.riwayat(pool, "metrik", metrik["id"])] == [1]
            assert [x["deskripsi"] for x in await svc.daftar_deskripsi(pool, tujuan)] == ["harga jual final"]

            # Salin ulang: semua sudah ada, tidak ada duplikat atau penimpaan.
            ulang = await svc.salin_katalog(pool, sumber, tujuan, None, terapkan=True)
            assert ulang["ringkasan"] == {"siap": 0, "sudah_ada": 3, "tidak_valid": 0}
            assert len(await svc.daftar_dataset(pool, tujuan)) == 1
        finally:
            await tx.rollback()
            await conn.close()

    asyncio.run(utama())
