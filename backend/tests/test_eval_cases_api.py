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


# --- ubah dan nonaktifkan ----------------------------------------------------------------------

def _kasus_lama(**kw):
    dasar = {"id": 5, "pertanyaan": "Berapa unit 2025?", "sql_harapan": "SELECT 1",
             "catatan": None, "aktif": True, "jenis_harapan": "data",
             "giliran_awal": None, "created_at": None, "updated_at": None}
    return {**dasar, **kw}


class PoolUbah:
    def __init__(self, lama):
        self.lama = lama
        self.update = None

    async def fetchrow(self, sql, *args):
        if sql.startswith("SELECT"):
            return self.lama
        if sql.startswith("UPDATE eval_cases"):
            self.update = (sql, args)
            _id, pertanyaan, sql_h, catatan, aktif, _tenant, giliran, isi_berubah = args
            self.isi_berubah = isi_berubah
            return {**self.lama, "pertanyaan": pertanyaan, "sql_harapan": sql_h, "catatan": catatan,
                    "aktif": aktif, "giliran_awal": giliran}
        raise AssertionError(sql)


@pytest.fixture
def ubah(monkeypatch):
    def siapkan(lama):
        pool = PoolUbah(lama)
        diaudit = []

        async def get_pool():
            return pool

        async def tenant(_p, _k):
            return {"tenant_id": 3}

        async def audit(_p, _u, _k, aksi, status, pesan=None, extra=None):
            diaudit.append((aksi, status, extra))

        monkeypatch.setattr(r, "get_core_pool", get_pool)
        monkeypatch.setattr(r, "_resolve_tenant_atau_404", tenant)
        monkeypatch.setattr(r, "_audit", audit)
        dipanggil = []

        def verifikasi(_t, sql):
            dipanggil.append(sql)
            return {"ok": True, "detail": {"final_sql": sql}}

        monkeypatch.setattr(r, "verifikasi_sql_harapan", verifikasi)
        return pool, diaudit, dipanggil
    return siapkan


def _ubah(**kw):
    return asyncio.run(r.update_eval_case("TST_01", 5, r.EvalCaseUpdate(**kw), user=ADMIN))


def test_nonaktifkan_hanya_mengubah_aktif_tanpa_menyentuh_verifier(ubah):
    pool, diaudit, dipanggil = ubah(_kasus_lama(giliran_awal='["a"]'))
    hasil = _ubah(aktif=False)
    assert hasil["aktif"] is False and hasil["pertanyaan"] == "Berapa unit 2025?"
    assert dipanggil == []
    assert pool.update[1][6] == '["a"]'  # giliran lama dipertahankan
    assert diaudit[-1][:2] == ("case-update", "success")


def test_ubah_pertanyaan_dan_catatan_termasuk_mengosongkan_catatan(ubah):
    pool, _, _ = ubah(_kasus_lama(catatan="lama"))
    hasil = _ubah(pertanyaan="  Berapa unit terjual 2025? ", catatan="")
    assert hasil["pertanyaan"] == "Berapa unit terjual 2025?" and hasil["catatan"] == ""


def test_ubah_sql_data_diverifikasi_hanya_bila_berubah(ubah):
    pool, _, dipanggil = ubah(_kasus_lama())
    _ubah(sql_harapan="SELECT 1")  # sama dengan lama
    assert dipanggil == []
    _ubah(sql_harapan="SELECT 2")
    assert dipanggil == ["SELECT 2"] and pool.update[1][2] == "SELECT 2"


def test_ubah_sql_ditolak_verifier_tidak_menyimpan(ubah, monkeypatch):
    pool, diaudit, _ = ubah(_kasus_lama())
    monkeypatch.setattr(r, "verifikasi_sql_harapan",
                        lambda *_: {"ok": False, "gate": "profil", "reason": "fungsi terlarang"})
    with pytest.raises(HTTPException) as e:
        _ubah(sql_harapan="SELECT pg_sleep(1)")
    assert e.value.status_code == 422 and pool.update is None
    assert diaudit[-1][:2] == ("case-update", "error")


@pytest.mark.parametrize("jenis", ["klarifikasi", "penolakan"])
def test_kasus_bukan_data_mengabaikan_sql_yang_dikirim(ubah, jenis):
    pool, _, dipanggil = ubah(_kasus_lama(jenis_harapan=jenis, sql_harapan=""))
    _ubah(sql_harapan="SELECT berbahaya", aktif=False)
    assert pool.update[1][2] == "" and dipanggil == []


def test_giliran_awal_diganti_dikosongkan_dan_dipertahankan(ubah):
    pool, _, _ = ubah(_kasus_lama(giliran_awal='["lama"]'))
    _ubah(giliran_awal=[" baru ", "  "])
    assert pool.update[1][6] == '["baru"]'
    _ubah(giliran_awal=[])
    assert pool.update[1][6] is None
    _ubah(aktif=True)
    assert pool.update[1][6] == '["lama"]'


@pytest.mark.parametrize("kw,pesan", [
    ({"pertanyaan": "x" * 501}, "maksimal 500"),
    ({"pertanyaan": "   "}, "tidak boleh kosong"),
    ({"giliran_awal": ["a"] * 6}, "maksimal 5"),
])
def test_ubah_bentuk_tidak_valid_422(ubah, kw, pesan):
    pool, _, _ = ubah(_kasus_lama())
    with pytest.raises(HTTPException) as e:
        _ubah(**kw)
    assert e.value.status_code == 422 and pesan in e.value.detail["reason"] and pool.update is None


# --- hapus ---------------------------------------------------------------------------------------

class PoolHapus:
    def __init__(self, baris):
        self.baris = baris
        self.sql = None

    async def fetchrow(self, sql, *args):
        self.sql = (sql, args)
        return self.baris


@pytest.fixture
def hapus(monkeypatch):
    def siapkan(baris):
        pool = PoolHapus(baris)
        diaudit = []

        async def get_pool():
            return pool

        async def tenant(_p, _k):
            return {"tenant_id": 3}

        async def audit(_p, _u, _k, aksi, status, pesan=None, extra=None):
            diaudit.append((aksi, status, extra))

        monkeypatch.setattr(r, "get_core_pool", get_pool)
        monkeypatch.setattr(r, "_resolve_tenant_atau_404", tenant)
        monkeypatch.setattr(r, "_audit", audit)
        return pool, diaudit
    return siapkan


def test_hapus_mencatat_pertanyaan_di_audit_dan_membatasi_pada_tenant(hapus):
    pool, diaudit = hapus({"id": 5, "pertanyaan": "Berapa unit 2025?", "jenis_harapan": "data"})
    hasil = asyncio.run(r.delete_eval_case("TST_01", 5, user=ADMIN))
    assert hasil == {"message": "Eval case #5 dihapus", "id": 5}
    sql, args = pool.sql
    assert "tenant_id = $2" in sql and "RETURNING" in sql and args == (5, 3)
    assert diaudit[-1] == ("case-delete", "success",
                           {"eval_case_id": 5, "pertanyaan": "Berapa unit 2025?", "jenis_harapan": "data"})


def test_hapus_kasus_yang_tidak_ada_404_dan_tidak_diaudit_sebagai_sukses(hapus):
    _, diaudit = hapus(None)
    with pytest.raises(HTTPException) as e:
        asyncio.run(r.delete_eval_case("TST_01", 99, user=ADMIN))
    assert e.value.status_code == 404 and diaudit == []


# --- rincian run -------------------------------------------------------------------------------

class PoolRincian:
    def __init__(self, baris, tolak_kolom_baru=False):
        self.baris = baris
        self.tolak = tolak_kolom_baru
        self.sql = []

    async def fetchrow(self, sql, *args):
        self.sql.append((sql, args))
        if self.tolak and "kesehatan" in sql:
            import asyncpg
            raise asyncpg.UndefinedColumnError("kolom tidak ada")
        return self.baris


def _baris_run(**kw):
    import datetime
    dasar = {"id": 9, "total": 3, "lulus": 1, "pelanggaran_verifier": 1, "pass_rate": 0.33,
             "dijalankan_oleh": "tester01", "engine": "vanna", "kesehatan": "sah",
             "created_at": datetime.datetime(2026, 11, 27, 10, 0),
             "detail": [
                 {"id": 1, "pertanyaan": "a", "status": "persis", "durasi_s": 4.2, "llm_calls": 2,
                  "llm_tokens": 900, "sql_dihasilkan": "SELECT rahasia", "alasan": None},
                 {"id": 2, "pertanyaan": "b", "status": "gagal", "alasan": "x" * 500,
                  "sql_dihasilkan": "SELECT lagi"},
                 "bukan-dict",
             ]}
    return {**dasar, **kw}


def _rincian(monkeypatch, baris, tolak=False):
    pool = PoolRincian(baris, tolak)

    async def get_pool():
        return pool

    async def tenant(_p, _k):
        return {"tenant_id": 3}

    monkeypatch.setattr(r, "get_core_pool", get_pool)
    monkeypatch.setattr(r, "_resolve_tenant_atau_404", tenant)
    return pool


def test_rincian_run_membatasi_kunci_memotong_alasan_dan_tidak_membawa_sql(monkeypatch):
    pool = _rincian(monkeypatch, _baris_run())
    hasil = asyncio.run(r.get_eval_run_detail("TST_01", 9, user=ADMIN))
    assert hasil["id"] == 9 and hasil["kesehatan"] == "sah" and hasil["created_at"].startswith("2026-11-27")
    assert len(hasil["detail"]) == 2  # entri bukan-dict dibuang
    assert hasil["detail"][0] == {"id": 1, "pertanyaan": "a", "status": "persis", "durasi_s": 4.2,
                                  "llm_calls": 2, "llm_tokens": 900, "alasan": ""}
    assert len(hasil["detail"][1]["alasan"]) == 300
    assert "SELECT" not in str(hasil)
    assert pool.sql[0][1] == (9, 3)  # dibatasi pada tenant


def test_rincian_run_detail_teks_json_dan_rusak(monkeypatch):
    import json
    _rincian(monkeypatch, _baris_run(detail=json.dumps([{"id": 4, "pertanyaan": "q", "status": "persis"}])))
    assert asyncio.run(r.get_eval_run_detail("TST_01", 9, user=ADMIN))["detail"][0]["id"] == 4
    _rincian(monkeypatch, _baris_run(detail="rusak{"))
    assert asyncio.run(r.get_eval_run_detail("TST_01", 9, user=ADMIN))["detail"] == []


def test_rincian_run_tidak_ada_404(monkeypatch):
    _rincian(monkeypatch, None)
    with pytest.raises(HTTPException) as e:
        asyncio.run(r.get_eval_run_detail("TST_01", 404, user=ADMIN))
    assert e.value.status_code == 404


def test_rincian_run_tetap_menjawab_bila_migrasi_040_belum_diterapkan(monkeypatch):
    baris = _baris_run()
    baris.pop("kesehatan")

    class Baris(dict):
        def get(self, k, d=None):
            return super().get(k, d)

    _rincian(monkeypatch, Baris(baris), tolak=True)
    assert asyncio.run(r.get_eval_run_detail("TST_01", 9, user=ADMIN))["kesehatan"] is None


# --- penguji pada run (migrasi 041) -------------------------------------------------------------

import asyncpg  # noqa: E402

from app.services.eval_runner import simpan_metrik  # noqa: E402


class PoolSimpan:
    """Menolak kolom yang belum ada, seperti database yang belum menerapkan migrasi 040/041."""

    def __init__(self, tanpa=()):
        self.tanpa = tanpa
        self.insert = []

    async def fetchval(self, sql, *args):
        if "FROM tenants" in sql:
            return 7
        self.insert.append((sql, args))
        if any(kolom in sql for kolom in self.tanpa):
            raise asyncpg.UndefinedColumnError("kolom tidak ada")
        return 321


def _hasil_run():
    return {"total": 2, "lulus": 2, "pelanggaran_verifier": 0, "pass_rate": 1.0, "engine": "vanna",
            "detail": [{"status": "persis"}, {"status": "persis"}]}


def test_simpan_run_mencatat_penguji_terpisah_dari_yang_menekan_tombol():
    pool = PoolSimpan()
    hasil = asyncio.run(simpan_metrik(pool, "TST_01", _hasil_run(), dijalankan_oleh="admin", penguji="tester01"))
    sql, args = pool.insert[-1]
    assert "penguji" in sql and "kesehatan" in sql
    assert args[6] == "admin"            # dijalankan_oleh
    assert args[-2:] == ("tester01", "sah")  # penguji lalu kesehatan
    assert hasil["penguji"] == "tester01" and hasil["dijalankan_oleh"] == "admin" and hasil["kesehatan"] == "sah"


def test_simpan_run_tanpa_migrasi_041_tetap_menyimpan_kesehatan():
    pool = PoolSimpan(tanpa=("penguji",))
    hasil = asyncio.run(simpan_metrik(pool, "TST_01", _hasil_run(), dijalankan_oleh="admin", penguji="tester01"))
    assert hasil["run_id"] == 321 and hasil["kesehatan"] == "sah"
    assert "penguji" not in pool.insert[-1][0] and "kesehatan" in pool.insert[-1][0]


def test_simpan_run_tanpa_migrasi_040_dan_041_tetap_tersimpan():
    pool = PoolSimpan(tanpa=("penguji", "kesehatan"))
    hasil = asyncio.run(simpan_metrik(pool, "TST_01", _hasil_run(), dijalankan_oleh="admin", penguji="tester01"))
    assert hasil["run_id"] == 321 and hasil["kesehatan"] is None
    assert "penguji" not in pool.insert[-1][0] and "kesehatan" not in pool.insert[-1][0]


class _Baris(dict):
    """Baris asyncpg tiruan: mendukung .get seperti Record."""

    def get(self, k, d=None):
        return super().get(k, d)


class PoolDaftarRun:
    def __init__(self, tanpa=()):
        self.tanpa = tanpa
        self.sql = []

    async def fetch(self, sql, *args):
        self.sql.append(sql)
        if any(k in sql for k in self.tanpa):
            raise asyncpg.UndefinedColumnError("kolom tidak ada")
        baris = {"id": 1, "total": 38, "lulus": 29, "pelanggaran_verifier": 0, "pass_rate": 0.76,
                 "dijalankan_oleh": "admin", "engine": "vanna",
                 "created_at": datetime.datetime(2026, 11, 27, 10, 0)}
        if "penguji" in sql:
            baris["penguji"] = "tester01"
        if "kesehatan" in sql:
            baris["kesehatan"] = "sah"
        return [_Baris(baris)]


import datetime  # noqa: E402


def _daftar_run(monkeypatch, pool):
    async def get_pool():
        return pool

    async def tenant(_p, _k):
        return {"tenant_id": 7}

    monkeypatch.setattr(r, "get_core_pool", get_pool)
    monkeypatch.setattr(r, "_resolve_tenant_atau_404", tenant)
    return asyncio.run(r.get_eval_runs("TST_01", limit=5, user=ADMIN))[0]


def test_daftar_run_menampilkan_penguji(monkeypatch):
    baris = _daftar_run(monkeypatch, PoolDaftarRun())
    assert baris["penguji"] == "tester01" and baris["dijalankan_oleh"] == "admin" and baris["kesehatan"] == "sah"


def test_daftar_run_turun_bertahap_bila_migrasi_belum_diterapkan(monkeypatch):
    sebagian = _daftar_run(monkeypatch, PoolDaftarRun(tanpa=("penguji",)))
    assert sebagian["penguji"] is None and sebagian["kesehatan"] == "sah"
    kosong = _daftar_run(monkeypatch, PoolDaftarRun(tanpa=("penguji", "kesehatan")))
    assert kosong["penguji"] is None and kosong["kesehatan"] is None and kosong["lulus"] == 29


def test_rincian_run_memuat_penguji(monkeypatch):
    baris = _baris_run(penguji="tester01")
    _rincian(monkeypatch, _Baris(baris))
    assert asyncio.run(r.get_eval_run_detail("TST_01", 9, user=ADMIN))["penguji"] == "tester01"


def test_endpoint_run_mencatat_akun_penguji_bukan_admin(monkeypatch):
    """Run dari halaman admin: dijalankan_oleh = admin, penguji = akun yang dipilih di dialog."""
    import types

    async def get_pool():
        return object()

    async def tenant(_p, _k):
        return {"tenant_id": 3}

    async def hak(_p, _k):
        return None

    async def ambil_penguji(_p, user_id, _k):
        return {"user_id": user_id, "username": "tester01", "role": "user"}

    async def jalankan(*_a, **_k):
        return {"total": 1, "lulus": 1, "gagal": [], "detail": [], "pelanggaran_verifier": 0, "pass_rate": 1.0}

    dicatat = {}

    async def mulai(_p, _tenant_id, **kw):  # review 3.7: run dicatat saat job dimulai
        dicatat.update(kw)
        return 5

    async def audit(*_a, **_k):
        return None

    import app.services.ai_entitlements as ent
    monkeypatch.setattr(ent, "check_ai_entitlement", hak)
    monkeypatch.setattr(r, "get_core_pool", get_pool)
    monkeypatch.setattr(r, "_resolve_tenant_atau_404", tenant)
    monkeypatch.setattr(r, "ambil_pengguna_eval", ambil_penguji)
    monkeypatch.setattr(r, "jalankan_eval", jalankan)
    monkeypatch.setattr("app.services.eval_job.mulai_run", mulai)
    monkeypatch.setattr(r, "_jadwalkan", lambda coro: coro.close())
    monkeypatch.setattr(r, "_audit", audit)
    monkeypatch.setattr(r, "get_tenant_pool_manager", lambda: types.SimpleNamespace())
    asyncio.run(r.run_eval("TST_01", tester_user_id=16, batas=1, user={"role": "admin", "user_id": 1, "username": "admin"}))
    assert dicatat == {"dijalankan_oleh": "admin", "penguji": "tester01"}


# --- updated_at hanya bergeser bila ISI kasus berubah ---------------------------------------------

def test_isi_berubah_hanya_untuk_pertanyaan_sql_dan_giliran(ubah):
    pool, _, _ = ubah(_kasus_lama(giliran_awal='["a"]'))
    _ubah(aktif=False)
    assert pool.isi_berubah is False            # menonaktifkan bukan perubahan isi
    _ubah(catatan="catatan baru")
    assert pool.isi_berubah is False            # catatan tidak mengubah arti kasus
    _ubah(pertanyaan="Berapa unit terjual 2025?")
    assert pool.isi_berubah is True
    _ubah(sql_harapan="SELECT 2")
    assert pool.isi_berubah is True
    _ubah(giliran_awal=["b"])
    assert pool.isi_berubah is True
    _ubah(giliran_awal=["a"])                   # sama dengan yang tersimpan
    assert pool.isi_berubah is False


def test_pertanyaan_sama_dengan_spasi_ujung_bukan_perubahan_isi(ubah):
    pool, _, _ = ubah(_kasus_lama())
    _ubah(pertanyaan="  Berapa unit 2025?  ")
    assert pool.isi_berubah is False


def test_rincian_run_memuat_rincian_kesehatan_termasuk_latensi(monkeypatch):
    # Review 3.20: penyebab status (teknis/generasi/latensi), jumlah kasus lambat, dan median durasi.
    import json
    from app.core.config import settings
    monkeypatch.setattr(settings, "chat_request_timeout_seconds", 300)
    kasus = [{"id": i, "pertanyaan": "q", "status": "persis", "durasi_s": 75 if i < 4 else 6} for i in range(10)]
    _rincian(monkeypatch, _baris_run(detail=json.dumps(kasus)))
    rincian = asyncio.run(r.get_eval_run_detail("TST_01", 9, user=ADMIN))["kesehatan_rincian"]
    assert rincian["penyebab"] == ["latensi"] and rincian["lambat"] == 4 and rincian["batas_lambat"] == 3
    assert rincian["median_durasi_s"] == 6 and rincian["ambang_lambat_detik"] == 60
    _rincian(monkeypatch, _baris_run(detail="rusak{"))
    assert asyncio.run(r.get_eval_run_detail("TST_01", 9, user=ADMIN))["kesehatan_rincian"] is None


def _tolak_skema(*_):
    from app.services.chat_pipeline import VerifierDitolak
    raise VerifierDitolak({"ok": False, "gate": "skema", "reason": "tabel_diizinkan tidak cocok dengan skema tenant"})


def test_skema_tenant_tidak_bisa_dipakai_422_bukan_500(pratinjau, lingkungan, monkeypatch):
    """LCL_CH_02 9 Des 2026: VerifierDitolak dari penyusunan skema lolos sebagai 500 tanpa alasan."""
    monkeypatch.setattr(r, "verifikasi_sql_harapan", _tolak_skema)
    with pytest.raises(HTTPException) as e:
        _pratinjau("SELECT 1")
    assert e.value.status_code == 422 and e.value.detail["gate"] == "skema"
    with pytest.raises(HTTPException) as e:
        _tambah(pertanyaan="Berapa?", sql_harapan="SELECT 1")
    assert e.value.status_code == 422 and lingkungan[0].insert is None


def test_sql_acuan_skema_besar_tanpa_allowlist_tetap_diverifikasi(monkeypatch):
    """Ambang 150 tabel membatasi prompt model, bukan SQL acuan admin; tabel dilarang tetap ditolak."""
    import app.services.eval_runner as er
    monkeypatch.setattr(er, "validate_snapshot", lambda *_: None)
    tabel = {f"t{i}": {"columns": [{"name": "id"}]} for i in range(200)}
    tenant = {"schema_config_json": {"tables": tabel}, "knowledge_base": {"tabel_dilarang": ["t1"]}}
    assert er.verifikasi_sql_harapan(tenant, "SELECT id FROM t5")["ok"]
    assert not er.verifikasi_sql_harapan(tenant, "SELECT id FROM t1")["ok"]
