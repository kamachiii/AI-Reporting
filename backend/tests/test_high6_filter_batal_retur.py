"""Regresi HIGH-6 (T-6): filter batal/retur ditegakkan + disclosure transparan.

Investigasi T-6 (reproduksi nyata): instruksi prompt "WAJIB filter batal/retur"
TIDAK selalu dipatuhi LLM sehingga angka bisnis bisa lebih tinggi dari
seharusnya tanpa pemberitahuan — F1 "TAMPILKAN DATA PENJUALAN 2025" (LLM patuh)
= 350 baris, H4 "data untt penjualn 2025" (LLM tidak patuh) = 366 baris, H3
"srvt_wo 2025" = 500 baris tanpa `batal=false`.

Yang diuji di sini: strategi hybrid 3 langkah (repair deterministik -> status
disclosure `filter_batal_retur` -> hormati permintaan eksplisit user) di
`vanna_engine.py`, termasuk kontrak payload yang dirender frontend.
"""
from contextlib import ExitStack
from unittest.mock import AsyncMock, MagicMock, patch

import json

import pytest
import sqlglot

from app.services.vanna_engine import (
    FILTER_BATAL_RETUR_APPLIED,
    FILTER_BATAL_RETUR_MISSING,
    FILTER_BATAL_RETUR_USER_INCLUDE,
    TABEL_TRANSAKSI_WAJIB_FILTER,
    _agregasi_status_filter_batal,
    _terapkan_filter_batal_retur,
    _user_minta_inklusi_batal,
    jalankan_mode_vanna,
)

SQL_PENJUALAN_TANPA_FILTER = (
    "SELECT EXTRACT(YEAR FROM tanggal)::INT AS tahun, "
    "COUNT(nomor) AS unit_terjual, COALESCE(SUM(hjakhir), 0) AS omzet "
    "FROM untt_penjualan "
    "WHERE EXTRACT(YEAR FROM tanggal) = 2025 "
    "GROUP BY 1 ORDER BY 1"
)


# ---------------------------------------------------------------------------
# Step 1 — deteksi + repair otomatis
# ---------------------------------------------------------------------------
def test_query_penjualan_tanpa_filter_direpair():
    """1. LLM lupa filter (kasus H4) -> direpair deterministik, status `applied`."""
    hasil, status = _terapkan_filter_batal_retur(
        SQL_PENJUALAN_TANPA_FILTER, "data untt penjualn 2025")

    assert status == FILTER_BATAL_RETUR_APPLIED
    assert "batal = false" in hasil
    assert "retur = false" in hasil
    # Predikat wajib mendarat DI DALAM klausa WHERE (sebelum GROUP BY),
    # bukan ditempel di ekor kueri.
    assert hasil.index("batal = false") < hasil.index("GROUP BY")
    # Hasil repair tetap satu statement SELECT yang valid.
    assert len([s for s in sqlglot.parse(hasil, read="postgres") if s is not None]) == 1


def test_query_penjualan_dengan_filter_dibiarkan():
    """2. Filter sudah ada -> TIDAK boleh diubah / dobel filter."""
    sql = ("SELECT nomor FROM untt_penjualan "
           "WHERE batal = false AND retur = false "
           "AND EXTRACT(YEAR FROM tanggal) = 2025")
    hasil, status = _terapkan_filter_batal_retur(sql, "penjualan 2025")

    assert status == FILTER_BATAL_RETUR_APPLIED
    assert hasil == sql
    assert hasil.lower().count("batal") == 1
    assert hasil.lower().count("retur") == 1


@pytest.mark.parametrize("bentuk", [
    # Bentuk pengecualian yang sudah dipakai kode repo (composer/komparasi).
    "SELECT sum(hjakhir) FROM untt_penjualan "
    "WHERE NOT COALESCE(batal, FALSE) AND NOT COALESCE(retur, FALSE)",
    "SELECT count(*) FROM untt_penjualan p "
    "WHERE NOT coalesce(p.batal, false) AND NOT coalesce(p.retur, false)",
    "SELECT count(*) FROM untt_penjualan WHERE batal IS FALSE AND retur IS FALSE",
    "SELECT count(*) FROM untt_penjualan WHERE batal = 0 AND retur <> true",
])
def test_bentuk_filter_kanonik_lain_dikenali(bentuk):
    """Varian pengecualian yang sah harus dikenali -> tidak direpair ulang."""
    hasil, status = _terapkan_filter_batal_retur(bentuk, "penjualan 2025")
    assert status == FILTER_BATAL_RETUR_APPLIED
    assert hasil == bentuk


@pytest.mark.parametrize("sql, wajib, terlarang", [
    # srvt_wo / srvt_faktur tidak punya kolom `retur` (hasil introspeksi
    # tenants.schema_config_json) -> cukup `batal = false`.
    ("SELECT nomor FROM srvt_wo WHERE EXTRACT(YEAR FROM tanggal) = 2025",
     "batal = false", "retur"),
    ("SELECT COALESCE(SUM(grandtotal), 0) FROM srvt_faktur "
     "WHERE tanggal >= '2025-01-01'", "batal = false", "retur"),
    # untt_pembelian PUNYA kolom retur (keputusan owner) -> wajib dua-duanya.
    ("SELECT count(*) FROM untt_pembelian "
     "WHERE EXTRACT(YEAR FROM tglinvoice) = 2025", "retur = false", None),
])
def test_kolom_wajib_per_tabel(sql, wajib, terlarang):
    hasil, status = _terapkan_filter_batal_retur(sql, "laporan 2025")
    assert status == FILTER_BATAL_RETUR_APPLIED
    assert "batal = false" in hasil
    assert wajib in hasil
    if terlarang:
        assert terlarang not in hasil.lower()


def test_query_multi_tabel_dikualifikasi_alias():
    """Query >1 tabel -> predikat wajib berkualifikasi (hindari ambiguitas)."""
    sql = ("SELECT p.nomor, w.nomor FROM untt_penjualan p "
           "JOIN srvt_wo w ON w.nomor = p.nomor")
    hasil, status = _terapkan_filter_batal_retur(sql, "penjualan dan servis 2025")

    assert status == FILTER_BATAL_RETUR_APPLIED
    assert "p.batal = false" in hasil
    assert "p.retur = false" in hasil
    assert "w.batal = false" in hasil


def test_kolom_milik_tabel_lain_tidak_dianggap_memenuhi():
    """`p.batal = false` TIDAK boleh dianggap memenuhi kewajiban srvt_wo."""
    sql = ("SELECT count(*) FROM untt_penjualan p "
           "JOIN srvt_wo w ON w.nomor = p.nomor "
           "WHERE p.batal = false AND p.retur = false")
    hasil, status = _terapkan_filter_batal_retur(sql, "penjualan dan servis 2025")

    assert status == FILTER_BATAL_RETUR_APPLIED
    assert "w.batal = false" in hasil


# ---------------------------------------------------------------------------
# Step 1 (jalur gagal) — repair tidak aman -> `missing`, kueri TIDAK ditolak
# ---------------------------------------------------------------------------
def test_repair_gagal_set_missing():
    """4. SQL dengan subquery dalam -> status `missing`, bukan crash/reject."""
    sql = ("SELECT * FROM (SELECT nomor, hjakhir FROM untt_penjualan) sub "
           "WHERE sub.hjakhir > 0")
    hasil, status = _terapkan_filter_batal_retur(sql, "data penjualan 2025")

    assert status == FILTER_BATAL_RETUR_MISSING
    assert hasil == sql  # tetap dijalankan apa adanya + warning di UI


@pytest.mark.parametrize("sql", [
    # CTE: tabel hidup di dalam CTE, titik sisip predikat tidak tunggal.
    "WITH x AS (SELECT nomor FROM untt_penjualan) SELECT nomor FROM x",
    # UNION: predikat harus masuk ke SETIAP cabang -> jangan ditulis ulang.
    ("SELECT count(*) FROM untt_penjualan WHERE batal = false "
     "UNION ALL SELECT count(*) FROM srvt_wo WHERE batal = false"),
    # Outer join: predikat WHERE akan mengubah semantik LEFT JOIN.
    "SELECT p.nomor FROM untt_penjualan p "
    "LEFT JOIN srvt_faktur f ON f.nomor_wo = p.nomor",
])
def test_struktur_tak_aman_tidak_ditulis_ulang(sql):
    hasil, status = _terapkan_filter_batal_retur(sql, "data penjualan 2025")
    assert status == FILTER_BATAL_RETUR_MISSING
    assert hasil == sql


def test_outer_join_ke_tabel_non_transaksi_tetap_direpair():
    """LEFT JOIN ke tabel dimensi bukan alasan membatalkan repair."""
    sql = ("SELECT p.nomor FROM untt_penjualan p "
           "LEFT JOIN untt_datakendaraan dk ON dk.norangka = p.norangka "
           "WHERE p.hjakhir > 0")
    hasil, status = _terapkan_filter_batal_retur(sql, "penjualan 2025")

    assert status == FILTER_BATAL_RETUR_APPLIED
    assert "p.batal = false" in hasil and "p.retur = false" in hasil


def test_query_tanpa_tabel_transaksi_tanpa_metadata():
    """Kueri non-transaksi -> tidak ada kewajiban filter, tidak ada disclosure."""
    sql = "SELECT count(*) FROM glbm_customer"
    hasil, status = _terapkan_filter_batal_retur(sql, "jumlah customer")
    assert status is None
    assert hasil == sql


# ---------------------------------------------------------------------------
# Step 3 — hormati permintaan eksplisit user
# ---------------------------------------------------------------------------
def test_user_minta_inklusi_batal():
    """3. User eksplisit minta batal -> hormati, SQL TIDAK ditambah filter."""
    sql = ("SELECT count(*) FROM untt_penjualan "
           "WHERE EXTRACT(YEAR FROM tanggal) = 2025")
    hasil, status = _terapkan_filter_batal_retur(
        sql, "tampilkan penjualan 2025 termasuk yang batal")

    assert status == FILTER_BATAL_RETUR_USER_INCLUDE
    assert hasil == sql
    assert "batal = false" not in hasil


@pytest.mark.parametrize("question", [
    "data penjualan dengan retur",
    "sertakan yang batal",
    "hitung juga transaksi yang dibatalkan",
    "jangan filter batal",
    "semua transaksi termasuk retur",
])
def test_frasa_inklusi_eksplisit_dikenali(question):
    assert _user_minta_inklusi_batal(question) is True


@pytest.mark.parametrize("question", [
    "tampilkan penjualan 2025",
    "tampilkan SEMUA transaksi penjualan 2025",  # keputusan owner: tidak memicu
    "berapa unit yang batal tahun 2025",         # menanyakan, bukan minta inklusi
    "jangan tampilkan yang batal",
])
def test_bukan_permintaan_inklusi(question):
    assert _user_minta_inklusi_batal(question) is False


def test_semua_transaksi_tetap_difilter():
    """'semua transaksi' bukan permintaan inklusi -> filter tetap ditegakkan."""
    hasil, status = _terapkan_filter_batal_retur(
        "SELECT count(*) FROM untt_penjualan",
        "tampilkan semua transaksi penjualan 2025")
    assert status == FILTER_BATAL_RETUR_APPLIED
    assert "batal = false" in hasil


def test_kebijakan_tabel_transaksi_lengkap():
    assert set(TABEL_TRANSAKSI_WAJIB_FILTER) == {
        "untt_penjualan", "untt_pembelian", "srvt_wo", "srvt_faktur"}


# ---------------------------------------------------------------------------
# Step 2 — kontrak payload yang dirender frontend (jalur vanna end-to-end)
# ---------------------------------------------------------------------------
class _AsyncContextManager:
    def __init__(self, val):
        self.val = val

    async def __aenter__(self):
        return self.val

    async def __aexit__(self, *args):
        pass


def _mock_klasifikasi_tembus():
    """Bypass klasifikasi agar langsung ke jalur SQL (pola test_vanna_engine)."""
    return [
        patch("app.services.vanna_engine._is_explanatory_question", return_value=False),
        patch("app.services.vanna_engine._is_conversational_question", return_value=False),
        patch("app.services.vanna_engine._is_data_cutoff_question", return_value=None),
        patch("app.services.vanna_engine.is_schema_map_question", return_value=False),
        patch("app.services.vanna_engine.deteksi_topik_eksplisit", return_value=None),
        patch("app.services.vanna_engine.pisahkan_intent_llm", new=AsyncMock(return_value=None)),
        patch("app.services.vanna_engine.deteksi_topik_riwayat_percakapan",
              new=AsyncMock(return_value=None)),
    ]


async def _jalankan_vanna(question, sql_llm):
    """Jalankan jalur vanna dengan LLM palsu; return (response, sql_dieksekusi)."""
    dieksekusi = []

    async def fake_llm(sys_msg, prompt, cfg):
        return "```sql\n%s\n```" % sql_llm

    async def fake_verify_execute(pool, sql, sc, **kwargs):
        dieksekusi.append(sql)
        return {
            "verdict": {"ok": True, "gate": None, "reason": "lolos", "detail": {}},
            "result": {"columns": ["tahun", "unit_terjual"], "rows": [[2025, 350]],
                       "row_count": 1, "duration_ms": 1, "truncated": False},
        }

    fake_core_pool = AsyncMock()
    fake_core_pool.fetchrow = AsyncMock(return_value=None)
    fake_core_pool.fetch = AsyncMock(return_value=[])
    fake_core_pool.fetchval = AsyncMock(return_value=1)
    fake_core_pool.execute = AsyncMock()
    fake_conn = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_conn.fetch = AsyncMock(return_value=[{"tahun": 2025, "unit_terjual": 350}])
    pool = MagicMock()
    pool.acquire.return_value = _AsyncContextManager(fake_conn)
    tpm = AsyncMock()
    tpm.get_pool = AsyncMock(return_value=pool)
    tenant = {"tenant_id": 1, "branch_code": "TST_01",
              "schema_config_json": {"tables": {
                  "untt_penjualan": {"columns": [{"name": "tahun"},
                                                 {"name": "unit_terjual"}]}}}}
    with ExitStack() as st:
        for p in _mock_klasifikasi_tembus():
            st.enter_context(p)
        st.enter_context(patch("app.services.vanna_engine.resolve_tenant",
                               return_value=tenant))
        st.enter_context(patch("app.services.vanna_engine.resolve_ai_config",
                               return_value={"model": "t"}))
        st.enter_context(patch("app.services.vanna_engine.ambil_konteks_vanna",
                               return_value=("ctx", [])))
        st.enter_context(patch("app.services.vanna_engine.muat_kb_gabungan",
                               return_value={"tabel_dilarang": []}))
        st.enter_context(patch("app.services.vanna_engine.verify_and_execute",
                               new=fake_verify_execute))
        res = await jalankan_mode_vanna(
            fake_core_pool, tpm, {"user_id": 1, "username": "t"},
            question, "TST_01", llm_call_fn=fake_llm)
    return res, dieksekusi


@pytest.mark.anyio
async def test_payload_applied_dan_sql_dieksekusi_sudah_difilter():
    """Kasus H4 end-to-end: SQL LLM tanpa filter -> yang DIEKSEKUSI sudah
    difilter, dan payload membawa status disclosure `applied`."""
    sql_llm = ("SELECT EXTRACT(YEAR FROM tanggal)::INT AS tahun, "
               "COUNT(nomor) AS unit_terjual FROM untt_penjualan "
               "WHERE EXTRACT(YEAR FROM tanggal) = 2025 GROUP BY 1")
    res, dieksekusi = await _jalankan_vanna("data untt penjualn 2025", sql_llm)

    assert res["source"] == "vanna"
    assert res["filter_batal_retur"] == FILTER_BATAL_RETUR_APPLIED
    assert len(dieksekusi) == 1
    assert "batal = false" in dieksekusi[0]
    assert "retur = false" in dieksekusi[0]
    # Transparansi: SQL di response = SQL yang benar-benar dieksekusi.
    assert res["sql"] == dieksekusi[0]


@pytest.mark.anyio
async def test_payload_user_requested_include_tidak_dipaksa_filter():
    """Permintaan inklusi batal tetap menjaga rincian bulanan laporan."""
    sql_llm = ("SELECT DATE_TRUNC('month', tanggal)::date AS bulan, "
               "COUNT(nomor) AS unit_terjual, SUM(hjakhir) AS total_omzet "
               "FROM untt_penjualan "
               "WHERE EXTRACT(YEAR FROM tanggal) = 2025 GROUP BY 1")
    res, dieksekusi = await _jalankan_vanna(
        "tampilkan penjualan 2025 termasuk yang batal", sql_llm)

    assert res["filter_batal_retur"] == FILTER_BATAL_RETUR_USER_INCLUDE
    assert len(dieksekusi) == 1
    assert "batal = false" not in dieksekusi[0]


@pytest.mark.anyio
async def test_payload_tanpa_tabel_transaksi_tidak_ada_kunci():
    """Kueri non-transaksi tidak mengirim kunci disclosure sama sekali."""
    sql_llm = "SELECT count(*) AS jumlah FROM glbm_customer"
    res, _ = await _jalankan_vanna("jumlah customer", sql_llm)

    assert res["source"] == "vanna"
    assert "filter_batal_retur" not in res


# ---------------------------------------------------------------------------
# Jalur multi-tab (fanout) — helper yang sama + satu disclosure agregat
# ---------------------------------------------------------------------------
def test_agregasi_status_multi_tab_prioritas_konservatif():
    A, M, U = (FILTER_BATAL_RETUR_APPLIED, FILTER_BATAL_RETUR_MISSING,
               FILTER_BATAL_RETUR_USER_INCLUDE)
    # Tidak ada tab yang menyentuh tabel transaksi -> tidak ada disclosure.
    assert _agregasi_status_filter_batal([None, None]) is None
    assert _agregasi_status_filter_batal([]) is None
    assert _agregasi_status_filter_batal([A]) == A
    # "missing" (ada yang tak bisa dipastikan) menang -> warning, bukan klaim aman.
    assert _agregasi_status_filter_batal([A, M]) == M
    assert _agregasi_status_filter_batal([A, U]) == U
    assert _agregasi_status_filter_batal([U, M]) == M


@pytest.mark.anyio
async def test_fanout_tab_llm_direpair_dan_didisclose():
    """Multi-tab: SQL tiap tab dari LLM ditegakkan filternya sebelum eksekusi,
    dan payload membawa SATU status disclosure agregat."""
    dieksekusi = []

    async def fake_verify(pool, sql, sc, **kw):
        dieksekusi.append(sql)
        return {
            "verdict": {"ok": True, "gate": None, "reason": "lolos",
                        "detail": {"final_sql": sql, "tabel_direferensikan": []}},
            "result": {"columns": ["total_unit"], "rows": [[350]],
                       "row_count": 1, "duration_ms": 1, "truncated": False},
        }

    class FakeRecord(dict):
        pass

    fake_conn = AsyncMock()

    async def fetch_catat(sql, *a, **kw):
        dieksekusi.append(sql)
        return [FakeRecord({"total_unit": 350})]

    fake_conn.execute = AsyncMock()
    fake_conn.fetch = AsyncMock(side_effect=fetch_catat)
    fake_core_pool = AsyncMock()
    fake_core_pool.fetchrow = AsyncMock(return_value=None)
    fake_core_pool.fetchval = AsyncMock(return_value=123)
    fake_core_pool.execute = AsyncMock()
    pool = MagicMock()
    pool.acquire.return_value = _AsyncContextManager(fake_conn)
    tpm = AsyncMock()
    tpm.get_pool = AsyncMock(return_value=pool)

    llm_json = json.dumps({
        "sub_mobil": ("SELECT count(*) AS total_unit FROM untt_penjualan "
                      "WHERE EXTRACT(YEAR FROM tanggal) = 2025"),
        "sub_servis": ("SELECT count(*) AS total_pkb FROM srvt_wo "
                       "WHERE EXTRACT(YEAR FROM tanggal) = 2025"),
    })

    async def mock_llm(sys_msg, prompt, cfg):
        return "```json\n%s\n```" % llm_json

    tenant = {"tenant_id": 1, "branch_code": "TST_01",
              "schema_config_json": {"tables": {
                  "untt_penjualan": {"columns": [{"name": "tahun"}]}}}}
    with patch("app.services.vanna_engine.resolve_tenant", return_value=tenant), \
         patch("app.services.vanna_engine.resolve_ai_config", return_value={}), \
         patch("app.services.vanna_engine.ambil_konteks_vanna",
               return_value=("Context...", [])), \
         patch("app.services.vanna_engine.muat_kb_gabungan",
               return_value={"tabel_dilarang": []}), \
         patch("app.services.vanna_engine.verify_and_execute", new=fake_verify):
        res = await jalankan_mode_vanna(
            fake_core_pool, tpm, {"user_id": 1, "username": "t"},
            "tampilkan penjualan mobil dan servis bengkel", "TST_01",
            llm_call_fn=mock_llm)

    assert res["is_multi_tab"] is True
    assert res["filter_batal_retur"] == FILTER_BATAL_RETUR_APPLIED
    # Setiap tab benar-benar dieksekusi dengan filter batal/retur.
    assert len(dieksekusi) == 2
    for sql in dieksekusi:
        assert "batal = false" in sql
    assert sum("retur = false" in s for s in dieksekusi) == 1  # hanya untt_penjualan

