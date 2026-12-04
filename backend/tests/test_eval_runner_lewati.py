"""Eval golden set dapat dijalankan bertahap: batas (LIMIT) dan lewati (OFFSET)."""
import asyncio

import pytest

from app.services import eval_runner


class _Pool:
    def __init__(self):
        self.dipanggil = []

    async def fetch(self, sql, *args):
        self.dipanggil.append((sql, args))
        return []


@pytest.mark.parametrize("batas,lewati,akhir_sql,parameter", [
    # Perilaku lama: tanpa batas dan tanpa lewati.
    (None, 0, "ORDER BY id", (7,)),
    (5, 0, "ORDER BY id LIMIT $2", (7, 5)),
    (None, 16, "ORDER BY id OFFSET $2", (7, 16)),
    (10, 16, "ORDER BY id LIMIT $2 OFFSET $3", (7, 10, 16)),
])
def test_batas_dan_lewati_membentuk_sql_dan_parameter_yang_benar(
        monkeypatch, batas, lewati, akhir_sql, parameter):
    async def tenant(_core, _branch):
        return {"tenant_id": 7}

    monkeypatch.setattr(eval_runner, "resolve_tenant", tenant)
    pool = _Pool()
    hasil = asyncio.run(eval_runner.jalankan_eval(
        pool, "TST_01", {}, batas=batas, tenant_pool_manager=object(), lewati=lewati))
    sql, args = pool.dipanggil[0]
    assert sql.endswith(akhir_sql)
    assert args == parameter
    assert "aktif = TRUE" in sql
    assert hasil["total"] == 0


def test_tanpa_argumen_lewati_perilaku_lama_tidak_berubah(monkeypatch):
    async def tenant(_core, _branch):
        return {"tenant_id": 3}

    monkeypatch.setattr(eval_runner, "resolve_tenant", tenant)
    pool = _Pool()
    asyncio.run(eval_runner.jalankan_eval(
        pool, "TST_01", {}, tenant_pool_manager=object()))
    sql, args = pool.dipanggil[0]
    assert "OFFSET" not in sql and "LIMIT" not in sql
    assert args == (3,)


def test_kasus_terarah_menyaring_id_sebelum_urutan_dan_batas(monkeypatch):
    async def tenant(_core, _branch):
        return {"tenant_id": 3}

    monkeypatch.setattr(eval_runner, "resolve_tenant", tenant)
    pool = _Pool()
    asyncio.run(eval_runner.jalankan_eval(
        pool, "TST_01", {}, batas=2, tenant_pool_manager=object(), kasus_ids=[18, 30]))
    sql, args = pool.dipanggil[0]
    assert sql.endswith("AND id = ANY($2::int[]) ORDER BY id LIMIT $3")
    assert args == (3, [18, 30], 2)
