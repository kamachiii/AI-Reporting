"""Penulisan log audit: kolom kepala, RETURNING di semua jalur, tindakan admin, baris anak, tandai log uji (Fase B)."""
import asyncio
import json
import logging
import uuid
from contextlib import asynccontextmanager
from decimal import Decimal

import asyncpg
import pytest

from app.services import audit_tulis
from app.services.audit_struktur import kepala_dari_log
from app.services.chat_pipeline import tulis_audit


class _Transaksi:
    def __init__(self, riwayat, nama):
        self._riwayat, self._nama = riwayat, nama

    async def __aenter__(self):
        self._riwayat.append(f"mulai:{self._nama}")

    async def __aexit__(self, tipe, nilai, jejak):
        self._riwayat.append(f"{'batal' if tipe else 'selesai'}:{self._nama}")
        return False


class _Koneksi:
    """Koneksi tiruan: merekam SQL, id berurutan dari RETURNING, transaksi, dan kegagalan tabel turunan/anak."""

    def __init__(self, gagal_turunan=False, gagal_anak=False):
        self.fetchval_calls, self.execute_calls, self.executemany_calls, self.riwayat = [], [], [], []
        self.gagal_turunan, self.gagal_anak = gagal_turunan, gagal_anak
        self._id = 100
        self._jumlah_transaksi = 0

    def transaction(self):
        self._jumlah_transaksi += 1
        return _Transaksi(self.riwayat, f"tx{self._jumlah_transaksi}")

    async def fetchval(self, sql, *args):
        self.fetchval_calls.append((sql, args))
        assert "RETURNING id" in sql, sql
        self._id += 1
        return self._id

    async def execute(self, sql, *args):
        self.execute_calls.append((sql, args))
        if self.gagal_turunan and "audit_tindakan_admin" in sql:
            raise asyncpg.UndefinedTableError('relation "audit_tindakan_admin" does not exist')

    async def executemany(self, sql, daftar):
        self.executemany_calls.append((sql, list(daftar)))
        if self.gagal_anak:
            raise asyncpg.DataError("nilai anak melanggar kolom")


class _Kolam:
    """Meniru asyncpg Pool: hanya `acquire()`."""

    def __init__(self, conn):
        self.conn = conn

    @asynccontextmanager
    async def acquire(self):
        self.conn.riwayat.append("acquire")
        yield self.conn
        self.conn.riwayat.append("release")


def _tulis(pool, **ganti):
    argumen = dict(user_id=7, branch_code="TST_01", prompt_text="berapa penjualan?",
                   ai_json_filter={"provider": "openai", "model": "gpt-uji", "stage_timing": {}},
                   generated_sql="SELECT 1", execution_time_ms=12, status="success", error_message=None)
    argumen.update(ganti)
    return asyncio.run(tulis_audit(pool, **argumen))


# Urutan kolom INSERT: delapan kolom lama lalu enam kolom kepala.
def test_tulis_audit_mengisi_kolom_kepala():
    conn = _Koneksi()
    audit_id = _tulis(_Kolam(conn))
    assert audit_id == 101
    sql, args = conn.fetchval_calls[0]
    for kolom in ("kategori", "kelas", "provider", "model", "jalur_jawaban", "hasil"):
        assert kolom in sql.split("VALUES")[0]
    assert len(args) == 14
    ai_json = json.loads(args[3])
    # Kepala dihitung dari ai_json akhir (sudah memuat jalur_jawaban) yang sama dengan yang disimpan.
    assert ai_json["jalur_jawaban"]
    assert args[8:] == ("data_query", "pengguna", "openai", "gpt-uji", ai_json["jalur_jawaban"], "success")
    assert args[8:] == tuple(kepala_dari_log(ai_json=ai_json, status="success").__dict__.values())


def test_kepala_log_tanpa_ai_json_memakai_nilai_baku():
    conn = _Koneksi()
    _tulis(_Kolam(conn), ai_json_filter=None, generated_sql=None, status="rejected")
    args = conn.fetchval_calls[0][1]
    assert args[3] is None
    assert args[8:] == ("data_query", "pengguna", None, None, None, "rejected")


@pytest.mark.parametrize("status", ["success", "rejected", "error", "failed"])
@pytest.mark.parametrize("atomic_id", [False, True])
def test_semua_jalur_memakai_returning(status, atomic_id, monkeypatch):
    from app.services import admin_error_incidents

    async def _incident(*a, **k):
        return None
    monkeypatch.setattr(admin_error_incidents, "record_admin_error_incident", _incident)
    conn = _Koneksi()
    audit_id = _tulis(_Kolam(conn), status=status, atomic_id=atomic_id)
    assert audit_id == 101
    semua_sql = [s for s, _ in conn.fetchval_calls + conn.execute_calls]
    assert not any("ORDER BY id DESC" in s for s in semua_sql)
    assert len(conn.fetchval_calls) == 1 and "RETURNING id" in conn.fetchval_calls[0][0]
    # Kepala dan turunan ditulis di koneksi yang sama, kepala di transaksi luar, turunan di savepoint.
    assert conn.riwayat[:2] == ["acquire", "mulai:tx1"]
    assert conn.riwayat[-1] == "release"


def test_kolam_tiruan_tanpa_acquire_menahan_kontrak_lama_dan_tidak_membaca_ulang():
    class _Minimal:
        def __init__(self):
            self.execute_calls = []

        async def execute(self, sql, *args):
            self.execute_calls.append((sql, args))

    kolam = _Minimal()
    assert _tulis(kolam) is None
    assert len(kolam.execute_calls) == 1 and "INSERT INTO audit_logs" in kolam.execute_calls[0][0]
    assert "RETURNING" not in kolam.execute_calls[0][0]


def test_kolam_tiruan_tanpa_returning_jatuh_ke_execute_lama():
    class _TanpaReturning:
        def __init__(self):
            self.execute_calls = []

        async def fetchval(self, sql, *args):
            raise AssertionError("INSERT ... RETURNING tidak didukung")

        async def execute(self, sql, *args):
            self.execute_calls.append(sql)

    kolam = _TanpaReturning()
    assert _tulis(kolam, status="error", error_message="x") is None
    assert len(kolam.execute_calls) == 1


def test_log_admin_menulis_tindakan_admin():
    conn = _Koneksi()
    audit_id = _tulis(_Kolam(conn), prompt_text="[user-create] budi",
                      ai_json_filter={"category": "admin", "aksi": "user-create"},
                      generated_sql=None, execution_time_ms=None)
    args = conn.fetchval_calls[0][1]
    assert args[8:] == ("admin", "admin", None, None, None, "success")
    sql, params = conn.execute_calls[0]
    assert "audit_tindakan_admin" in sql and "ON CONFLICT (audit_id) DO NOTHING" in sql
    assert params == (audit_id, "user-create", "budi")
    assert conn.riwayat == ["acquire", "mulai:tx1", "mulai:tx2", "selesai:tx2", "selesai:tx1", "release"]


_TRACE = [{"phase": "initial", "outcome": "response", "provider_model": "openai/gpt-x", "duration_ms": 12.5},
          {"phase": "after_tool", "outcome": "error", "provider_model": "openai/gpt-x", "duration_ms": 30}]
_USAGE = [{"prompt_tokens": 5, "completion_tokens": 2, "cached_tokens": 1, "total_tokens": 7}, None]
_ATTEMPTS = [{"sql": "SELECT 1", "ok": True, "gate": ""},
             {"sql": "SELECT x", "ok": False, "gate": "eksekusi", "reason": "kolom x tidak ada"}]


def _anak(conn):
    """`{tabel: [argumen]}` dari panggilan executemany yang direkam."""
    hasil = {}
    for sql, daftar in conn.executemany_calls:
        tabel = "llm" if "audit_llm_panggilan" in sql else "sql"
        assert tabel not in hasil, "satu executemany per tabel"
        hasil[tabel] = daftar
    return hasil


def test_tulis_audit_menulis_baris_anak_llm_dan_sql():
    conn = _Koneksi()
    ai_json = {"provider": "openai", "model": "gpt-x",
               "stage_timing": {"llm_call_trace": _TRACE, "llm_per_call_usage": _USAGE}, "sql_attempts": _ATTEMPTS}
    audit_id = _tulis(_Kolam(conn), ai_json_filter=ai_json, generated_sql="SELECT 1")
    anak = _anak(conn)
    assert set(anak) == {"llm", "sql"}
    llm = anak["llm"]
    assert [(r[0], r[1], r[2], r[3], r[4], r[5]) for r in llm] == [
        (audit_id, "", 0, "initial", "response", "openai/gpt-x"),
        (audit_id, "", 1, "after_tool", "error", "openai/gpt-x")]
    assert [r[7:11] for r in llm] == [(5, 2, 1, 7), (None, None, None, None)]
    assert json.loads(llm[0][11]) == _TRACE[0] and "$12::jsonb" in conn.executemany_calls[0][0]
    sql = anak["sql"]
    assert [(r[0], r[1], r[2], r[3], r[6], r[7], r[10]) for r in sql] == [
        (audit_id, "", 0, "SELECT 1", "lolos", None, False),
        (audit_id, "", 1, "SELECT x", "gagal_eksekusi", "kolom x tidak ada", False)]
    # Anak ditulis di savepoint yang sama dengan turunan lain, setelah kepala.
    assert conn.riwayat == ["acquire", "mulai:tx1", "mulai:tx2", "selesai:tx2", "selesai:tx1", "release"]


def test_durasi_ms_diikat_sebagai_decimal_bukan_float():
    conn = _Koneksi()
    trace = [{"phase": "a", "duration_ms": 0.1}, {"phase": "b", "duration_ms": 12}, {"phase": "c"},
             {"phase": "d", "duration_ms": 1e-05}, {"phase": "e", "duration_ms": 1.5e+20}]
    _tulis(_Kolam(conn), ai_json_filter={"stage_timing": {"llm_call_trace": trace}}, generated_sql=None)
    durasi = [r[6] for r in _anak(conn)["llm"]]
    assert durasi == [Decimal("0.1"), Decimal("12"), None, Decimal("0.00001"), Decimal("150000000000000000000")]
    assert all(d is None or isinstance(d, Decimal) for d in durasi)
    assert str(durasi[0]) == "0.1"     # float(0.1) sebagai Decimal akan 0.1000000000000000055511151231257827...


def test_elemen_anak_utuh_dan_unicode_tidak_di_escape():
    conn = _Koneksi()
    asli = {"phase": "initial", "catatan": "penjualan bulan lalu \u2013 \u00e9", "bersarang": {"a": [1, 2.5, None, True]}}
    _tulis(_Kolam(conn), ai_json_filter={"stage_timing": {"llm_call_trace": [asli]}}, generated_sql=None)
    teks = _anak(conn)["llm"][0][11]
    assert isinstance(teks, str) and json.loads(teks) == asli
    assert "\\u" not in teks and "\u2013" in teks


def test_log_fanout_menulis_baris_per_tab_dengan_indeks_per_tab():
    conn = _Koneksi()
    ai_json = {"stage_timing": {"llm_call_trace": _TRACE[:1]},
               "tab_stage_timing": {"Penjualan": {"llm_call_trace": _TRACE}, "Stok": {"llm_call_trace": _TRACE[1:]}},
               "tab_sql_attempts": {"Penjualan": _ATTEMPTS, "Stok": [{"sql": "SELECT s", "ok": True}]}}
    audit_id = _tulis(_Kolam(conn), ai_json_filter=ai_json, generated_sql="SELECT gabung")
    anak = _anak(conn)
    assert [(r[1], r[2]) for r in anak["llm"]] == [("", 0), ("Penjualan", 0), ("Penjualan", 1), ("Stok", 0)]
    # Tanpa sql_attempts tingkat log: baris tunggal (tab '') dari generated_sql ditambah baris per tab.
    assert [(r[0], r[1], r[2], r[3], r[10]) for r in anak["sql"]] == [
        (audit_id, "", 0, "SELECT gabung", True), (audit_id, "Penjualan", 0, "SELECT 1", False),
        (audit_id, "Penjualan", 1, "SELECT x", False), (audit_id, "Stok", 0, "SELECT s", False)]


@pytest.mark.parametrize("ai_json", [
    None, [], "teks", 5, {"stage_timing": "teks", "sql_attempts": {"a": 1}},
    {"stage_timing": {"llm_call_trace": {"phase": "x"}, "llm_per_call_usage": 3}, "sql_attempts": "x"},
    {"stage_timing": {"llm_call_trace": [1, "x", None, []]}, "sql_attempts": [None, 2]},
    {"tab_stage_timing": [], "tab_sql_attempts": {"A": "x", "": [{"sql": "S"}]}},
])
def test_json_ganjil_tanpa_baris_anak_dan_tanpa_galat(ai_json):
    conn = _Koneksi()
    assert _tulis(_Kolam(conn), ai_json_filter=ai_json, generated_sql=None) == 101
    assert conn.executemany_calls == []


def test_kegagalan_tulis_anak_membatalkan_savepoint_tetapi_kepala_tetap_dikembalikan(caplog):
    conn = _Koneksi(gagal_anak=True)
    with caplog.at_level(logging.WARNING, logger="app.services.audit_tulis"):
        audit_id = _tulis(_Kolam(conn), ai_json_filter={"stage_timing": {"llm_call_trace": _TRACE}},
                          generated_sql="SELECT 1")
    assert audit_id == 101
    assert conn.riwayat == ["acquire", "mulai:tx1", "mulai:tx2", "batal:tx2", "selesai:tx1", "release"]
    assert any("DataError" in r.getMessage() and "101" in r.getMessage() for r in caplog.records)


def test_galat_bukan_postgres_pada_penulisan_anak_tidak_ditelan():
    class _Rusak(_Koneksi):
        async def executemany(self, sql, daftar):
            raise RuntimeError("bug")
    with pytest.raises(RuntimeError):
        _tulis(_Kolam(_Rusak()), ai_json_filter={"stage_timing": {"llm_call_trace": _TRACE}}, generated_sql=None)


def test_log_pengguna_tidak_menulis_tindakan_admin():
    conn = _Koneksi()
    _tulis(_Kolam(conn))
    assert not conn.execute_calls
    # `generated_sql` "SELECT 1" tanpa sql_attempts menghasilkan satu baris tunggal di tabel anak SQL saja.
    assert [r[10] for r in _anak(conn)["sql"]] == [True] and "llm" not in _anak(conn)


def test_kegagalan_tulis_turunan_tidak_menggagalkan_kepala(caplog):
    conn = _Koneksi(gagal_turunan=True)
    with caplog.at_level(logging.WARNING, logger="app.services.audit_tulis"):
        audit_id = _tulis(_Kolam(conn), prompt_text="[user-create] budi",
                          ai_json_filter={"category": "admin", "aksi": "user-create"},
                          generated_sql=None, execution_time_ms=None)
    assert audit_id == 101
    # Savepoint dibatalkan, transaksi luar (kepala) selesai normal.
    assert conn.riwayat == ["acquire", "mulai:tx1", "mulai:tx2", "batal:tx2", "selesai:tx1", "release"]
    peringatan = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert peringatan and "101" in peringatan[0].getMessage()
    assert "UndefinedTableError" in peringatan[0].getMessage()


def test_kegagalan_insert_kepala_tetap_naik():
    class _KepalaGagal(_Koneksi):
        async def fetchval(self, sql, *args):
            raise asyncpg.UniqueViolationError("duplikat")
    with pytest.raises(asyncpg.UniqueViolationError):
        _tulis(_Kolam(_KepalaGagal()))


def test_koneksi_pemanggil_memakai_savepoint_dan_kepala_tetap_dikembalikan():
    """`catat_admin_wajib` memberi koneksi (bukan Pool) di dalam transaksinya sendiri."""
    conn = _Koneksi()
    audit_id = _tulis(conn, prompt_text="[user-create] budi", ai_json_filter={"category": "admin", "aksi": "user-create"},
                      generated_sql=None, execution_time_ms=None, atomic_id=True)
    assert audit_id == 101
    assert conn.execute_calls[0][1] == (101, "user-create", "budi")
    assert conn.riwayat == ["mulai:tx1", "selesai:tx1"]


def test_tandai_log_uji_menyelaraskan_kolom_dan_json():
    conn = _Koneksi()
    asyncio.run(audit_tulis.tandai_log_uji(
        conn, audit_id=55, user_id=3, branch_code="TST_01", case_id=18, tester_user_id=3))
    assert len(conn.execute_calls) == 1
    sql, args = conn.execute_calls[0]
    assert "kategori = 'golden_set_eval'" in sql and "kelas = 'uji'" in sql
    assert "hasil" not in sql
    assert "WHERE id = $2 AND user_id = $3 AND branch_code = $4" in sql
    assert json.loads(args[0]) == {"category": "golden_set_eval",
                                   "evaluation": {"case_id": 18, "tester_user_id": 3}}
    assert args[1:] == (55, 3, "TST_01")


# --- integrasi: core PostgreSQL nyata, semua di transaksi yang selalu di-rollback ---------------------------------
class _KolamTransaksi:
    """Pool palsu yang mengembalikan satu koneksi nyata yang berada di dalam transaksi luar uji."""

    def __init__(self, conn):
        self._conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self._conn


async def _koneksi_uji():
    from tests.test_fase1_integrasi import _conn
    conn = await _conn()
    if not await conn.fetchval("SELECT 1 FROM information_schema.tables WHERE table_name='audit_tindakan_admin'"):
        await conn.close()
        pytest.skip("Migrasi 057 belum diterapkan.")
    return conn


@pytest.mark.integration
def test_dua_penulisan_bersamaan_mendapat_id_masing_masing():
    async def utama():
        koneksi = [await _koneksi_uji(), await _koneksi_uji()]
        transaksi = [c.transaction() for c in koneksi]
        for t in transaksi:
            await t.start()
        try:
            penanda = uuid.uuid4().hex[:8]
            kasus = [("uji-a", "tulis-a", "success"), ("uji-b", "tulis-b", "rejected")]

            async def tulis(conn, aksi, status):
                return await tulis_audit(
                    _KolamTransaksi(conn), user_id=None, branch_code="",
                    prompt_text=f"[{aksi}] objek-{penanda}-{aksi}",
                    ai_json_filter={"category": "admin", "aksi": aksi, "provider": f"p-{aksi}", "model": f"m-{aksi}"},
                    generated_sql=None, execution_time_ms=None, status=status, error_message=None)
            ids = await asyncio.gather(*(tulis(c, a, s) for c, (a, _, s) in zip(koneksi, kasus, strict=True)))
            assert len(set(ids)) == 2 and all(isinstance(i, int) for i in ids)
            for conn, audit_id, (aksi, _, status) in zip(koneksi, ids, kasus, strict=True):
                kepala = await conn.fetchrow(
                    "SELECT kategori, kelas, provider, model, hasil, prompt_text FROM audit_logs WHERE id = $1",
                    audit_id)
                assert dict(kepala) == {"kategori": "admin", "kelas": "admin", "provider": f"p-{aksi}",
                                        "model": f"m-{aksi}", "hasil": status,
                                        "prompt_text": f"[{aksi}] objek-{penanda}-{aksi}"}
                turunan = await conn.fetch("SELECT audit_id, aksi, objek FROM audit_tindakan_admin WHERE audit_id = ANY($1::int[])", list(ids))
                assert [(r["audit_id"], r["aksi"], r["objek"]) for r in turunan] == [
                    (audit_id, aksi, f"objek-{penanda}-{aksi}")]
        finally:
            for t, c in zip(transaksi, koneksi, strict=True):
                await t.rollback()
                await c.close()
    asyncio.run(utama())


@pytest.mark.integration
def test_tandai_log_uji_pada_core_nyata_menyelaraskan_kolom_dan_json():
    async def utama():
        conn = await _koneksi_uji()
        tx = conn.transaction()
        await tx.start()
        try:
            uid = await conn.fetchval(
                "INSERT INTO users (username, password_hash, role) VALUES ($1, 'x', 'admin') RETURNING id",
                f"ujitulis{uuid.uuid4().hex[:8]}")
            audit_id = await tulis_audit(
                _KolamTransaksi(conn), user_id=uid, branch_code="", prompt_text="berapa penjualan?",
                ai_json_filter={"provider": "p", "model": "m"}, generated_sql=None, execution_time_ms=None,
                status="rejected", error_message=None)
            await audit_tulis.tandai_log_uji(
                conn, audit_id=audit_id, user_id=uid, branch_code="", case_id=18, tester_user_id=uid)
            baris = await conn.fetchrow(
                "SELECT kategori, kelas, hasil, provider, ai_json_filter FROM audit_logs WHERE id = $1", audit_id)
            assert (baris["kategori"], baris["kelas"], baris["hasil"], baris["provider"]) == (
                "golden_set_eval", "uji", "rejected", "p")
            assert json.loads(baris["ai_json_filter"]) == {
                "provider": "p", "model": "m", "category": "golden_set_eval",
                "evaluation": {"case_id": 18, "tester_user_id": uid}}
            # WHERE tetap membatasi pada pemilik: pengguna lain tidak menandai log orang.
            await audit_tulis.tandai_log_uji(
                conn, audit_id=audit_id, user_id=uid + 1, branch_code="", case_id=99, tester_user_id=uid + 1)
            assert json.loads(await conn.fetchval(
                "SELECT ai_json_filter FROM audit_logs WHERE id = $1", audit_id))["evaluation"]["case_id"] == 18
        finally:
            await tx.rollback()
            await conn.close()
    asyncio.run(utama())
