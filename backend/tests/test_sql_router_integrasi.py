"""Review 3.6 (TS-L1): SQL router diperiksa terhadap skema core PostgreSQL nyata.

Tes router lama memakai pool palsu yang mencocokkan potongan string, jadi nama kolom/tabel yang salah tetap lulus.
Di sini setiap SQL di `app/routers` yang dapat disusun tanpa input runtime di-PREPARE pada core DB: PostgreSQL
mengurai, mencocokkan tabel/kolom, dan menyimpulkan tipe parameter tanpa menjalankan query. Semua berjalan di
transaksi yang di-rollback.

SQL yang dapat disusun:
- literal string biasa (termasuk gabungan literal yang berdampingan);
- f-string yang semua sisipannya konstanta string tingkat modul (mis. `_KOLOM_CASE`).

F-string yang menyisipkan nilai runtime (klausa WHERE/SET/ORDER dinamis) tidak dapat di-PREPARE langsung. Semuanya
dijalankan lewat endpoint aslinya dengan setiap kombinasi klausa (tes `test_sql_dinamis_*` di bawah). `DINAMIS_TERUJI`
mencatat jumlah per berkas yang sudah tercakup tes itu; SQL dinamis baru di router menggagalkan kontrak sampai tes
endpointnya ditambahkan dan angkanya diperbarui. Dengan dua jalur ini seluruh SQL router dieksekusi tes integrasi.

Review 4.3 (TD-17) memindah SQL router ke modul service. Modul itu didaftarkan di `SERVICE_PINDAHAN` dan dipindai
dengan cara yang sama (kunci `services/<berkas>`), jadi cakupan PREPARE tidak hilang. `SQL_ROUTER_MAKS` adalah
ratchet: jumlah SQL per berkas router hanya boleh turun; router baru tanpa entri tidak boleh berisi SQL.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

AKAR = Path(__file__).resolve().parents[1]
ROUTER = AKAR / "app" / "routers"
SERVICE = AKAR / "app" / "services"
_KATA_SQL = re.compile(r"^\s*(SELECT|INSERT|UPDATE|DELETE|WITH)\s", re.I)
_STATUS_PERINTAH = re.compile(r"^(INSERT|UPDATE|DELETE|SELECT)( \d+)+$")

# SQL router tersusun saat 3.6 dimulai (2026-12-03). Hanya boleh naik.
LANTAI_TERSUSUN = 165

# Modul service yang menerima SQL pindahan dari router (review 4.3). Dipindai bersama router.
SERVICE_PINDAHAN = (
    "perusahaan_cabang_data.py",
    "registry_database_data.py",
    "pengguna_admin.py",
    "admin_error_incidents.py",
    "admin_report_scope.py",
    "kategori_grant.py",
    "knowledge_base.py",
    "audit_log_data.py",
    "kuota_ai_data.py",
    "kb_global_data.py",
    "perusahaan_admin_data.py",
    "eval_data.py",
    "akun_login_data.py",
    "template_data.py",
    "ai_config_data.py",
    "delegasi_admin.py",
    "percakapan_data.py",
    "tenant_admin_data.py",
    "role_admin_data.py",
)

# Ratchet review 4.3: berkas router -> batas jumlah SQL (tersusun + dinamis). Hanya boleh turun.
SQL_ROUTER_MAKS = {
    "admin/ai_configs.py": 0,
    "admin/ai_metrics.py": 0,
    "admin/ai_quotas.py": 0,
    "admin/audit_logs.py": 0,
    "admin/db_connections.py": 0,
    "admin/db_status.py": 0,
    "admin/delegasi.py": 0,
    "admin/errors.py": 0,
    "admin/eval.py": 0,
    "admin/global_kb.py": 0,
    "admin/kategori.py": 0,
    "admin/knowledge_base.py": 0,
    "admin/perusahaan.py": 0,
    "admin/roles.py": 0,
    "admin/tenants.py": 0,
    "admin/users.py": 0,
    "auth.py": 0,
    "chat.py": 0,
    "chat_templates.py": 0,
}

# Berkas -> jumlah f-string SQL dengan sisipan runtime yang dieksekusi tes `test_sql_dinamis_*` lewat endpoint.
DINAMIS_TERUJI = {
    "services/admin_error_incidents.py": 2,
    "services/audit_log_data.py": 2,
    "services/delegasi_admin.py": 1,
    "services/eval_data.py": 2,
    "services/kb_global_data.py": 2,
    "services/kuota_ai_data.py": 1,
    "services/pengguna_admin.py": 1,
}


def _konstanta_modul(pohon: ast.Module) -> dict[str, str]:
    hasil = {}
    for node in pohon.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    hasil[t.id] = node.value.value
    return hasil


def _docstring(pohon: ast.Module) -> set[int]:
    hasil = set()
    for node in ast.walk(pohon):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            awal = node.body[0]
            if isinstance(awal, ast.Expr) and isinstance(awal.value, ast.Constant):
                hasil.add(id(awal.value))
    return hasil


def _susun_fstring(node: ast.JoinedStr, konstanta: dict[str, str]) -> str | None:
    bagian = []
    for v in node.values:
        if isinstance(v, ast.Constant):
            bagian.append(v.value)
        elif (isinstance(v, ast.FormattedValue) and isinstance(v.value, ast.Name) and v.value.id in konstanta
              and v.format_spec is None and v.conversion == -1):
            bagian.append(konstanta[v.value.id])
        else:
            return None
    return "".join(bagian)


def kumpulkan_sql_router():
    """Kembalikan (tersusun, dinamis): tersusun = [(berkas, baris, sql)], dinamis = {berkas: jumlah}."""
    tersusun, dinamis = [], {}
    berkas = [(p, p.relative_to(ROUTER).as_posix()) for p in sorted(ROUTER.rglob("*.py"))]
    berkas += [(SERVICE / n, f"services/{n}") for n in SERVICE_PINDAHAN]
    for path, relatif in berkas:
        pohon = ast.parse(path.read_text(encoding="utf-8"))
        konstanta, docstring = _konstanta_modul(pohon), _docstring(pohon)
        bagian_fstring = set()
        for node in ast.walk(pohon):
            if isinstance(node, ast.JoinedStr):
                bagian_fstring |= {id(v) for v in node.values}
                teks = "".join(v.value for v in node.values if isinstance(v, ast.Constant))
                if not _KATA_SQL.match(teks):
                    continue
                sql = _susun_fstring(node, konstanta)
                if sql is None:
                    dinamis[relatif] = dinamis.get(relatif, 0) + 1
                else:
                    tersusun.append((relatif, node.lineno, sql))
        for node in ast.walk(pohon):
            if (isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in bagian_fstring
                    and id(node) not in docstring and _KATA_SQL.match(node.value)
                    and not _STATUS_PERINTAH.match(node.value.strip())):
                tersusun.append((relatif, node.lineno, node.value))
    return tersusun, dinamis


@pytest.mark.contract
def test_setiap_sql_router_dinamis_punya_tes_endpoint():
    tersusun, dinamis = kumpulkan_sql_router()
    assert len(tersusun) >= LANTAI_TERSUSUN, "Pengumpul SQL router kehilangan query; periksa pola pemindaian."
    assert dinamis == DINAMIS_TERUJI, (
        f"SQL dinamis router {dinamis} berbeda dari yang diuji {DINAMIS_TERUJI}. SQL dinamis baru: susun dari "
        "konstanta modul atau tambahkan tes `test_sql_dinamis_*` yang menjalankan endpointnya, lalu perbarui "
        "DINAMIS_TERUJI. SQL dinamis yang hilang: kurangi angkanya.")


def _jumlah_per_berkas() -> dict[str, int]:
    tersusun, dinamis = kumpulkan_sql_router()
    hasil = dict(dinamis)
    for berkas, _, _ in tersusun:
        hasil[berkas] = hasil.get(berkas, 0) + 1
    return hasil


@pytest.mark.contract
def test_sql_di_router_hanya_boleh_berkurang():
    jumlah = {k: v for k, v in _jumlah_per_berkas().items() if not k.startswith("services/")}
    naik = {k: (v, SQL_ROUTER_MAKS.get(k, 0)) for k, v in jumlah.items() if v > SQL_ROUTER_MAKS.get(k, 0)}
    assert not naik, (
        f"SQL langsung di router bertambah {naik} (jumlah, batas). Taruh query di modul service dan daftarkan "
        "modulnya di SERVICE_PINDAHAN (review 4.3).")


@pytest.mark.contract
def test_service_pindahan_ada_dan_berisi_sql():
    jumlah = _jumlah_per_berkas()
    for n in SERVICE_PINDAHAN:
        assert (SERVICE / n).is_file(), n
        assert jumlah.get(f"services/{n}", 0) > 0, f"{n} terdaftar tapi tidak berisi SQL yang terpindai"


@pytest.mark.integration
def test_semua_sql_router_tersusun_lolos_prepare_di_skema_core():
    from tests.test_fase1_integrasi import _jalan

    tersusun, _ = kumpulkan_sql_router()

    async def uji(conn):
        gagal = []
        for berkas, baris, sql in tersusun:
            tx = conn.transaction()
            await tx.start()
            try:
                await conn.prepare(sql)
            except Exception as galat:  # noqa: BLE001 - semua galat dilaporkan bersama lokasinya
                gagal.append(f"{berkas}:{baris} {type(galat).__name__}: {galat}")
            finally:
                await tx.rollback()
        return gagal

    gagal = _jalan(uji)
    assert not gagal, "SQL router tidak cocok dengan skema core:\n" + "\n".join(gagal)


# ---------------------------------------------------------------------------
# SQL dinamis: diuji lewat endpoint asli dengan semua kombinasi klausa, pada transaksi yang di-rollback.
# ---------------------------------------------------------------------------
class _PoolTransaksi:
    """Pool palsu yang meneruskan semua query ke satu koneksi nyata di dalam transaksi uji."""

    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, nama):
        return getattr(self._conn, nama)

    def acquire(self):
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def _ambil():
            yield self._conn
        return _ambil()


def _pasang_pool(monkeypatch, conn):
    """Ganti get_core_pool di setiap modul app yang mengimpornya agar router memakai koneksi uji."""
    import sys

    pool = _PoolTransaksi(conn)

    async def _pool():
        return pool
    for nama, modul in list(sys.modules.items()):
        if nama.startswith("app.") and hasattr(modul, "get_core_pool"):
            monkeypatch.setattr(modul, "get_core_pool", _pool)
    return pool


_ADMIN = {"user_id": None, "username": "uji_sql_router", "role": "admin", "allowed_branches": ["*"]}


async def _admin(conn):
    import uuid
    uid = await conn.fetchval("INSERT INTO users (username, password_hash, role) VALUES ($1, 'x', 'admin') RETURNING id",
                              f"ujisql{uuid.uuid4().hex[:8]}")
    return {**_ADMIN, "user_id": uid, "sub": str(uid)}


@pytest.mark.integration
def test_sql_dinamis_audit_logs_semua_filter_dan_urutan(monkeypatch):
    from app.routers.admin import audit_logs as modul
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        _pasang_pool(monkeypatch, conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        perusahaan = await conn.fetchval("SELECT company_code FROM branches WHERE code=$1", cabang)
        dasar = dict(page=1, per_page=10, status=None, result_status=None, period=None, category=None,
                     provider=None, q=None, branch_code=None, branch_codes=None, company_code=None,
                     date_from=None, date_to=None, sort_by="created_at", sort_dir="desc", sumber="pengguna",
                     user=_ADMIN)
        variasi = [
            {}, dict(sumber="uji"), dict(sumber="semua"),
            dict(status=["success"], result_status=["error"], category=["data_query"], provider=["openai"],
                 q="uji", branch_code=cabang, date_from="2026-01-01", date_to="2026-12-31"),
            dict(company_code=perusahaan, branch_codes=[cabang], period="month"),
            dict(period="custom", date_from="2026-01-01", date_to="2026-02-01"),
            dict(period="all"),
        ]
        variasi += [dict(sort_by=k, sort_dir=a) for k in ("created_at", "user_name", "branch_code",
                    "execution_time_ms", "status", "ai_provider", "log_category") for a in ("asc", "desc")]
        for v in variasi:
            hasil = await modul.get_audit_logs(**{**dasar, **v})
            assert "total" in hasil or "items" in hasil or isinstance(hasil, dict), v
    _jalan(uji)


@pytest.mark.integration
def test_sql_dinamis_errors_delegasi_global_kb(monkeypatch):
    from app.routers.admin import delegasi, errors, global_kb
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        _pasang_pool(monkeypatch, conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        perusahaan = await conn.fetchval("SELECT company_code FROM branches WHERE code=$1", cabang)
        for status in ("open", "acknowledged", "resolved", "all"):
            await errors.list_incidents(status=status, limit=5, offset=0, user=_ADMIN)
        for kode in (None, perusahaan):
            await delegasi.daftar_company_admin(company_code=kode, user=_ADMIN)
        for kind, q in ((None, None), ("glossary", None), (None, "uji"), ("glossary", "uji")):
            await global_kb.list_global_kb_items(kind=kind, q=q, limit=5, offset=0, user=_ADMIN)
    _jalan(uji)


@pytest.mark.integration
@pytest.mark.parametrize("varian", range(4))
def test_sql_dinamis_eval_runs_setiap_varian_kolom(monkeypatch, varian):
    from app.routers.admin import eval as modul
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    # Review 4.3: varian kolom pindah ke service eval_data.
    from app.services import eval_data
    monkeypatch.setattr(eval_data, "VARIAN_KOLOM_RUN", (eval_data.VARIAN_KOLOM_RUN[varian],))

    async def uji(conn):
        _pasang_pool(monkeypatch, conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        tenant = await conn.fetchval("SELECT id FROM tenants WHERE branch_code=$1", cabang)
        run = await conn.fetchval(
            "INSERT INTO eval_runs (tenant_id, total, lulus, pelanggaran_verifier, pass_rate, dijalankan_oleh, detail) "
            "VALUES ($1, 1, 1, 0, 100, 'uji', '[]') RETURNING id", tenant)
        daftar = await modul.get_eval_runs(cabang, limit=5, user=_ADMIN)
        assert [r["id"] for r in daftar] == [run]
        assert (await modul.get_eval_run_detail(cabang, run, user=_ADMIN))["id"] == run
    _jalan(uji)


@pytest.mark.integration
def test_sql_dinamis_update_kuota_semua_kolom(monkeypatch):
    from datetime import UTC, datetime, time
    from decimal import Decimal

    from app.routers.admin import ai_quotas as modul
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def harga_ada(*_):
        return True
    # Review 4.3: pemeriksaan harga pindah ke service kuota_ai_data.
    from app.services import kuota_ai_data
    monkeypatch.setattr(kuota_ai_data, "_harga_usd_tersedia", harga_ada)

    async def uji(conn):
        _pasang_pool(monkeypatch, conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        admin = await _admin(conn)
        payload = modul.QuotaUpdate(
            daily_token_quota=50_000, daily_cost_quota_usd=Decimal("1.5"), monthly_cost_quota_usd=Decimal("30"),
            quota_period="monthly", quota_reset_time=time(1, 30), quota_timezone="Asia/Jakarta",
            subscription_starts_at=datetime(2026, 1, 1, tzinfo=UTC), subscription_ends_at=datetime(2027, 1, 1, tzinfo=UTC),
            subscription_grace_days=3, subscription_suspended=False)
        await modul.update_ai_quota(cabang, payload, user=admin)
        baris = await conn.fetchrow("SELECT daily_token_quota, monthly_cost_quota_usd, quota_period FROM tenants "
                                    "WHERE branch_code=$1", cabang)
        assert (baris["daily_token_quota"], baris["monthly_cost_quota_usd"], baris["quota_period"]) == \
            (50_000, Decimal("30"), "monthly")
        await modul.update_ai_quota(cabang, modul.QuotaUpdate(quota_period="daily"), user=admin)
        assert await conn.fetchval("SELECT quota_period FROM tenants WHERE branch_code=$1", cabang) == "daily"
    _jalan(uji)


@pytest.mark.integration
def test_sql_dinamis_perbarui_pengguna_semua_kolom():
    """Review 4.3: `pengguna_admin` kini dipindai; UPDATE dinamisnya dijalankan dengan setiap kombinasi kolom."""
    from itertools import product

    from app.services import pengguna_admin
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        admin = await _admin(conn)
        uid = admin["user_id"]
        for email, role, sandi in product((None, "uji@contoh.id"), (None, "user"), (None, "Rahasia-uji-12345")):
            await pengguna_admin.perbarui_pengguna(conn, uid, email=email, role=role, password=sandi)
        baris = await conn.fetchrow("SELECT email, role, token_version FROM users WHERE id=$1", uid)
        assert (baris["email"], baris["role"]) == ("uji@contoh.id", "user") and baris["token_version"] >= 4
    _jalan(uji)
