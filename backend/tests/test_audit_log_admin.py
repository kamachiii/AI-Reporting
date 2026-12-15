"""Endpoint Tindakan Admin + penanda insiden pada detail, dengan pool palsu yang merekam SQL + parameter."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
import sqlglot
from fastapi.testclient import TestClient

from app.core.security import require_platform_admin
from app.main import app
from app.services import audit_kelas
from app.services import audit_log_admin as svc
from app.services import audit_log_data
from tests.test_admin_dua_tingkat import _token, pool_guard  # noqa: F401  (fixture guard asli, pool tiruan)

WAKTU = datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc)
KOSONG = dict(page=1, per_page=20)


def _row(prompt="[user-create] budi", aksi="user-create", kategori="admin", log_id=5, objek=None, **extra):
    return {"id": log_id, "created_at": WAKTU, "user_id": 1, "user_name": "root", "branch_code": "GLOBAL",
            "aksi": aksi, "objek": objek, "kategori": kategori, "prompt_text": prompt, "status": "success",
            "result_status": "success", "error_message": None, **extra}


def _pool(rows=(), total=None):
    rows = list(rows)
    return MagicMock(fetchval=AsyncMock(return_value=len(rows) if total is None else total),
                     fetch=AsyncMock(return_value=rows), fetchrow=AsyncMock(return_value=None))


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def klien(monkeypatch):
    pool = _pool()
    monkeypatch.setattr("app.routers.admin.audit_logs_turunan.get_core_pool", AsyncMock(return_value=pool))
    app.dependency_overrides[require_platform_admin] = lambda: {"role": "admin", "user_id": 1}
    try:
        yield TestClient(app), pool
    finally:
        app.dependency_overrides.pop(require_platform_admin, None)


@pytest.mark.anyio
async def test_hanya_kelas_admin():
    pool = _pool([_row()])
    hasil = await svc.cari_admin(pool, **KOSONG)
    assert hasil["total"] == 1 and hasil["page"] == 1 and hasil["per_page"] == 20
    sql = pool.fetch.call_args.args[0]
    hitung = pool.fetchval.call_args.args[0]
    assert f"{audit_kelas.ekspresi_kelas_sql('al')} = 'admin'" in sql and "al.kelas = 'admin'" in sql
    # LEFT JOIN (bukan JOIN dari tabel anak): log admin yang baris anaknya gagal tertulis tidak boleh hilang
    assert "FROM audit_logs al LEFT JOIN audit_tindakan_admin ta ON ta.audit_id = al.id" in sql
    assert "LEFT JOIN users u ON u.id = al.user_id" in sql
    assert "ai_json_filter" not in sql and "ai_json_filter" not in hitung
    # kelas tetap admin: tidak ada parameter `sumber`, dan COUNT/data berbagi FROM + WHERE yang sama
    assert pool.fetchval.call_args.args[1:] == ()
    assert sql.split(" FROM ", 1)[1].split(" ORDER BY")[0] == hitung.split(" FROM ", 1)[1]
    sqlglot.parse_one(sql.replace("$", ":p"), read="postgres")
    assert "COALESCE(ta.aksi, al.kategori) AS aksi" in sql and "ta.objek AS objek" in sql


def test_objek_membuang_awalan_aksi():
    assert svc.objek_dari("[user-create] budi") == "budi"
    assert svc.objek_dari("[tenant-update] TST 01") == "TST 01"
    assert svc.objek_dari("[user-create] [x] y") == "[x] y"  # hanya awalan pertama
    assert svc.objek_dari("budi") == "budi"  # tanpa awalan: apa adanya
    assert svc.objek_dari("[tanpa-spasi]budi") == "[tanpa-spasi]budi"
    assert svc.objek_dari("[aksi saja]") == ""
    assert svc.objek_dari("") == "" and svc.objek_dari(None) is None
    assert svc.objek_dari(123) is None


@pytest.mark.anyio
async def test_baris_memuat_aksi_objek_dan_status():
    pool = _pool([_row(error_message=None), _row(prompt="tanpa awalan", aksi=None, kategori="admin", log_id=6)])
    satu, dua = (await svc.cari_admin(pool, **KOSONG))["data"]
    assert satu == {"id": 5, "created_at": WAKTU, "user_id": 1, "user_name": "root", "branch_code": "GLOBAL",
                    "aksi": "user-create", "objek": "budi", "status": "success", "result_status": "success",
                    "error_message": None}
    assert dua["objek"] == "tanpa awalan" and dua["aksi"] == "admin"


@pytest.mark.anyio
async def test_objek_dari_tabel_anak_mengalahkan_prompt_dan_kosong_jatuh_ke_prompt():
    pool = _pool([_row(objek="dari-anak"), _row(objek=None, log_id=6), _row(objek="", prompt="[x] y", log_id=7),
                  _row(objek=None, prompt=None, log_id=8)])
    satu, dua, tiga, empat = (await svc.cari_admin(pool, **KOSONG))["data"]
    assert satu["objek"] == "dari-anak"        # kolom `ta.objek` dipakai apa adanya
    assert dua["objek"] == "budi"              # tanpa baris anak: turunan dari prompt_text
    assert tiga["objek"] == ""                 # objek kosong yang sah tidak diganti
    assert empat["objek"] is None              # tanpa keduanya


@pytest.mark.anyio
async def test_log_admin_tanpa_aksi_memakai_kategori():
    pool = _pool([_row(aksi=None, kategori="company_admin_assignment", prompt="[company-admin-granted] u1"),
                  _row(aksi="", kategori="platform_admin_registry", prompt=None),
                  _row(aksi=7, kategori="role_scope_configuration", prompt="[x] y")])
    pertama, kedua, ketiga = (await svc.cari_admin(pool, **KOSONG))["data"]
    assert pertama["aksi"] == "company_admin_assignment" and pertama["objek"] == "u1"
    assert kedua["aksi"] == "platform_admin_registry" and kedua["objek"] is None
    assert ketiga["aksi"] == "role_scope_configuration"  # aksi bukan teks: dianggap tidak ada
    # filter `aksi` memakai ekspresi yang sama dengan tampilan: kunci aksi, kosong -> kategori
    await svc.cari_admin(pool, aksi=["user-create"], **KOSONG)
    sql, *params = pool.fetchval.call_args.args
    assert f"COALESCE(ta.aksi, {audit_kelas.ekspresi_kategori_sql('al')}) = ANY($1::text[])" in sql
    assert params == [["user-create"]]


@pytest.mark.anyio
async def test_baris_buruk_tidak_galat():
    pool = _pool([_row(prompt=None, aksi=None, kategori=None, user_name=None, branch_code=None)])
    baris = (await svc.cari_admin(pool, **KOSONG))["data"][0]
    assert baris["objek"] is None and baris["aksi"] is None and baris["user_name"] is None


@pytest.mark.anyio
async def test_filter_terikat_parameter_dan_q_escape():
    pool = _pool([], total=0)
    await svc.cari_admin(pool, q="50%_", aksi=["user-create", "tenant-delete"], result_status=["error"],
                         branch_code="GLOBAL", **KOSONG)
    sql, *params = pool.fetchval.call_args.args
    assert params == ["GLOBAL", "%50\\%\\_%", ["user-create", "tenant-delete"], ["error"]]
    assert "al.branch_code = $1" in sql and "ILIKE $2" in sql
    assert "= ANY($3::text[])" in sql and "= ANY($4::text[])" in sql
    assert "user-create" not in sql and "50%" not in sql
    assert "COALESCE(ta.aksi, al.kategori) ILIKE $2" in sql  # q ikut mencari di aksi
    assert "CASE WHEN status" not in sql  # klasifikasi hasil memakai alias `al.`


@pytest.mark.anyio
async def test_halaman_lewat_total_kosong():
    pool = _pool([], total=3)
    hasil = await svc.cari_admin(pool, page=9, per_page=10)
    assert hasil == {"data": [], "total": 3, "page": 9, "per_page": 10}
    assert pool.fetch.call_args.args[-2:] == (10, 80)
    assert "LIMIT $1 OFFSET $2" in pool.fetch.call_args.args[0]


@pytest.mark.anyio
async def test_sort_by_tidak_valid_ditolak_dan_urutan_whitelist():
    from app.services.galat_domain import PermintaanDitolak
    for nilai in ("al.id; DROP TABLE x", "durasi", "user_name"):
        with pytest.raises(PermintaanDitolak):
            await svc.cari_admin(_pool(), sort_by=nilai, **KOSONG)
    pool = _pool()
    await svc.cari_admin(pool, sort_by="created_at", sort_dir="asc", **KOSONG)
    assert "ORDER BY al.created_at ASC, al.id DESC" in pool.fetch.call_args.args[0]


def test_filter_tidak_valid_422_dan_respons_endpoint(klien):
    client, pool = klien
    for qs in ("result_status=ngawur", "per_page=5", "period=abc"):
        assert client.get(f"/admin/audit-logs/admin?{qs}").status_code == 422, qs
    assert client.get("/admin/audit-logs/admin?sort_by=nama").status_code == 400
    assert client.get("/admin/audit-logs/admin?period=custom&date_from=2026-12-02&date_to=2026-12-01").status_code == 400
    pool.fetch.reset_mock()
    pool.fetch.return_value = [_row()]
    pool.fetchval.return_value = 1
    res = client.get("/admin/audit-logs/admin?aksi=user-create&aksi=%20user-create%20&result_status=success")
    assert res.status_code == 200, res.text
    isi = res.json()
    assert isi["total"] == 1 and isi["data"][0]["objek"] == "budi" and isi["data"][0]["id"] == 5
    assert isi["data"][0]["created_at"].startswith("2026-12-01")
    assert pool.fetchval.call_args.args[1:] == (["user-create"], ["success"])  # dibersihkan dan tanpa duplikat


def test_tidak_ditelan_rute_audit_id_dan_rute_lain_tetap_hidup(klien):
    client, pool = klien
    assert client.get("/admin/audit-logs/admin").status_code == 200
    assert client.get("/admin/audit-logs/abc").status_code == 422  # {audit_id} bertipe angka tetap hidup


@pytest.mark.anyio
async def test_detail_memuat_insiden_bila_ada_dan_none_bila_tidak():
    log = {"id": 789, "status": "error", "ai_json_filter": None, "generated_sql": None}
    pool = MagicMock(fetchrow=AsyncMock(side_effect=[log, {"id": 12, "status": "open"}]))
    detail = await audit_log_data.detail_log(pool, 789)
    assert detail["insiden"] == {"id": 12, "status": "open"} and detail["id"] == 789
    sql, *params = pool.fetchrow.call_args_list[1].args
    assert "FROM admin_error_incidents WHERE last_audit_id = $1" in sql
    assert "ORDER BY last_seen_at DESC LIMIT 1" in sql and params == [789]
    assert pool.fetchrow.await_count == 2  # satu pencarian murah, bukan per kolom/per baris

    pool = MagicMock(fetchrow=AsyncMock(side_effect=[log, None]))
    assert (await audit_log_data.detail_log(pool, 789))["insiden"] is None


@pytest.mark.anyio
async def test_detail_tidak_ditemukan_tidak_mencari_insiden():
    from app.services.galat_domain import TidakDitemukan
    pool = MagicMock(fetchrow=AsyncMock(return_value=None))
    with pytest.raises(TidakDitemukan):
        await audit_log_data.detail_log(pool, 1)
    assert pool.fetchrow.await_count == 1


@pytest.fixture
def jalur_guard(monkeypatch, pool_guard):
    pool = _pool()
    monkeypatch.setattr("app.routers.admin.audit_logs_turunan.get_core_pool", AsyncMock(return_value=pool))
    app.dependency_overrides.clear()
    return TestClient(app), {"Authorization": f"Bearer {_token(7)}"}, pool_guard


def test_tanpa_token_ditolak_dan_admin_perusahaan_403(jalur_guard):
    client, header, pool_guard = jalur_guard
    assert client.get("/admin/audit-logs/admin").status_code in (401, 403)
    pool_guard({"role": "user", "is_active": True, "platform_admin": False, "companies": ["LCL"]})
    assert client.get("/admin/audit-logs/admin", headers=header).status_code == 403
    pool_guard({"role": "user", "is_active": True, "platform_admin": True, "companies": []})
    assert client.get("/admin/audit-logs/admin", headers=header).status_code == 200


@pytest.mark.anyio
async def test_objek_dan_kelas_cocok_dengan_yang_ditulis_audit_admin(monkeypatch):
    # Penulis (`admin_audit`) menulis `[aksi] target` dengan kategori admin; pembaca harus mengembalikan target.
    from app.services import admin_audit
    ditulis = []

    async def tulis(pool, **kw):
        ditulis.append(kw)
    monkeypatch.setattr(admin_audit, "tulis_audit", tulis)
    await admin_audit.catat_admin(object(), {"user_id": 1}, "tenant-update", "TST_01 baru")
    kw = ditulis[0]
    assert svc.objek_dari(kw["prompt_text"]) == "TST_01 baru"
    assert kw["ai_json_filter"]["aksi"] == "tenant-update"
    assert audit_kelas.kelas_log(kw["ai_json_filter"]["category"]) == "admin"
