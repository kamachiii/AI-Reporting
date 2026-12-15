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

Modul daftar log terpisah ikut didaftarkan: `audit_log_turunan.py` (Panggilan LLM, Query SQL: 8 f-string dinamis)
dan `audit_log_admin.py` (Tindakan Admin: 2). `audit_log_filter.py` dan `audit_kelas.py` tidak berisi SQL berawalan
kata kunci (hanya potongan klausa yang disisipkan ke SQL di atas), jadi tidak bisa terdaftar di sini; potongan itu
tereksekusi lewat tes `test_sql_dinamis_audit_logs_{llm,sql,admin}`.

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
    "audit_log_turunan.py",
    "audit_log_admin.py",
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
    "services/audit_log_admin.py": 2,
    "services/audit_log_turunan.py": 8,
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


_MIGRASI_055 = AKAR / "sql" / "migrations" / "055_audit_logs_kategori_log.sql"


async def _pasang_055(conn):
    """Terapkan migrasi 055 di transaksi uji bila core DB belum memilikinya (di-rollback bersama transaksi)."""
    ada = await conn.fetchval("SELECT 1 FROM information_schema.columns "
                              "WHERE table_name='audit_logs' AND column_name='kategori_log'")
    if not ada:
        await conn.execute(_MIGRASI_055.read_text(encoding="utf-8"))


_MIGRASI_056 = AKAR / "sql" / "migrations" / "056_audit_logs_jumlah_baris_log.sql"


async def _pasang_056(conn):
    """Sama seperti `_pasang_055`, untuk kolom jumlah baris tab LLM/SQL (jalur cepat)."""
    ada = await conn.fetchval("SELECT 1 FROM information_schema.columns "
                              "WHERE table_name='audit_logs' AND column_name='jumlah_baris_sql'")
    if not ada:
        await conn.execute(_MIGRASI_056.read_text(encoding="utf-8"))


_MIGRASI_057 = AKAR / "sql" / "migrations" / "057_audit_kepala_tindakan_admin.sql"


async def _pasang_057(conn):
    """Sama seperti `_pasang_055`, untuk kolom kepala dan tabel `audit_tindakan_admin` (pembaca tab Aktivitas dkk.)."""
    ada = await conn.fetchval("SELECT 1 FROM information_schema.columns "
                              "WHERE table_name='audit_logs' AND column_name='hasil'")
    if not ada:
        await conn.execute(_MIGRASI_057.read_text(encoding="utf-8"))


@pytest.mark.integration
def test_kolom_kategori_log_sama_dengan_ekspresi_lama_pada_data_nyata():
    from tests.audit_lama import kategori_lama, kelas_dari_lama
    from tests.test_fase1_integrasi import _jalan
    lama = kategori_lama()
    kelas_lama = kelas_dari_lama(lama)

    async def uji(conn):
        await _pasang_055(conn)
        beda = await conn.fetchval(f"SELECT count(*) FROM audit_logs WHERE kategori_log IS DISTINCT FROM {lama}")
        assert beda == 0
        # kolom `kategori_log` (055) masih ada sampai B3; kelas dari kolom itu harus sama dengan kelas dari JSON
        baru = {r["kelas"]: r["n"] for r in await conn.fetch(
            f"SELECT {kelas_dari_lama('kategori_log')} AS kelas, count(*) AS n FROM audit_logs GROUP BY 1")}
        lama_hitung = {r["kelas"]: r["n"] for r in await conn.fetch(
            f"SELECT {kelas_lama} AS kelas, count(*) AS n FROM audit_logs GROUP BY 1")}
        assert baru == lama_hitung
        assert await conn.fetchval("SELECT count(*) FROM audit_logs WHERE kategori_log IS NULL") == 0
    _jalan(uji)


@pytest.mark.integration
def test_sql_dinamis_audit_logs_semua_filter_dan_urutan(monkeypatch):
    from app.routers.admin import audit_logs as modul
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_055(conn)
        await _pasang_057(conn)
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


async def _semai_log(conn, cabang, filter_json, sql, status="success"):
    """Satu baris `audit_logs` uji di transaksi yang di-rollback; `filter_json` Python -> JSONB (None -> NULL).

    Kolom kepala (057) dan baris `audit_tindakan_admin` diisi seperti `tulis_audit` (aturan `audit_struktur`):
    pembaca tab memfilter kelas/kategori/hasil dari kolom itu, bukan dari JSON.
    """
    import json
    from app.services.audit_struktur import kepala_dari_log, tindakan_admin
    await _pasang_057(conn)
    kepala = kepala_dari_log(ai_json=filter_json, status=status)
    id_log = await conn.fetchval(
        "INSERT INTO audit_logs (branch_code, prompt_text, ai_json_filter, generated_sql, status, kategori, kelas, "
        "provider, model, jalur_jawaban, hasil) VALUES ($1, 'uji semai', $2::jsonb, $3, $4, $5, $6, $7, $8, $9, $10) "
        "RETURNING id",
        cabang, None if filter_json is None else json.dumps(filter_json), sql, status, kepala.kategori,
        kepala.kelas, kepala.provider, kepala.model, kepala.jalur_jawaban, kepala.hasil)
    if kepala.kelas == "admin":
        aksi, objek = tindakan_admin(ai_json=filter_json, prompt_text="uji semai", kategori=kepala.kategori)
        await conn.execute("INSERT INTO audit_tindakan_admin (audit_id, aksi, objek) VALUES ($1, $2, $3)",
                           id_log, aksi, objek)
    return id_log


def _kwargs_turunan(cabang, **ganti):
    return dict(page=1, per_page=10, period=None, date_from=None, date_to=None, branch_code=cabang,
                branch_codes=None, company_code=None, q=None, sumber="semua", log=None, sort_by="created_at",
                sort_dir="desc", user=_ADMIN, **ganti)


@pytest.mark.integration
def test_sql_dinamis_audit_logs_llm(monkeypatch):
    from app.routers.admin import audit_logs_turunan as modul
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_055(conn)
        await _pasang_056(conn)
        _pasang_pool(monkeypatch, conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        perusahaan = await conn.fetchval("SELECT company_code FROM branches WHERE code=$1", cabang)
        trace = [{"phase": "initial", "outcome": "response", "duration_ms": 12, "provider_model": "openai/gpt-x"},
                 {"phase": "after_tool", "outcome": "error", "duration_ms": 30, "provider_model": "openai/gpt-x"}]
        usage = [{"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}] * 2
        selaras = await _semai_log(conn, cabang, {"stage_timing": {"llm_call_trace": trace + [5],
                                                                   "llm_per_call_usage": usage + [None]}}, "")
        await _semai_log(conn, cabang, {"stage_timing": {"llm_call_trace": trace, "llm_per_call_usage": usage[:1]}}, None)
        # bentuk yang tidak boleh menggagalkan query: bukan array, skalar, NULL
        await _semai_log(conn, cabang, {"stage_timing": {"llm_call_trace": {"phase": "initial"}}}, None)
        await _semai_log(conn, cabang, {"stage_timing": "teks"}, None)
        await _semai_log(conn, cabang, "teks", None)
        await _semai_log(conn, cabang, None, None)

        hasil = await modul.get_audit_logs_llm(**_kwargs_turunan(cabang, fase=[], hasil=[], provider=[]))
        # log 1: dua elemen objek (elemen bukan objek dilewati); log 2: dua elemen; sisanya tanpa baris
        assert hasil["total"] == 4 and len(hasil["data"]) == 4
        milik = [r for r in hasil["data"] if r["log_id"] == selaras]
        assert sorted(r["indeks"] for r in milik) == [0, 1] and all(r["token"]["total"] == 7 for r in milik)
        assert all(r["token"]["total"] is None for r in hasil["data"] if r["log_id"] != selaras)  # usage lebih pendek

        dasar = _kwargs_turunan(cabang, fase=[], hasil=[], provider=[])
        variasi = [
            {}, dict(sumber="pengguna"), dict(sumber="uji"), dict(log=selaras), dict(log=selaras, sumber="uji"),
            dict(fase=["initial"], hasil=["response"], provider=["openai"], q="uji"),
            dict(fase=["initial", "sql_repair", "after_tool"], hasil=["response", "empty", "error",
                                                                       "usage_recording_failed"]),
            dict(company_code=perusahaan, branch_codes=[cabang], period="month"),
            dict(period="custom", date_from="2026-01-01", date_to="2026-02-01"), dict(period="all"),
            dict(page=2, per_page=10),
        ]
        variasi += [dict(sort_by=k, sort_dir=a) for k in ("created_at", "durasi") for a in ("asc", "desc")]
        for v in variasi:
            isi = await modul.get_audit_logs_llm(**{**dasar, **v})
            assert isinstance(isi["total"], int) and isinstance(isi["data"], list), v
        assert (await modul.get_audit_logs_llm(**{**dasar, "log": selaras}))["total"] == 2
        assert (await modul.get_audit_logs_llm(**{**dasar, "hasil": ["error"]}))["total"] == 2
    _jalan(uji)


@pytest.mark.integration
def test_sql_dinamis_audit_logs_sql(monkeypatch):
    from app.routers.admin import audit_logs_turunan as modul
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_055(conn)
        await _pasang_056(conn)
        _pasang_pool(monkeypatch, conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        perusahaan = await conn.fetchval("SELECT company_code FROM branches WHERE code=$1", cabang)
        atp = [{"sql": "SELECT 1", "ok": True, "gate": ""}, 1, "x", None,
               {"sql": "SELECT 2", "ok": False, "gate": "intent", "reason": "bentuk"}]
        dua_atp = await _semai_log(conn, cabang, {"sql_attempts": atp}, "SELECT 2")
        tunggal_a = await _semai_log(conn, cabang, {"sql_attempts": []}, "SELECT 3", status="error")
        await _semai_log(conn, cabang, {"sql_attempts": []}, "")             # jawaban tanpa SQL: bukan baris
        await _semai_log(conn, cabang, {"sql_attempts": {"a": 1}}, "   ")    # objek (bukan array) + SQL kosong
        tunggal_b = await _semai_log(conn, cabang, {"sql_attempts": "x"}, "SELECT 5")  # string -> tanpa percobaan
        await _semai_log(conn, cabang, None, None)
        tunggal_c = await _semai_log(conn, cabang, None, "SELECT 7")
        await _semai_log(conn, cabang, "teks", None)

        dasar = _kwargs_turunan(cabang, hasil=[], gerbang=[])
        hasil = await modul.get_audit_logs_sql(**dasar)
        assert hasil["total"] == 5 and len(hasil["data"]) == 5
        per_log = {}
        for r in hasil["data"]:
            per_log.setdefault(r["log_id"], []).append(r)
        assert sorted(per_log) == sorted([dua_atp, tunggal_a, tunggal_b, tunggal_c])
        assert len(per_log[dua_atp]) == 2 and not any(r["tunggal"] for r in per_log[dua_atp])
        assert all(r["tunggal"] for i in (tunggal_a, tunggal_b, tunggal_c) for r in per_log[i])
        assert per_log[tunggal_a][0]["hasil"] == "gagal_eksekusi" and per_log[tunggal_b][0]["hasil"] == "lolos"

        variasi = [
            {}, dict(sumber="pengguna"), dict(sumber="uji"), dict(log=dua_atp), dict(log=tunggal_a, sumber="uji"),
            dict(hasil=["lolos", "ditolak_gerbang", "gagal_eksekusi"]),
            dict(gerbang=["arguments", "katalog", "ambiguity", "reference", "intent", "result_completeness",
                          "eksekusi", "infra", "explain", "bentuk", "whitelist", "profil", "budget"]),
            dict(hasil=["lolos"], gerbang=["intent"], q="SELECT"),
            dict(company_code=perusahaan, branch_codes=[cabang], period="month"),
            dict(period="custom", date_from="2026-01-01", date_to="2026-02-01"), dict(period="all"),
            dict(page=2, per_page=10),
        ]
        variasi += [dict(sort_by="created_at", sort_dir=a) for a in ("asc", "desc")]
        for v in variasi:
            isi = await modul.get_audit_logs_sql(**{**dasar, **v})
            assert isinstance(isi["total"], int) and isinstance(isi["data"], list), v
        assert (await modul.get_audit_logs_sql(**{**dasar, "hasil": ["ditolak_gerbang"]}))["total"] == 1
        assert (await modul.get_audit_logs_sql(**{**dasar, "gerbang": ["intent"]}))["total"] == 1
    _jalan(uji)


@pytest.mark.integration
def test_sql_dinamis_audit_logs_admin(monkeypatch):
    from app.routers.admin import audit_logs_turunan as modul
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

    async def uji(conn):
        await _pasang_055(conn)
        _pasang_pool(monkeypatch, conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        perusahaan = await conn.fetchval("SELECT company_code FROM branches WHERE code=$1", cabang)
        await _semai_log(conn, cabang, {"category": "admin", "aksi": "user-create"}, None)
        await _semai_log(conn, cabang, {"category": "company_admin_assignment"}, None)
        await _semai_log(conn, cabang, {"category": "admin_error_incident", "aksi": ""}, None, status="error")
        await _semai_log(conn, cabang, {"category": "data_query"}, "SELECT 1")  # bukan kelas admin
        await _semai_log(conn, cabang, "teks", None)
        await _semai_log(conn, cabang, None, None)

        dasar = dict(page=1, per_page=10, period=None, date_from=None, date_to=None, branch_code=cabang,
                     branch_codes=None, company_code=None, q=None, aksi=[], result_status=[],
                     sort_by="created_at", sort_dir="desc", user=_ADMIN)
        hasil = await modul.get_audit_logs_admin(**dasar)
        assert hasil["total"] == 3 and len(hasil["data"]) == 3
        assert {r["aksi"] for r in hasil["data"]} == {"user-create", "company_admin_assignment", "admin_error_incident"}

        variasi = [
            {}, dict(aksi=["user-create"]), dict(aksi=["user-create", "company_admin_assignment"], q="uji"),
            dict(result_status=["success", "partial", "error", "rejected", "other"]),
            dict(result_status=["error"], aksi=["admin_error_incident"]),
            dict(company_code=perusahaan, branch_codes=[cabang], period="month"),
            dict(period="custom", date_from="2026-01-01", date_to="2026-02-01"), dict(period="all"),
            dict(page=2, per_page=10),
        ]
        variasi += [dict(sort_by="created_at", sort_dir=a) for a in ("asc", "desc")]
        for v in variasi:
            isi = await modul.get_audit_logs_admin(**{**dasar, **v})
            assert isinstance(isi["total"], int) and isinstance(isi["data"], list), v
        assert (await modul.get_audit_logs_admin(**{**dasar, "aksi": ["user-create"]}))["total"] == 1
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


@pytest.mark.integration
def test_jalur_cepat_tab_llm_dan_sql_sama_dengan_jalur_penuh_pada_json_ganjil(monkeypatch):
    from app.services import audit_log_turunan as svc
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan
    trace_ok = [{"phase": "initial", "outcome": "response", "provider_model": "p/m"}, 5, None, [1],
                {"phase": "after_tool", "outcome": "error", "provider_model": "p/m"}]
    ganjil = [None, {}, {"sql_attempts": None}, {"sql_attempts": {}}, {"sql_attempts": "x"}, {"sql_attempts": []},
              {"sql_attempts": [1, "a", None]}, {"sql_attempts": [{"ok": True, "sql": "SELECT 1"}, 5, [1],
                                                                  {"ok": False, "gate": "intent"}]},
              {"stage_timing": {"llm_call_trace": trace_ok}}, {"stage_timing": {"llm_call_trace": {}}},
              {"stage_timing": {"llm_call_trace": "x"}}, {"stage_timing": "x"},
              {"stage_timing": {"llm_call_trace": []}}]

    async def uji(conn):
        await _pasang_055(conn)
        await _pasang_056(conn)
        cabang, _ = await _cabang_dan_sumber(conn)
        for sql in (None, "", "   ", "SELECT 9"):
            for kasus in ganjil:
                await _semai_log(conn, cabang, kasus, sql)
        # nilai kolom = hitungan ekspresi lama, per log
        salah = await conn.fetchval("""
            SELECT count(*) FROM audit_logs al WHERE al.prompt_text = 'uji semai' AND (
              al.jumlah_baris_llm IS DISTINCT FROM (SELECT count(*) FROM jsonb_array_elements(
                CASE WHEN jsonb_typeof(al.ai_json_filter->'stage_timing'->'llm_call_trace') = 'array'
                     THEN al.ai_json_filter->'stage_timing'->'llm_call_trace' ELSE '[]'::jsonb END) e
                WHERE jsonb_typeof(e) = 'object')
              OR al.jumlah_baris_sql IS DISTINCT FROM (SELECT count(*) FROM jsonb_array_elements(
                CASE WHEN jsonb_typeof(al.ai_json_filter->'sql_attempts') = 'array'
                     THEN al.ai_json_filter->'sql_attempts' ELSE '[]'::jsonb END) e
                WHERE jsonb_typeof(e) = 'object') + CASE WHEN jsonb_array_length(
                CASE WHEN jsonb_typeof(al.ai_json_filter->'sql_attempts') = 'array'
                     THEN al.ai_json_filter->'sql_attempts' ELSE '[]'::jsonb END) = 0
                AND NULLIF(btrim(al.generated_sql), '') IS NOT NULL THEN 1 ELSE 0 END)""")
        assert salah == 0
        for fungsi in (svc.cari_sql, svc.cari_llm):
            for arah in ("desc", "asc"):
                for halaman, per in ((1, 5), (2, 5), (3, 7), (9, 5)):
                    kw = dict(page=halaman, per_page=per, branch_code=cabang, sumber="semua", sort_dir=arah)
                    cepat = await fungsi(conn, **kw)
                    monkeypatch.setattr(svc, "jalur_cepat", lambda **_: False)
                    penuh = await fungsi(conn, **kw)
                    monkeypatch.undo()
                    assert cepat == penuh, (fungsi.__name__, arah, halaman)
    _jalan(uji)


@pytest.mark.integration
def test_kepala_python_sama_dengan_ekspresi_sql_lama():
    import json
    from app.services import audit_kelas as k
    from app.services.audit_struktur import hasil_log, kategori_log
    from tests.audit_lama import RESULT_STATE_SQL_LAMA as RESULT_STATE_SQL
    from tests.audit_lama import kategori_lama, kelas_lama as kelas_lama_sql
    from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan
    lama = kategori_lama()
    kelas_lama = kelas_lama_sql()
    ganjil = [
        None, [], {}, "teks", 5, True, [{"category": "admin"}],
        {"category": 5}, {"category": True}, {"category": False}, {"category": 1.5}, {"category": {"a": 1}},
        {"category": [1, 2]}, {"category": ""}, {"category": None}, {"category": None, "mode": "admin"},
        {"mode": "golden_set_eval"}, {"mode": 7}, {"mode": ""}, {"category": "admin", "mode": "golden_set_eval"},
        {"category": "company_admin_assignment"}, {"category": "verification_probe"},
        {"failure": {"code": "partial_result"}}, {"failure": {"code": "lain"}}, {"failure": "partial_result"},
        {"failure": {"code": 5}}, {"failure": [1]}, {"trace": {"failure": {"code": "partial_result"}}},
        {"trace": "teks"}, {"trace": {"failure": None}}, {"trace": [1], "failure": {"code": "partial_result"}},
        {"category": "data_query", "provider": "openai", "model": "gpt-x", "jalur_jawaban": "vanna"},
        '{"failure":{"code":"partial_result"}}', '{"category":"admin"}',
    ]
    status_uji = ("success", "partial", "error", "failed", "rejected", "pending")

    async def uji(conn):
        cabang, _ = await _cabang_dan_sumber(conn)
        for isi in ganjil:
            for status in status_uji:
                await _semai_log(conn, cabang, isi, "", status)
        await conn.execute("INSERT INTO audit_logs (branch_code, prompt_text, ai_json_filter, status) "
                           "VALUES ($1, 'uji semai', 'null'::jsonb, 'success')", cabang)
        baris = await conn.fetch(
            f"SELECT id, status, ai_json_filter::text AS j, {lama} AS kategori, {kelas_lama} AS kelas, "
            f"{RESULT_STATE_SQL} AS hasil FROM audit_logs")
        assert len(baris) >= len(ganjil) * len(status_uji) + 1
        for r in baris:
            isi = json.loads(r["j"]) if r["j"] is not None else None
            kategori = kategori_log(isi)
            asal = (r["id"], r["status"], r["j"])
            assert kategori == r["kategori"], asal
            assert k.kelas_log(kategori) == r["kelas"], asal
            assert hasil_log(r["status"], isi) == r["hasil"], asal
    _jalan(uji)
