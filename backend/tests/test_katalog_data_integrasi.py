"""Integrasi katalog data dengan core PostgreSQL lokal: versi, salinan definisi, pengesahan.

Hanya berjalan bila core DB lokal (localhost) hidup dan migrasi 043 sudah diterapkan. Katalog
skema dipalsukan agar tidak bergantung pada snapshot tenant. Data uji memakai kode acak dan
selalu dihapus, termasuk baris riwayatnya.
"""
import asyncio
import uuid

import pytest

from app.core.config import settings
from app.services import katalog_data as svc

pytestmark = pytest.mark.integration

KATALOG = {"untt_penjualan": {"nama": "untt_penjualan", "tipe": "tabel",
                              "kolom": ["nomor", "tanggal", "hjakhir", "batal", "retur"]}}


async def _pool():
    import asyncpg
    if settings.core_db_host not in {"localhost", "127.0.0.1"}:
        pytest.skip("Integrasi katalog hanya untuk core DB lokal.")
    try:
        pool = await asyncpg.create_pool(
            host=settings.core_db_host, port=settings.core_db_port, user=settings.core_db_user,
            password=settings.core_db_password, database=settings.core_db_name, min_size=1, max_size=2)
    except Exception:
        pytest.skip("Core PostgreSQL lokal tidak aktif.")
    if not await pool.fetchval("SELECT to_regclass('public.dataset') IS NOT NULL"):
        await pool.close()
        pytest.skip("Migrasi 043 belum diterapkan.")
    return pool


def test_versi_pengesahan_dan_metrik_kembali_draf(monkeypatch):
    async def katalog(pool, sid):
        return KATALOG

    monkeypatch.setattr(svc, "katalog_tabel_sumber", katalog)

    async def jalan():
        pool = await _pool()
        sid = await pool.fetchval(
            "SELECT id FROM db_connections WHERE is_active AND db_engine = 'postgresql' ORDER BY id LIMIT 1")
        if sid is None:
            await pool.close()
            pytest.skip("Tidak ada sumber postgresql aktif.")
        kode = f"uji_{uuid.uuid4().hex[:10]}"
        dataset_id = metrik_id = None
        try:
            d = await svc.buat_dataset(pool, sid, {
                "kode": kode, "nama": "Uji", "grain": "satu unit", "sumber_sql_from": "untt_penjualan p",
                "filter_wajib": [{"kolom": "batal", "operator": "bukan_benar"}], "kolom_tanggal": "tanggal"}, None)
            dataset_id = d["id"]
            assert d["versi"] == 1 and d["galat"] is None and "COALESCE(ds.batal, FALSE)" in d["sql"]
            with pytest.raises(svc.KatalogBentrok):
                await svc.buat_dataset(pool, sid, {"kode": kode, "nama": "x", "grain": "x",
                                                   "sumber_sql_from": "untt_penjualan"}, None)

            m = await svc.buat_metrik(pool, dataset_id, {
                "kode": "omzet", "nama": "Omzet", "ekspresi": "SUM(hjakhir)", "aditif": True,
                "satuan": "rupiah"}, None)
            metrik_id = m["id"]
            assert m["status"] == "draf"
            m = await svc.sahkan_metrik(pool, metrik_id, None)
            assert m["status"] == "disahkan" and m["disahkan_pada"]

            # Ganti nama: versi naik, pengesahan tetap (angka tidak berubah).
            m = await svc.ubah_metrik(pool, metrik_id, {"nama": "Omzet unit"}, None)
            assert (m["versi"], m["status"], m["kembali_draf"]) == (2, "disahkan", False)
            # Ganti ekspresi: versi naik dan kembali draf.
            m = await svc.ubah_metrik(pool, metrik_id, {"ekspresi": "SUM(COALESCE(hjakhir, 0))"}, None)
            assert (m["versi"], m["status"], m["kembali_draf"]) == (3, "draf", True)

            await svc.sahkan_metrik(pool, metrik_id, None)
            # Perubahan filter dataset menurunkan metrik yang sudah disahkan.
            d = await svc.ubah_dataset(pool, dataset_id, {"filter_wajib": [
                {"kolom": "batal", "operator": "bukan_benar"}, {"kolom": "retur", "operator": "bukan_benar"}]}, None)
            assert d["versi"] == 2 and d["metrik_kembali_draf"] == 1
            assert [x["status"] for x in d["metrik"]] == ["draf"]
            # Perubahan nama saja tidak menaikkan versi dataset.
            d = await svc.ubah_dataset(pool, dataset_id, {"nama": "Uji 2"}, None)
            assert d["versi"] == 2 and d["metrik_kembali_draf"] == 0

            assert [r["versi"] for r in await svc.riwayat(pool, "dataset", dataset_id)] == [2, 1]
            assert [r["versi"] for r in await svc.riwayat(pool, "metrik", metrik_id)] == [3, 2, 1]
            with pytest.raises(svc.KatalogBentrok):
                await svc.hapus_dataset(pool, dataset_id)
        finally:
            if metrik_id:
                await pool.execute("DELETE FROM metrik WHERE id = $1", metrik_id)
                await pool.execute("DELETE FROM katalog_versi WHERE entitas = 'metrik' AND entitas_id = $1",
                                   metrik_id)
            if dataset_id:
                await pool.execute("DELETE FROM dataset WHERE id = $1", dataset_id)
                await pool.execute("DELETE FROM katalog_versi WHERE entitas = 'dataset' AND entitas_id = $1",
                                   dataset_id)
            await pool.close()

    asyncio.run(jalan())
