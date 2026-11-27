"""Tambah kasus uji lewat API admin: jenis kasus, giliran awal, dan pratinjau SQL acuan."""
import asyncio

import pytest
from fastapi import HTTPException

from app.routers.admin import eval as r

ADMIN = {"role": "admin", "user_id": 1}


class PoolPalsu:
    def __init__(self):
        self.insert = None

    async def fetchrow(self, sql, *args):
        if "INSERT INTO eval_cases" in sql:
            self.insert = (sql, args)
            (_, pertanyaan, sql_harapan, catatan, jenis, giliran, aktif) = args
            return {"id": 9, "pertanyaan": pertanyaan, "sql_harapan": sql_harapan,
                    "catatan": catatan, "aktif": aktif, "jenis_harapan": jenis,
                    "giliran_awal": giliran, "created_at": None, "updated_at": None}
        raise AssertionError(sql)


@pytest.fixture
def lingkungan(monkeypatch):
    pool = PoolPalsu()
    diaudit = []

    async def get_pool():
        return pool

    async def tenant(_pool, _kode):
        return {"tenant_id": 3}

    async def audit(_pool, _user, _kode, aksi, status, pesan=None, extra=None):
        diaudit.append((aksi, status, pesan, extra))

    monkeypatch.setattr(r, "get_core_pool", get_pool)
    monkeypatch.setattr(r, "_resolve_tenant_atau_404", tenant)
    monkeypatch.setattr(r, "_audit", audit)
    monkeypatch.setattr(r, "verifikasi_sql_harapan",
                        lambda _t, sql: {"ok": True, "detail": {"final_sql": sql + " LIMIT 500"}})
    return pool, diaudit


def _tambah(**kw):
    return asyncio.run(r.create_eval_case("TST_01", r.EvalCaseCreate(**kw), user=ADMIN))


def test_kasus_data_menyimpan_sql_jenis_dan_giliran(lingkungan):
    pool, diaudit = lingkungan
    hasil = _tambah(pertanyaan="Dan tahun 2024?", sql_harapan="SELECT 1", catatan="lanjutan",
                    giliran_awal=["Berapa omzet 2025?", "  "])
    assert hasil["jenis_harapan"] == "data" and hasil["aktif"] is True
    args = pool.insert[1]
    assert args[2] == "SELECT 1" and args[4] == "data"
    assert args[5] == '["Berapa omzet 2025?"]'
    assert hasil["giliran_awal"] == ["Berapa omzet 2025?"]
    assert diaudit[-1][:2] == ("case-create", "success")


def test_kasus_data_tanpa_giliran_menyimpan_null(lingkungan):
    pool, _ = lingkungan
    _tambah(pertanyaan="Berapa unit 2025?", sql_harapan="SELECT 1")
    assert pool.insert[1][5] is None


@pytest.mark.parametrize("jenis,aktif_bawaan", [("klarifikasi", True), ("penolakan", False)])
def test_kasus_bukan_data_tanpa_sql_dan_aktif_bawaan(lingkungan, jenis, aktif_bawaan, monkeypatch):
    pool, _ = lingkungan
    monkeypatch.setattr(r, "verifikasi_sql_harapan",
                        lambda *_: pytest.fail("verifier tidak boleh dipanggil untuk non-data"))
    hasil = _tambah(pertanyaan="Berapa laba kita?", sql_harapan="SELECT dibuang", jenis_harapan=jenis)
    assert pool.insert[1][2] == "" and hasil["aktif"] is aktif_bawaan


def test_aktif_eksplisit_menimpa_bawaan(lingkungan):
    assert _tambah(pertanyaan="q", jenis_harapan="penolakan", aktif=True)["aktif"] is True


@pytest.mark.parametrize("kw,pesan", [
    ({"pertanyaan": "  ", "sql_harapan": "SELECT 1"}, "pertanyaan tidak boleh kosong"),
    ({"pertanyaan": "x" * 501, "sql_harapan": "SELECT 1"}, "maksimal 500"),
    ({"pertanyaan": "q", "sql_harapan": "  "}, "sql_harapan tidak boleh kosong"),
    ({"pertanyaan": "q", "sql_harapan": "SELECT 1", "giliran_awal": ["a"] * 6}, "maksimal 5"),
    ({"pertanyaan": "q", "sql_harapan": "SELECT 1", "giliran_awal": ["x" * 501]}, "tiap giliran awal"),
])
def test_bentuk_tidak_valid_ditolak_422(lingkungan, kw, pesan):
    with pytest.raises(HTTPException) as e:
        _tambah(**kw)
    assert e.value.status_code == 422 and pesan in e.value.detail["reason"]


def test_sql_ditolak_verifier_tidak_disimpan(lingkungan, monkeypatch):
    pool, diaudit = lingkungan
    monkeypatch.setattr(r, "verifikasi_sql_harapan",
                        lambda *_: {"ok": False, "gate": "whitelist", "reason": "tabel di luar whitelist"})
    with pytest.raises(HTTPException) as e:
        _tambah(pertanyaan="q", sql_harapan="SELECT * FROM rahasia")
    assert e.value.status_code == 422 and e.value.detail["gate"] == "whitelist"
    assert pool.insert is None and diaudit[-1][:2] == ("case-create", "error")


def test_respons_giliran_dari_teks_json():
    assert r._giliran_dari_baris('["a", "b"]') == ["a", "b"]
    assert r._giliran_dari_baris(["a"]) == ["a"]
    assert r._giliran_dari_baris(None) == [] and r._giliran_dari_baris("rusak{") == []


# --- pratinjau ---------------------------------------------------------------------------

class KoneksiPalsu:
    pass


class PoolTenantPalsu:
    def __init__(self):
        self.dilepas = 0

    async def acquire(self):
        return KoneksiPalsu()

    async def release(self, _conn):
        self.dilepas += 1


@pytest.fixture
def pratinjau(monkeypatch, lingkungan):
    pool_tenant = PoolTenantPalsu()

    class Manajer:
        async def get_pool(self, _tenant):
            return pool_tenant

    monkeypatch.setattr(r, "get_tenant_pool_manager", lambda: Manajer())
    return pool_tenant, lingkungan[1]


def _pratinjau(sql):
    return asyncio.run(r.pratinjau_sql_harapan("TST_01", r.EvalSqlPreview(sql_harapan=sql), user=ADMIN))


def test_pratinjau_mengembalikan_kolom_dan_baris_lalu_melepas_koneksi(pratinjau, monkeypatch):
    pool_tenant, diaudit = pratinjau
    dijalankan = []

    async def eksekusi(_conn, sql):
        dijalankan.append(sql)
        return ["jumlah_unit"], [[350]]

    monkeypatch.setattr(r, "_eksekusi_bandingkan", eksekusi)
    hasil = _pratinjau("SELECT COUNT(*) AS jumlah_unit FROM untt_penjualan")
    assert hasil == {"kolom": ["jumlah_unit"], "baris": [[350]], "jumlah_baris": 1, "batas_baris": 20}
    # Yang dijalankan adalah SQL hasil verifier (batas baris dipaksa), bukan teks mentah.
    assert dijalankan == ["SELECT COUNT(*) AS jumlah_unit FROM untt_penjualan LIMIT 500"]
    assert pool_tenant.dilepas == 1 and diaudit[-1][:2] == ("case-preview", "success")


def test_pratinjau_sql_ditolak_verifier_tidak_dijalankan(pratinjau, monkeypatch):
    monkeypatch.setattr(r, "verifikasi_sql_harapan",
                        lambda *_: {"ok": False, "gate": "profil", "reason": "fungsi di luar profil"})

    async def eksekusi(*_):
        pytest.fail("SQL yang ditolak verifier tidak boleh dijalankan")

    monkeypatch.setattr(r, "_eksekusi_bandingkan", eksekusi)
    with pytest.raises(HTTPException) as e:
        _pratinjau("SELECT pg_sleep(1)")
    assert e.value.status_code == 422 and e.value.detail["gate"] == "profil"


def test_pratinjau_gagal_eksekusi_422_tanpa_teks_galat_mentah_dan_koneksi_dilepas(pratinjau, monkeypatch):
    pool_tenant, diaudit = pratinjau

    async def eksekusi(*_):
        raise RuntimeError("password=rahasia host=10.0.0.1")

    monkeypatch.setattr(r, "_eksekusi_bandingkan", eksekusi)
    with pytest.raises(HTTPException) as e:
        _pratinjau("SELECT 1")
    assert e.value.status_code == 422 and e.value.detail["gate"] == "eksekusi"
    assert "rahasia" not in str(e.value.detail) and "10.0.0.1" not in str(e.value.detail)
    assert pool_tenant.dilepas == 1 and diaudit[-1][:2] == ("case-preview", "error")


def test_pratinjau_sql_kosong_422(pratinjau):
    with pytest.raises(HTTPException) as e:
        _pratinjau("   ")
    assert e.value.status_code == 422
