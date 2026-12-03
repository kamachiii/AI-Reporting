"""Review 3.7: eval sebagai job latar, kasus tersimpan satu per satu, satu run berjalan per cabang."""
import asyncio
import json

import asyncpg
import pytest

from app.services import eval_job


class PoolRun:
    """Mencatat UPDATE eval_runs supaya status dan detail run bisa diperiksa."""

    def __init__(self):
        self.run = {"status": "berjalan", "detail": []}
        self.sql = []

    async def execute(self, sql, *args):
        self.sql.append(sql)
        if "SET detail" in sql:
            if "status = 'berjalan'" in sql and self.run["status"] != "berjalan":
                return "UPDATE 0"
            self.run["detail"] = json.loads(args[1])
            self.run["total"] = args[2]
            if "status = $7" in sql:
                self.run.update(status=args[6], kesehatan=args[7], alasan=args[8])
        return "UPDATE 1"


def _kasus(i, status="persis"):
    return {"id": i, "pertanyaan": f"q{i}", "status": status}


def test_kuota_habis_di_tengah_menyimpan_kasus_yang_selesai():
    from app.services.chat_pipeline import KuotaTokenHabis
    pool = PoolRun()

    async def jalankan(_pool, _cabang, _tester, *, batas, tenant_pool_manager, saat_kasus):
        await saat_kasus([_kasus(1)], 3)
        await saat_kasus([_kasus(1), _kasus(2, "gagal")], 3)
        raise KuotaTokenHabis("Batas token tenant habis")

    akhir = asyncio.run(eval_job.jalankan_run_latar(
        pool, 9, "TST_01", {"user_id": 7}, batas=None, tenant_pool_manager=object(), jalankan=jalankan))
    assert akhir["status"] == "terhenti" and akhir["total"] == 2 and akhir["lulus"] == 1
    assert pool.run["status"] == "terhenti" and pool.run["kesehatan"] == "tidak_sah"
    assert [k["id"] for k in pool.run["detail"]] == [1, 2]
    assert "Kuota habis" in pool.run["alasan"]


def test_run_selesai_dinilai_kesehatannya():
    pool = PoolRun()

    async def jalankan(_pool, _cabang, _tester, *, batas, tenant_pool_manager, saat_kasus):
        detail = [_kasus(1), _kasus(2)]
        await saat_kasus(detail, 2)
        return {"detail": detail}

    akhir = asyncio.run(eval_job.jalankan_run_latar(
        pool, 9, "TST_01", {"user_id": 7}, batas=None, tenant_pool_manager=object(), jalankan=jalankan))
    assert akhir["status"] == "selesai" and akhir["pass_rate"] == 1.0
    assert pool.run["kesehatan"] == "sah"


def test_galat_sebelum_kasus_pertama_adalah_gagal_dan_audit_tetap_dicatat():
    pool = PoolRun()
    diaudit = []

    async def jalankan(*_a, **_k):
        raise RuntimeError("rahasia internal")

    async def audit(run_id, akhir):
        diaudit.append((run_id, akhir["status"]))

    akhir = asyncio.run(eval_job.jalankan_run_latar(
        pool, 9, "TST_01", {"user_id": 7}, batas=None, tenant_pool_manager=object(), jalankan=jalankan,
        catat_audit=audit))
    assert akhir["status"] == "gagal" and "rahasia" not in (akhir["alasan_berhenti"] or "")
    assert diaudit == [(9, "gagal")]


def test_server_berhenti_menandai_run_terhenti_dengan_kasus_tersimpan():
    pool = PoolRun()
    mulai_menunggu = asyncio.Event()

    async def jalankan(_pool, _cabang, _tester, *, batas, tenant_pool_manager, saat_kasus):
        await saat_kasus([_kasus(1)], 5)
        mulai_menunggu.set()
        await asyncio.Event().wait()

    async def uji():
        tugas = asyncio.create_task(eval_job.jalankan_run_latar(
            pool, 9, "TST_01", {"user_id": 7}, batas=None, tenant_pool_manager=object(), jalankan=jalankan))
        await mulai_menunggu.wait()
        tugas.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tugas
    asyncio.run(uji())
    assert pool.run["status"] == "terhenti" and [k["id"] for k in pool.run["detail"]] == [1]


class PoolKunci:
    def __init__(self):
        self.calls = []

    async def execute(self, sql, *args):
        self.calls.append(("execute", sql, args))
        return "UPDATE 0"

    async def fetchval(self, sql, *args):
        self.calls.append(("fetchval", sql, args))
        if sql.startswith("INSERT"):
            raise asyncpg.UniqueViolationError("uq_eval_runs_satu_berjalan")
        return 41


def test_run_kedua_di_cabang_yang_sama_ditolak_dan_run_macet_dibersihkan_dulu():
    pool = PoolKunci()
    with pytest.raises(eval_job.RunSedangBerjalan) as galat:
        asyncio.run(eval_job.mulai_run(pool, 3, dijalankan_oleh="admin", penguji="u"))
    assert galat.value.run_id == 41
    jenis, sql, args = pool.calls[0]
    assert jenis == "execute" and "status = 'terhenti'" in sql and args == (3, eval_job.BATAS_MACET_MENIT)
