"""Glosarium tiga lapisan: global < perusahaan < cabang."""
import asyncio

from app.services.knowledge_base import muat_kb_gabungan, validasi_glosarium


class Pool:
    """Pool palsu: hanya fetch (KB global), fetchval (perusahaan cabang)."""

    def __init__(self, global_rows=(), company_of_branch="CMP_01"):
        self.global_rows = list(global_rows)
        self.company_of_branch = company_of_branch
        self.sql = []

    async def fetch(self, sql, *args):
        self.sql.append(sql)
        if "global_knowledge_base" in sql:
            return self.global_rows
        return []

    async def fetchval(self, sql, *args):
        self.sql.append(sql)
        if "branches" in sql:
            return self.company_of_branch
        return None


def _kb_dengan_glosarium(*istilah_arti):
    return {"glossary": [{"istilah": i, "arti": a} for i, a in istilah_arti]}


def _glosarium(hasil):
    return {e["istilah"]: e["arti"] for e in hasil["glossary"]}


def test_perusahaan_mengalahkan_global_dan_kalah_dari_cabang(monkeypatch):
    from app.services import glosarium_perusahaan

    async def muat(pool, company_code):
        assert company_code == "CMP_01"
        return {"piutang": "arti perusahaan", "hutang": "arti perusahaan"}

    monkeypatch.setattr(glosarium_perusahaan, "muat_glosarium", muat)
    tenant = _kb_dengan_glosarium(("piutang", "arti cabang"))
    hasil = asyncio.run(muat_kb_gabungan(
        Pool(), tenant, set(), branch_code="TST_01"))
    glosarium = _glosarium(hasil)
    assert glosarium["piutang"] == "arti cabang"      # cabang menang
    assert glosarium["hutang"] == "arti perusahaan"    # perusahaan mengisi


def test_istilah_perusahaan_tampil_walau_cabang_tidak_menyebut(monkeypatch):
    from app.services import glosarium_perusahaan

    async def muat(pool, company_code):
        return {"omzet": "nilai penjualan setelah diskon"}

    monkeypatch.setattr(glosarium_perusahaan, "muat_glosarium", muat)
    hasil = asyncio.run(muat_kb_gabungan(Pool(), {}, set(), branch_code="TST_01"))
    assert _glosarium(hasil)["omzet"] == "nilai penjualan setelah diskon"


def test_tanpa_tabel_perusahaan_kb_tetap_dimuat(monkeypatch):
    from app.services import glosarium_perusahaan

    async def muat(pool, company_code):
        return {}

    monkeypatch.setattr(glosarium_perusahaan, "muat_glosarium", muat)
    hasil = asyncio.run(muat_kb_gabungan(Pool(), {"glossary": [{"istilah": "x", "arti": "y"}]},
                                         set(), branch_code="TST_01"))
    assert _glosarium(hasil) == {"x": "y"}


def test_validasi_glosarium_dipakai_bersama():
    bersih, errors = validasi_glosarium([{"istilah": " piutang ", "arti": " tagihan "}])
    assert errors == [] and bersih == [{"istilah": "piutang", "arti": "tagihan"}]
    _, errors = validasi_glosarium([{"istilah": "piutang"}])
    assert errors and "arti" in errors[0]


class PoolSimpan:
    """Pool palsu dengan acquire/transaction untuk simpan_glosarium."""

    def __init__(self):
        self.perintah = []

    def acquire(self):
        luar = self

        class Koneksi:
            async def execute(self, sql, *args):
                luar.perintah.append((sql, args))
                return "OK"

            def transaction(self):
                class T:
                    async def __aenter__(self_inner):
                        return self_inner

                    async def __aexit__(self_inner, *a):
                        return False
                return T()
        return _Konteks(Koneksi())


class _Konteks:
    def __init__(self, koneksi):
        self.koneksi = koneksi

    async def __aenter__(self):
        return self.koneksi

    async def __aexit__(self, *a):
        return False


def test_simpan_mengganti_seluruh_isi_perusahaan():
    from app.services.glosarium_perusahaan import simpan_glosarium

    pool = PoolSimpan()
    jumlah = asyncio.run(simpan_glosarium(
        pool, "CMP_01", [{"istilah": "piutang", "arti": "tagihan"}], updated_by=7))
    assert jumlah == 1
    sql = " ".join(p[0] for p in pool.perintah)
    assert "FOR UPDATE" in sql and "DELETE FROM glosarium_perusahaan" in sql
    insert = [p for p in pool.perintah if "INSERT INTO glosarium_perusahaan" in p[0]]
    assert insert and insert[0][1] == ("CMP_01", "piutang", "tagihan", 7)
