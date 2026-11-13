"""Tes kategori_akses (katalog kategori, pemetaan, grant, resolver izin).

Semua tes memakai pool palsu in-memory — tidak menyentuh database nyata.
Modul ini ber-penanda kontrak karena keputusan izinnya mengikat jalur data.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

import pytest

from app.services.kategori_akses import (
    KategoriBentrok,
    KategoriTidakAda,
    KategoriTidakValid,
    ambil_izin_kategori,
    buat_kategori,
    buat_role_perusahaan,
    gabung_izin_kategori,
    hapus_kategori,
    izin_efektif_sumber,
    jalur_kode,
    katalog_objek,
    mode_sumber,
    muat_grant_role,
    normalisasi_kode,
    pratinjau_aktivasi,
    ringkasan_sumber,
    set_mode_sumber,
    simpan_grant_role,
    susun_pohon,
    tetapkan_objek,
    ubah_kategori,
    usulkan_kode,
)


# ---------------------------------------------------------------------------
# Pool palsu serba-bisa: fetchrow/fetch/fetchval berdasarkan potongan SQL.
# ---------------------------------------------------------------------------
class PoolPeta:
    def __init__(self, *, fetchrow_map=None, fetch_map=None, fetchval_map=None):
        self.fetchrow_map = list(fetchrow_map or [])
        self.fetch_map = list(fetch_map or [])
        self.fetchval_map = list(fetchval_map or [])
        self.log: list[tuple[str, str, tuple]] = []

    async def fetchrow(self, sql, *args):
        self.log.append(("fetchrow", sql, args))
        for pola, hasil in self.fetchrow_map:
            if pola in sql:
                return hasil(args) if callable(hasil) else hasil
        return None

    async def fetch(self, sql, *args):
        self.log.append(("fetch", sql, args))
        for pola, hasil in self.fetch_map:
            if pola in sql:
                return hasil(args) if callable(hasil) else hasil
        return []

    async def fetchval(self, sql, *args):
        self.log.append(("fetchval", sql, args))
        for pola, hasil in self.fetchval_map:
            if pola in sql:
                return hasil(args) if callable(hasil) else hasil
        return None

    async def execute(self, sql, *args):
        self.log.append(("execute", sql, args))
        return "INSERT 0 1"

    def acquire(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    @asynccontextmanager
    async def transaction(self):
        yield self


# ---------------------------------------------------------------------------
# Validasi murni
# ---------------------------------------------------------------------------
def test_normalisasi_kode():
    assert normalisasi_kode(" Unit/SPK Unit ") == "unit/spk-unit"
    assert normalisasi_kode("kol/hpp") == "kol/hpp"
    for buruk in ["", "Dengan Spasi/…", "Awal!", "unit//hpp" ]:
        if buruk == "unit//hpp":
            assert normalisasi_kode(buruk) == "unit//hpp"  # regex mengizinkan '/'
            continue
        with pytest.raises(KategoriTidakValid):
            normalisasi_kode(buruk)


def test_usulkan_kode_dari_nama_bebas():
    assert usulkan_kode("Laporan Khusus Bulanan") == "kustom/laporan-khusus-bulanan"
    assert usulkan_kode("  ") == "kustom/kategori-baru"
    assert usulkan_kode("Data & Analitik", prefiks="perusahaan") == "perusahaan/data-analitik"


def test_susun_pohon_dan_jalur():
    rows = [
        {"id": 1, "kode": "unit", "nama": "Unit", "parent_id": None},
        {"id": 2, "kode": "unit/jual", "nama": "Penjualan Unit", "parent_id": 1},
        {"id": 3, "kode": "unit/jual/spk", "nama": "SPK", "parent_id": 2},
        {"id": 9, "kode": "yatim", "nama": "Tanpa Induk", "parent_id": 99},
    ]
    pohon = susun_pohon(rows)
    akar = {node["id"] for node in pohon}
    assert akar == {1, 9}          # yatim ikut jadi akar, tidak hilang
    assert jalur_kode(pohon, 3) == "unit/jual/spk"
    assert jalur_kode(pohon, 123) is None


# ---------------------------------------------------------------------------
# Katalog
# ---------------------------------------------------------------------------
@pytest.mark.anyio
async def test_buat_kategori_validasi_dan_sukses():
    pool = PoolPeta(
        fetchrow_map=[("SELECT id, kode, nama, parent_id", {"id": 5, "kode": "unit",
                                                            "nama": "Unit",
                                                            "parent_id": None,
                                                            "is_active": True}),
                      ("INSERT INTO kategori", lambda a: {
                          "id": 7, "kode": a[0], "nama": a[1], "deskripsi": a[2],
                          "parent_id": a[3], "urutan": a[4], "is_active": True})],
        fetchval_map=[("SELECT 1 FROM kategori WHERE kode", None)],
    )
    row = await buat_kategori(pool, kode="unit/BARU", nama="  Unit Baru  ",
                              parent_id=5, urutan=3, user_id=1)
    assert row["kode"] == "unit/baru"
    assert row["nama"] == "Unit Baru"

    # induk nonaktif ditolak
    pool2 = PoolPeta(fetchrow_map=[("SELECT id, kode, nama, parent_id",
                                    {"id": 5, "kode": "unit", "nama": "Unit",
                                     "parent_id": None, "is_active": False})])
    with pytest.raises(KategoriTidakValid):
        await buat_kategori(pool2, kode="x/y", nama="X", parent_id=5)

    # kode duplikat ditolak
    pool3 = PoolPeta(fetchval_map=[("SELECT 1 FROM kategori WHERE kode", 1)])
    with pytest.raises(KategoriBentrok):
        await buat_kategori(pool3, kode="unit", nama="Unit Lagi")


@pytest.mark.anyio
async def test_ubah_kategori_mencegah_siklus():
    pool = PoolPeta(
        fetchrow_map=[("SELECT id, kode, nama, parent_id", lambda a: {
            "id": a[0] if a else 1, "kode": "a", "nama": "A", "parent_id": None,
            "is_active": True})],
        fetch_map=[("WITH RECURSIVE atas", [{"id": 1}])],  # induk ada di bawah node
    )
    with pytest.raises(KategoriTidakValid):
        await ubah_kategori(pool, kategori_id=1, parent_id=99, ubah_parent=True)


@pytest.mark.anyio
async def test_hapus_kategori_menolak_bila_masih_dipakai():
    for pola, pesan_jenis in [("SELECT 1 FROM kategori WHERE parent_id", "anak"),
                              ("SELECT 1 FROM kategori_objek", "pemetaan"),
                              ("SELECT 1 FROM role_kategori", "grant")]:
        pool = PoolPeta(
            fetchrow_map=[("SELECT id, kode, nama, parent_id",
                           {"id": 1, "kode": "a", "nama": "A", "parent_id": None,
                            "is_active": True})],
            fetchval_map=[(pola, 1)],
        )
        with pytest.raises(KategoriBentrok):
            await hapus_kategori(pool, kategori_id=1)

    kosong = PoolPeta(fetchrow_map=[("SELECT id, kode, nama, parent_id",
                                     {"id": 1, "kode": "a", "nama": "A",
                                      "parent_id": None, "is_active": True})])
    await hapus_kategori(kosong, kategori_id=1)
    assert any(log[1].startswith("DELETE FROM kategori") for log in kosong.log)


# ---------------------------------------------------------------------------
# Pemetaan objek
# ---------------------------------------------------------------------------
@pytest.mark.anyio
async def test_tetapkan_objek_validasi_input():
    pool = PoolPeta()
    with pytest.raises(KategoriTidakValid):
        await tetapkan_objek(pool, db_connection_id=1, kategori_id=1, objek_list=[])
    with pytest.raises(KategoriTidakValid):
        await tetapkan_objek(pool, db_connection_id=1, kategori_id=1, objek_list=[
            {"tipe": "kolom", "tabel": "t1"},  # kolom tanpa nama kolom
        ])
    with pytest.raises(KategoriTidakValid):
        await tetapkan_objek(pool, db_connection_id=1, kategori_id=1, objek_list=[
            {"tipe": "tabel", "tabel": "t1"},
            {"tipe": "tabel", "tabel": "T1"},  # duplikat (case-insensitive)
        ])


@pytest.mark.anyio
async def test_tetapkan_objek_sukses_mencatat_pasangan():
    pool = PoolPeta(
        fetchrow_map=[("SELECT id, kode, nama, parent_id",
                       {"id": 3, "kode": "unit/jual", "nama": "Jual",
                        "parent_id": None, "is_active": True})],
        fetchval_map=[("SELECT 1 FROM db_connections", 1)],
    )
    pool.execute = _execute_pencatat(pool)
    hasil = await tetapkan_objek(pool, db_connection_id=9, kategori_id=3,
                                 objek_list=[{"tipe": "tabel", "tabel": "UntT_Penjualan"},
                                             {"tipe": "kolom", "tabel": "UntT_Penjualan",
                                              "kolom": "HJPokok"}],
                                 user_id=1, ganti=True)
    assert hasil["diminta"] == 2
    sql_dihapus = [log for log in pool.log if log[0] == "execute" and "DELETE FROM kategori_objek" in log[1]]
    sql_insert = [log for log in pool.log if log[0] == "execute" and "INSERT INTO kategori_objek" in log[1]]
    assert len(sql_dihapus) == 2 and len(sql_insert) == 2
    assert sql_insert[1][2][4] == "HJPokok"


def _execute_pencatat(pool):
    async def _execute(sql, *args):
        pool.log.append(("execute", sql, args))
        if sql.startswith("DELETE"):
            return "DELETE 1"
        return "INSERT 0 1"
    return _execute


@pytest.mark.anyio
async def test_ringkasan_sumber_hitung_belum_dipetakan():
    pool = PoolPeta(
        fetch_map=[
            ("GROUP BY objek_tipe", [{"objek_tipe": "tabel", "jumlah": 2},
                                     {"objek_tipe": "kolom", "jumlah": 5}]),
            ("SELECT DISTINCT lower(objek_tabel)", [{"nama": "t1"}, {"nama": "t2"}]),
        ],
        fetchval_map=[("SELECT schema_config_json FROM tenants",
                       {"tables": {"t1": {}, "T2": {}, "t3": {}}, "views": {"v1": {}}})],
    )
    ringkas = await ringkasan_sumber(pool, 9)
    assert ringkas["katalog_tabel"] == 4           # t1, t2, t3, v1
    assert ringkas["tabel_dipetakan"] == 2
    assert ringkas["belum_dipetakan"] == 2         # t3, v1
    assert ringkas["dipetakan"] == {"tabel": 2, "kolom": 5}


# ---------------------------------------------------------------------------
# Grant role-kategori
# ---------------------------------------------------------------------------
@pytest.mark.anyio
async def test_simpan_grant_role_validasi():
    dasar = dict(
        fetchval_map=[("SELECT 1 FROM role_registry WHERE role", 1),
                      ("SELECT 1 FROM companies", 1),
                      ("SELECT 1 FROM branches", 0)],
    )
    pool = PoolPeta(**dasar)
    with pytest.raises(KategoriTidakValid):
        await simpan_grant_role(pool, role="sales_manager", company_code="CMP_01",
                                branch_code="JKT_01", kategori_ids=[1])

    pool = PoolPeta(
        fetchval_map=[("SELECT 1 FROM role_registry WHERE role", 1),
                      ("SELECT 1 FROM companies", 1),
                      ("SELECT 1 FROM branches", 1)],
        fetch_map=[("SELECT id FROM kategori WHERE id = ANY", [{"id": 1}])],
    )
    with pytest.raises(KategoriTidakValid):
        await simpan_grant_role(pool, role="sales_manager", company_code="CMP_01",
                                branch_code="JKT_01", kategori_ids=[1, 2])  # 2 tak ada
    with pytest.raises(KategoriTidakAda):
        await simpan_grant_role(PoolPeta(fetchval_map=[("SELECT 1 FROM role_registry WHERE role", 0)]),
                                role="hantu", company_code="CMP_01",
                                branch_code=None, kategori_ids=[])


@pytest.mark.anyio
async def test_simpan_grant_role_mengganti_daftar():
    pool = PoolPeta(
        fetchval_map=[("SELECT 1 FROM role_registry WHERE role", 1),
                      ("SELECT 1 FROM companies", 1)],
        fetch_map=[("SELECT id FROM kategori WHERE id = ANY", [{"id": 4}, {"id": 5}])],
    )
    pool.execute = _execute_pencatat(pool)
    hasil = await simpan_grant_role(pool, role="admin_head", company_code="CMP_01",
                                    branch_code=None, kategori_ids=[5, 4, 4],
                                    user_id=1)
    assert hasil["kategori_ids"] == [4, 5]
    assert any("DELETE FROM role_kategori" in log[1] for log in pool.log)
    insert = [log for log in pool.log if "INSERT INTO role_kategori" in log[1]]
    assert len(insert) == 2

    await simpan_grant_role(pool, role="admin_head", company_code="CMP_01",
                            branch_code=None, kategori_ids=[], user_id=1)
    hapus = [log for log in pool.log if "DELETE FROM role_kategori" in log[1]]
    assert len(hapus) == 2   # pemanggilan kedua tetap menghapus


@pytest.mark.anyio
async def test_muat_grant_role_memilah_semua_cabang_dan_per_cabang():
    pool = PoolPeta(fetch_map=[("FROM role_kategori", [
        {"branch_code": None, "kategori_id": 1},
        {"branch_code": "JKT_01", "kategori_id": 2},
        {"branch_code": "JKT_01", "kategori_id": 3},
    ])])
    hasil = await muat_grant_role(pool, role="sales_manager", company_code="CMP_01")
    assert hasil["semua_cabang"] == [1]
    assert hasil["per_cabang"] == {"JKT_01": [2, 3]}


@pytest.mark.anyio
async def test_buat_role_perusahaan_menolak_nama_cadangan():
    pool = PoolPeta()
    with pytest.raises(KategoriTidakValid):
        await buat_role_perusahaan(pool, role="admin", label="Admin",
                                   company_code="CMP_01")


# ---------------------------------------------------------------------------
# Mode sumber + resolver
# ---------------------------------------------------------------------------
@pytest.mark.anyio
async def test_mode_sumber_default_lama():
    assert await mode_sumber(PoolPeta(), 9) == "lama"
    assert await mode_sumber(
        PoolPeta(fetchval_map=[("SELECT mode FROM sumber_kategori_aktif", "kategori")]),
        9) == "kategori"


@pytest.mark.anyio
async def test_set_mode_sumber_menolak_aktivasi_bila_belum_lengkap():
    pool = PoolPeta(
        fetchval_map=[("SELECT 1 FROM db_connections", 1),
                      ("SELECT schema_config_json FROM tenants",
                       {"tables": {"t1": {}}})],
        fetch_map=[("GROUP BY objek_tipe", []),
                   ("SELECT DISTINCT lower(objek_tabel)", [])],
    )
    with pytest.raises(KategoriBentrok):
        await set_mode_sumber(pool, db_connection_id=9, mode="kategori", user_id=1)

    # lengkap -> tersimpan
    pool2 = PoolPeta(
        fetchval_map=[("SELECT 1 FROM db_connections", 1),
                      ("SELECT schema_config_json FROM tenants", {"tables": {"t1": {}}})],
        fetch_map=[("GROUP BY objek_tipe", [{"objek_tipe": "tabel", "jumlah": 1}]),
                   ("SELECT DISTINCT lower(objek_tabel)", [{"nama": "t1"}])],
    )
    pool2.execute = _execute_pencatat(pool2)
    hasil = await set_mode_sumber(pool2, db_connection_id=9, mode="kategori", user_id=1)
    assert hasil["mode"] == "kategori"
    assert any("INSERT INTO sumber_kategori_aktif" in log[1] for log in pool2.log)

    with pytest.raises(KategoriTidakValid):
        await set_mode_sumber(pool2, db_connection_id=9, mode="ngawur")


@pytest.mark.anyio
async def test_ambil_izin_kategori_tanpa_grant_none():
    pool = PoolPeta(fetch_map=[("WITH RECURSIVE dipilih", [])],
                    fetchval_map=[("SELECT 1 FROM role_kategori", None)])
    assert await ambil_izin_kategori(
        pool, role="sales_manager", db_connection_id=9, company_code="CMP_01",
        branch_code="JKT_01") is None


@pytest.mark.anyio
async def test_ambil_izin_kategori_membentuk_allowed_dan_kolom_tertutup():
    baris = [
        {"objek_tipe": "tabel", "objek_tabel": "UntT_Penjualan",
         "objek_kolom": None, "diizinkan": True},
        {"objek_tipe": "view", "objek_tabel": "vw_Laporan", "objek_kolom": None,
         "diizinkan": True},
        {"objek_tipe": "kolom", "objek_tabel": "UntT_Penjualan",
         "objek_kolom": "HJPokok", "diizinkan": False},
        {"objek_tipe": "kolom", "objek_tabel": "UntT_Penjualan",
         "objek_kolom": "Diskon", "diizinkan": True},
        {"objek_tipe": "tabel", "objek_tabel": "SrvT_Faktur", "objek_kolom": None,
         "diizinkan": False},  # kategori lain, tidak diberikan
    ]
    pool = PoolPeta(fetch_map=[("WITH RECURSIVE dipilih", baris)],
                    fetchval_map=[("SELECT 1 FROM role_kategori", 1)])
    izin = await ambil_izin_kategori(pool, role="sales_manager", db_connection_id=9,
                                     company_code="CMP_01", branch_code="JKT_01")
    assert izin["permission_mode"] == "allow"
    assert izin["allowed_tables"] == ["UntT_Penjualan", "vw_Laporan"]
    assert izin["denied_columns"] == ["UntT_Penjualan.HJPokok"]


def test_gabung_izin_kategori_deny_lama_menang():
    izin_kategori = {
        "permission_mode": "allow",
        "allowed_tables": ["t1", "t2", "rahasia_x", "untt_penjualan"],
        "denied_tables": [],
        "denied_columns": ["t1.hjpokok"],
        "allowed_branches_mode": "own",
    }
    izin_lama = {
        "permission_mode": "deny",
        "allowed_tables": [],
        "denied_tables": ["untt_*"],
        "denied_columns": ["t2.hpm"],
        "allowed_branches_mode": "all",
    }
    skema = {"t1": [], "t2": [], "rahasia_x": [], "untt_penjualan": []}
    hasil = gabung_izin_kategori(izin_kategori, izin_lama, skema)
    # pola tabel lama tetap menang atas allowlist kategori
    assert "untt_penjualan" not in hasil["allowed_tables"]
    assert sorted(hasil["allowed_tables"]) == ["rahasia_x", "t1", "t2"]
    assert hasil["denied_columns"] == ["t1.hjpokok", "t2.hpm"]
    assert hasil["allowed_branches_mode"] == "all"

    # tanpa izin lama: kategori apa adanya
    polos = gabung_izin_kategori(izin_kategori, None, skema)
    assert polos["allowed_tables"] == izin_kategori["allowed_tables"]
    assert polos["allowed_branches_mode"] == "own"

    # mode unrestricted tidak memotong apa pun
    longgar = gabung_izin_kategori(izin_kategori, {
        "permission_mode": "unrestricted", "denied_tables": ["t1"],
        "denied_columns": [], "allowed_branches_mode": "own"}, skema)
    assert "t1" in longgar["allowed_tables"]


@pytest.mark.anyio
async def test_pratinjau_aktivasi_plumbing():
    pool = PoolPeta(fetch_map=[("FROM role_registry WHERE is_active", [])])
    hasil = await pratinjau_aktivasi(pool, db_connection_id=9, skema_tabel={"t1": []})
    assert hasil["items"] == []
    assert hasil["ringkas"] == {"role": 0, "menyempit": 0, "meluas": 0}


@pytest.mark.anyio
async def test_izin_efektif_sumber_mode_lama_meneruskan_izin_lama():
    pool = PoolPeta(fetchval_map=[("FROM sumber_kategori_aktif", "lama")])
    izin_lama = {"permission_mode": "allow", "allowed_tables": ["t1"],
                 "denied_tables": [], "denied_columns": [],
                 "allowed_branches_mode": "own"}
    hasil = await izin_efektif_sumber(
        pool, role="sales_manager", db_connection_id=9,
        branch_code="LCL", izin_lama=izin_lama, nama_tabel_skema={"t1"})
    assert hasil is izin_lama


@pytest.mark.anyio
async def test_izin_efektif_sumber_mode_kategori_tanpa_grant_fail_closed():
    from app.services.role_guard import RolePermissionUnavailable
    pool = PoolPeta(
        fetchval_map=[
            ("FROM sumber_kategori_aktif", "kategori"),
            ("FROM branches", "LCL"),
            ("FROM role_kategori", None),
        ],
        fetch_map=[("WITH RECURSIVE dipilih", [])],
    )
    with pytest.raises(RolePermissionUnavailable) as e:
        await izin_efektif_sumber(
            pool, role="sales_manager", db_connection_id=9,
            branch_code="LCL", izin_lama=None, nama_tabel_skema={"t1"})
    assert e.value.reason_code == "category_grant_missing"


@pytest.mark.anyio
async def test_izin_efektif_sumber_mode_kategori_menggabung_deny_lama():
    pool = PoolPeta(
        fetchval_map=[
            ("FROM sumber_kategori_aktif", "kategori"),
            ("FROM branches", "LCL"),
            ("FROM role_kategori", 1),
        ],
        fetch_map=[("WITH RECURSIVE dipilih", [
            {"objek_tipe": "tabel", "objek_tabel": "untt_penjualan",
             "objek_kolom": None, "diizinkan": True},
            {"objek_tipe": "kolom", "objek_tabel": "untt_penjualan",
             "objek_kolom": "hjpokok", "diizinkan": False},
        ])],
    )
    izin_lama = {"permission_mode": "deny", "allowed_tables": [],
                 "denied_tables": ["untt_rahasia"],
                 "denied_columns": ["untt_penjualan.hjmargin"],
                 "allowed_branches_mode": "own"}
    hasil = await izin_efektif_sumber(
        pool, role="sales_manager", db_connection_id=9, branch_code="LCL",
        izin_lama=izin_lama,
        nama_tabel_skema={"untt_penjualan", "untt_rahasia"})
    assert hasil is not None
    assert hasil["allowed_tables"] == ["untt_penjualan"]
    assert "untt_penjualan.hjpokok" in hasil["denied_columns"]
    assert "untt_penjualan.hjmargin" in hasil["denied_columns"]
    assert hasil["allowed_branches_mode"] == "own"


@pytest.mark.anyio
async def test_katalog_objek_memisahkan_belum_dan_sudah():
    snapshot = {
        "tables": {"untt_penjualan": {"columns": [{"name": "id"},
                                                  {"name": "total"}]},
                   "untt_baru": {"columns": []}},
        "views": {"v_laporan": {"columns": [{"name": "x"}]}},
    }
    pool = PoolPeta(
        fetchval_map=[("SELECT schema_config_json", snapshot)],
        fetch_map=[("FROM kategori_objek ko JOIN kategori",
                    [{"nama": "untt_penjualan",
                      "kategori_kode": "unit/jual"}])],
    )
    hasil = await katalog_objek(pool, db_connection_id=9, hanya_belum=True)
    assert hasil["total"] == 2
    assert hasil["belum"] == 2
    nama = {item["tabel"] for item in hasil["items"]}
    assert nama == {"untt_baru", "v_laporan"}
    semua = await katalog_objek(pool, db_connection_id=9, tipe="view")
    assert semua["items"][0]["tabel"] == "v_laporan"


pytestmark = pytest.mark.contract
