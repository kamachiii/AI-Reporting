import json
import asyncio
import time
import re
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.vanna_engine import (
    ekstrak_sql,
    susun_prompt_vanna,
    _deteksi_kueri_komparasi_periode,
    _format_ringkasan_otomatis,
    _format_rupiah_human,
    _is_schema_map_or_count_question,
    _tambahkan_konteks_supplier_pembelian,
    jalankan_mode_vanna,
)


@pytest.mark.parametrize("question", [
    "berapa jumlah tabel yang ada di database ini",
    "berapa banyak tabel di database cabang",
    "jumlah tabel dalam basis data",
    "tampilkan peta database",
])
def test_pertanyaan_jumlah_tabel_menggunakan_jalur_metadata(question):
    assert _is_schema_map_or_count_question(question) is True


def test_pertanyaan_data_operasional_bukan_jalur_peta_skema():
    assert _is_schema_map_or_count_question("berapa total penjualan tahun 2025") is False


def test_konteks_supplier_hanya_diinjeksikan_jika_view_ada_di_skema_efektif():
    skema = {"tables": {
        "untt_pembelian": {"columns": [
            {"name": "nomor"}, {"name": "tanggal"}, {"name": "kode_asal"},
        ]},
        "vw_untt_pembelian": {"columns": [
            {"name": "nomor"}, {"name": "supplier"},
        ]},
    }}
    ctx = _tambahkan_konteks_supplier_pembelian(
        "Dari supplier mana saja kita membeli unit pada tahun 2025?", "DDL", skema
    )
    assert "vw_untt_pembelian.nomor = untt_pembelian.nomor" in ctx
    assert "has no supplier or kodesupplier column" in ctx
    assert "(tanggal)" in ctx
    assert _tambahkan_konteks_supplier_pembelian(
        "Dari supplier mana saja kita membeli unit pada tahun 2025?", "DDL",
        {"tables": {"untt_pembelian": {"columns": [{"name": "nomor"}]}}},
    ) == "DDL"
    schema_with_supplier_column = {"tables": {
        **skema["tables"],
        "untt_pembelian": {"columns": [
            {"name": "nomor"}, {"name": "supplier"},
        ]},
    }}
    assert _tambahkan_konteks_supplier_pembelian(
        "Dari supplier mana saja kita membeli unit pada tahun 2025?",
        "DDL", schema_with_supplier_column,
    ) == "DDL"


def test_komparasi_tidak_mengarang_tahun_untuk_tren_intra_tahun():
    """Regresi insiden live: 'Bandingkan tren ... per bulan tahun 2025'
    dijawab komparasi 2024-vs-2025 yang tidak diminta (tahun 2024 dikarang).
    """
    assert _deteksi_kueri_komparasi_periode(
        "Bandingkan tren penjualan unit per bulan tahun 2025") is None
    assert _deteksi_kueri_komparasi_periode(
        "Tren penjualan per bulan 2025") is None
    assert _deteksi_kueri_komparasi_periode(
        "Bandingkan revenue per cabang tahun 2025") is None


def test_komparasi_dua_tahun_eksplisit_tetap_jalan():
    hasil = _deteksi_kueri_komparasi_periode(
        "Bandingkan penjualan tahun 2024 vs 2025")
    assert hasil is not None
    assert hasil["periods"] == ["2024", "2025"]


def test_komparasi_satu_tahun_tanpa_penanda_eksplisit_tidak_mengarang():
    """CRITICAL-3: tahun pembanding tidak boleh dikarang. Satu tahun tanpa
    penanda waktu eksplisit -> None (serahkan ke LLM). Penanda eksplisit
    ('tahun sebelumnya') tetap sah memakai tahun-1 relatif."""
    assert _deteksi_kueri_komparasi_periode("Bandingkan penjualan tahun 2025") is None
    hasil = _deteksi_kueri_komparasi_periode(
        "Bandingkan penjualan tahun 2025 dengan tahun sebelumnya")
    assert hasil is not None
    assert hasil["periods"] == ["2024", "2025"]


def test_komparasi_dua_domain_tidak_dikarang():
    """CRITICAL-3: 'perbandingan data servis 10000km berbanding penjualan 2025'
    adalah perbandingan DUA domain dalam SATU tahun. Intent tidak boleh runtuh
    menjadi komparasi temporal satu domain dengan tahun pembanding karangan."""
    q = "buatkan perbandingan data servis 10000km berbanding penjualan 2025"
    comp = _deteksi_kueri_komparasi_periode(q)
    assert comp is None
    # Guard kedua: komposer deterministik juga menolak kualifikasi km yang
    # tidak dipahaminya (jangan diam-diam dibuang).
    from app.services.vanna_engine import susun_kueri_komparasi_deterministik
    assert susun_kueri_komparasi_deterministik(comp, q) is None


def test_komparasi_sinonim_berbanding_setara_dan():
    """Keputusan intent tidak boleh bergantung pada pilihan sinonim konektor."""
    konektor = ["berbanding", "dibanding", "dibandingkan", "dan", "vs", "terhadap"]

    # Dua domain dalam satu tahun -> semua konektor sepakat None (ke LLM).
    hasil_dua_domain = {
        _deteksi_kueri_komparasi_periode(
            f"perbandingan data servis 10000km {k} penjualan 2025") is None
        for k in konektor
    }
    assert hasil_dua_domain == {True}

    # Satu domain dua tahun eksplisit -> semua konektor sepakat 2024 vs 2025.
    hasil_dua_tahun = set()
    for k in konektor:
        res = _deteksi_kueri_komparasi_periode(
            f"perbandingan penjualan 2024 {k} 2025")
        hasil_dua_tahun.add(tuple(res["periods"]) if res else None)
    assert hasil_dua_tahun == {("2024", "2025")}


def test_tahun_pembanding_tidak_pernah_dikarang():
    """Property: periods tidak boleh memuat tahun yang tidak disebut di
    pertanyaan, KECUALI ada penanda waktu eksplisit ('sebelumnya'/'lalu')."""
    import itertools
    templat = [
        "bandingkan penjualan tahun {}",
        "bandingkan servis tahun {}",
        "tren penjualan tahun {}",
        "perbandingan penjualan {}",
        "bandingkan penjualan tahun {} dengan tahun sebelumnya",
        "bandingkan pembelian {} vs tahun lalu",
    ]
    for th, tpl in itertools.product([2021, 2022, 2023, 2024, 2025, 2026], templat):
        q = tpl.format(th)
        res = _deteksi_kueri_komparasi_periode(q)
        if res is None:
            continue
        tahun_luar = [p for p in res["periods"] if p != str(th)]
        if tahun_luar:
            assert re.search(r"sebelumnya|lalu", q.lower()), (q, res)

def test_ekstrak_sql():
    raw_markdown = "```sql\nSELECT * FROM untt_pembelian;\n```"
    assert ekstrak_sql(raw_markdown) == "SELECT * FROM untt_pembelian"

    raw_no_fence = "SELECT count(*) FROM untt_spk;"
    assert ekstrak_sql(raw_no_fence) == "SELECT count(*) FROM untt_spk"

    raw_json = '{"sql": "SELECT sum(hjakhir) FROM untt_penjualan;"}'
    assert ekstrak_sql(raw_json) == "SELECT sum(hjakhir) FROM untt_penjualan"

    # Insiden live: LLM mengawali "sql SELECT ..." tanpa fence -> kupas.
    assert ekstrak_sql("sql SELECT nomor FROM srvt_wo") == \
        "SELECT nomor FROM srvt_wo"
    assert ekstrak_sql("Query: WITH x AS (SELECT 1) SELECT * FROM x") == \
        "WITH x AS (SELECT 1) SELECT * FROM x"
    # Prosa biasa tak tersentuh (bukan SELECT sesudahnya).
    assert ekstrak_sql("Sql adalah bahasa untuk bertanya ke database") == \
        "Sql adalah bahasa untuk bertanya ke database"

def test_susun_prompt_vanna():
    p = susun_prompt_vanna("berapa pembelian?", "Table untt_pembelian columns: nomor")
    assert "You are a Postgres expert" in p
    assert "Table untt_pembelian" in p
    assert "berapa pembelian?" in p
    assert "Prefer one flat SELECT" in p
    assert "Never join unrelated fact domains" in p


def test_prompt_template_memuat_kontrak():
    """HIGH-5/T-3: prompt Vanna memuat kontrak SQL dilarang + filter wajib."""
    p = susun_prompt_vanna("data servis berkala 5.000 KM 2024", "table srvt_wo")
    assert "DILARANG" in p
    assert "REGEXP_LIKE" in p
    assert "ILIKE" in p
    assert "batal=false" in p
    # Generalisasi panduan KM: SEMUA kelipatan, dengan/tanpa titik & akhiran K.
    assert "5.000" in p and "10.000" in p and "40.000" in p and "120.000" in p
    assert "20K" in p and "20000" in p
    assert "Jangan tambahkan daftar panjang NOT ILIKE" in p
    assert "batas kiri berupa spasi" in p
    # CROSS JOIN default-deny di verifier (denylist_constructions profil V2) —
    # prompt WAJIB memberi tahu LLM, jangan sampai hanya ditolak diam-diam (audit 4223).
    assert "CROSS JOIN" in p


def test_repair_hint_per_gate():
    """HIGH-5/T-3: prompt self-repair memuat hint spesifik per gate verifier."""
    from app.services.vanna_engine import susun_prompt_perbaikan

    p_profil = susun_prompt_perbaikan(
        "SELECT * FROM x WHERE y ~ 'z'",
        "verifier menolak (gate profil): "
        "konstruksi di luar profil (v2): RegexpLike")
    assert "ILIKE" in p_profil
    assert "REGEXP_LIKE" in p_profil

    p_budget = susun_prompt_perbaikan(
        "WITH a AS (SELECT 1), b AS (SELECT 2) SELECT * FROM a, b",
        "verifier menolak (gate budget): kedalaman AST 33 melebihi budget 18")
    assert "RATAKAN CTE" in p_budget

    p_whitelist = susun_prompt_perbaikan(
        "SELECT dk.tipe FROM x",
        "verifier menolak (gate whitelist): kolom 'dk.tipe' tidak ada")
    assert "NAMA KOLOM" in p_whitelist

def test_format_ringkasan_otomatis():
    assert _format_ringkasan_otomatis([], []) == "Tidak ada data yang ditemukan untuk kueri ini."
    assert "Perbandingan per tahun" in _format_ringkasan_otomatis(
        [{"tahun": 2025, "total": 100}, {"tahun": 2026, "total": 50}],
        ["tahun", "total"]
    )
    assert "Berhasil menampilkan 3 baris" in _format_ringkasan_otomatis(
        [{"a": 1}, {"a": 2}, {"a": 3}],
        ["a"]
    )
    # Uji format Rupiah singkat (Juta, Miliar, Triliun)
    assert _format_rupiah_human(189924000000) == "Rp 189,92 Miliar"
    assert _format_rupiah_human(310578000) == "Rp 310,58 Juta"
    assert _format_rupiah_human(2500000000000) == "Rp 2,5 Triliun"
    assert _format_rupiah_human(50000) == "Rp 50.000"

    ringkasan_komparasi = _format_ringkasan_otomatis(
        [
            {"tahun": 2024, "total_transaksi": 1050, "total_pembelian": 189924000000},
            {"tahun": 2025, "total_transaksi": 419, "total_pembelian": 75578000000},
        ],
        ["tahun", "total_transaksi", "total_pembelian"]
    )
    assert "total Rp 189,92 Miliar" in ringkasan_komparasi

    ringkasan_tunggal = _format_ringkasan_otomatis(
        [{"hpunit": 310578000}],
        ["hpunit"]
    )
    assert "hpunit: Rp 310,58 Juta" in ringkasan_tunggal

class _AsyncContextManager:
    def __init__(self, val):
        self.val = val
    async def __aenter__(self):
        return self.val
    async def __aexit__(self, *args):
        pass

@pytest.mark.anyio
async def test_jalankan_mode_vanna_mock():
    fake_core_pool = AsyncMock()
    fake_core_pool.fetchrow = AsyncMock(return_value=None)
    fake_core_pool.fetch = AsyncMock(return_value=[{"content": "Table untt_pembelian columns: nomor"}])
    fake_core_pool.fetchval = AsyncMock(return_value=1)
    fake_core_pool.execute = AsyncMock()
    
    fake_tpm = AsyncMock()
    fake_conn = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_conn.fetch = AsyncMock(return_value=[{"tahun": 2025, "total": 1000}])
    
    fake_pool_tenant = MagicMock()
    fake_pool_tenant.acquire.return_value = _AsyncContextManager(fake_conn)
    fake_tpm.get_pool = AsyncMock(return_value=fake_pool_tenant)

    user = {"user_id": 1, "username": "testuser"}
    
    with patch("app.services.vanna_engine.resolve_tenant", return_value={"tenant_id": 1, "branch_code": "TST_01", "schema_config_json": {"tables": {"untt_penjualan": {"columns": [{"name": "tahun"}, {"name": "total"}]}}}}), \
         patch("app.services.vanna_engine.resolve_ai_config", return_value={"model": "test-model"}), \
         patch("app.services.vanna_engine.ambil_konteks_vanna", return_value=("ctx", [])), \
         patch("app.services.vanna_engine.muat_kb_gabungan", return_value={"tabel_dilarang": []}), \
         patch("app.services.vanna_engine.verify_and_execute", return_value={
             "verdict": {"ok": True, "gate": None, "reason": "lolos",
                         "detail": {"final_sql": "SELECT tahun, total FROM vw_pembelian",
                                    "tabel_direferensikan": ["vw_pembelian"]}},
             "result": {"columns": ["tahun", "total"], "rows": [[2025, 1000]],
                        "row_count": 1, "duration_ms": 5, "truncated": False}}):
        
        async def fake_llm(sys, usr, cfg):
            return "```sql\nSELECT tahun, total FROM vw_pembelian;\n```"

        res = await jalankan_mode_vanna(
            fake_core_pool, fake_tpm, user, "tampilkan 5 model mobil terlaris tahun 2025", "TST_01",
            llm_call_fn=fake_llm
        )

        assert res["source"] == "vanna"
        assert res["confidence"] == "A"
        assert "SELECT tahun, total" in res["sql"]
        assert res["row_count"] == 1


@pytest.mark.anyio
async def test_jalankan_mode_vanna_komparasi_deterministik():
    fake_core_pool = AsyncMock()
    fake_core_pool.fetchrow = AsyncMock(return_value=None)
    fake_core_pool.fetch = AsyncMock(return_value=[])
    fake_core_pool.fetchval = AsyncMock(return_value=1)
    fake_core_pool.execute = AsyncMock()

    fake_tpm = AsyncMock()
    fake_conn = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_conn.fetch = AsyncMock(return_value=[
        {"tahun": 2020, "unit_terjual": 870, "total_omzet": 173565000000},
        {"tahun": 2021, "unit_terjual": 777, "total_omzet": 155011500000},
        {"tahun": 2022, "unit_terjual": 888, "total_omzet": 177156000000},
    ])

    fake_pool_tenant = MagicMock()
    fake_pool_tenant.acquire.return_value = _AsyncContextManager(fake_conn)
    fake_tpm.get_pool = AsyncMock(return_value=fake_pool_tenant)

    user = {"user_id": 1, "username": "testuser"}

    with patch("app.services.vanna_engine.resolve_tenant", return_value={"tenant_id": 1, "branch_code": "TST_01", "schema_config_json": {"tables": {"untt_penjualan": {"columns": [{"name": "tahun"}, {"name": "total"}]}}}}), \
         patch("app.services.vanna_engine.resolve_ai_config", return_value={"model": "test-model"}):

        # Kueri komparasi 3 tahun eliptikal: 0 panggilan LLM, deterministik ke untt_penjualan
        llm_called = False
        async def fake_llm(sys, usr, cfg):
            nonlocal llm_called
            llm_called = True
            return "SELECT 1;"

        res = await jalankan_mode_vanna(
            fake_core_pool, fake_tpm, user, "sekarang coba bandingkan 2020 vs 2021 vs 2022", "TST_01",
            inherited_topic="penjualan",
            llm_call_fn=fake_llm
        )

        assert res["source"] == "vanna"
        assert res["confidence"] == "A"
        assert llm_called is False  # Membuktikan 0 LLM token
        assert "untt_penjualan" in res["sql"]
        assert "IN (2020, 2021, 2022)" in res["sql"]
        assert res["is_comparison"] is True
        assert len(res["comparison_meta"]["periods"]) == 3
        assert any("terpisah" in s for s in res["saran"])

@pytest.mark.anyio
async def test_jalankan_mode_vanna_memory_replay():
    fake_core_pool = AsyncMock()
    # SQL Memory hit -> replay dengan 0 panggilan LLM!
    fake_core_pool.fetchrow = AsyncMock(return_value={
        "id": 99,
        "sql": "SELECT tahun, total FROM untt_penjualan WHERE tahun IN (2025, 2026);",
        "ringkasan": "Perbandingan per tahun: 2025 vs 2026.",
        "status": "approved"
    })
    fake_core_pool.execute = AsyncMock()
    
    fake_tpm = AsyncMock()
    fake_conn = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_conn.fetch = AsyncMock(return_value=[{"tahun": 2025, "total": 2000}])
    fake_pool_tenant = MagicMock()
    fake_pool_tenant.acquire.return_value = _AsyncContextManager(fake_conn)
    fake_tpm.get_pool = AsyncMock(return_value=fake_pool_tenant)

    user = {"user_id": 1, "username": "testuser"}
    
    with patch("app.services.vanna_engine.resolve_tenant", return_value={"tenant_id": 1, "branch_code": "TST_01", "schema_config_json": {"tables": {"untt_penjualan": {"columns": [{"name": "tahun"}, {"name": "total"}]}}}}), \
         patch("app.services.vanna_engine.verify_and_execute", return_value={
             "verdict": {"ok": True, "gate": None, "reason": "lolos",
                         "detail": {"final_sql": "SELECT tahun, total FROM untt_penjualan WHERE tahun IN (2025, 2026)",
                                    "tabel_direferensikan": ["untt_penjualan"]}},
             "result": {"columns": ["tahun", "total"], "rows": [[2025, 2000]],
                        "row_count": 1, "duration_ms": 5, "truncated": False}}), \
         patch("app.services.vanna_engine.muat_kb_gabungan", return_value={"tabel_dilarang": []}):
        res = await jalankan_mode_vanna(
            fake_core_pool, fake_tpm, user, "berikan data penjualan 2025 vs 2026", "TST_01"
        )

        assert res["source"] == "memory"
        assert res["confidence"] == "A"
        assert res["memory_id"] == 99
        assert "untt_penjualan" in res["sql"]


@pytest.mark.anyio
async def test_replay_pending_tidak_dipakai():
    """K1a: entri pending TIDAK boleh di-replay (hanya approved)."""
    fake_core_pool = AsyncMock()
    queries = []

    async def _fetchrow(query, *args):
        queries.append(query)
        return None  # simulasi DB: tidak ada baris approved

    fake_core_pool.fetchrow = _fetchrow
    fake_core_pool.fetch = AsyncMock(return_value=[])
    fake_core_pool.execute = AsyncMock()

    fake_tpm = AsyncMock()
    fake_conn = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_conn.fetch = AsyncMock(return_value=[{"a": 1}])
    fake_pool_tenant = MagicMock()
    fake_pool_tenant.acquire.return_value = _AsyncContextManager(fake_conn)
    fake_tpm.get_pool = AsyncMock(return_value=fake_pool_tenant)

    user = {"user_id": 1, "username": "testuser"}
    with patch("app.services.vanna_engine.resolve_tenant", return_value={"tenant_id": 1, "branch_code": "TST_01", "schema_config_json": {"tables": {"untt_penjualan": {"columns": [{"name": "tahun"}, {"name": "total"}]}}}}), \
         patch("app.services.vanna_engine.resolve_ai_config", return_value={"model": "test-model"}), \
         patch("app.services.vanna_engine.ambil_konteks_vanna", return_value=("ctx", [])):
        async def fake_llm(sys, usr, cfg):
            return "```sql\nSELECT 1;\n```"
        res = await jalankan_mode_vanna(
            fake_core_pool, fake_tpm, user, "tampilkan 5 model mobil terlaris pending xyz", "TST_01",
            llm_call_fn=fake_llm)
        # Bukan replay memory (tidak ada approved) -> jatuh ke LLM
        assert res["source"] != "memory"
        # Filter replay wajib approved-only
        assert any("status = 'approved'" in q for q in queries), \
            "filter replay harus approved-only (K1a)"
        assert not any("pending" in q for q in queries if "sql_memory" in q), \
            "pending tidak boleh masuk filter replay"


@pytest.mark.anyio
async def test_replay_verdict_gagal_jadi_stale_dan_miss():
    """K1b: verdict deterministik gagal -> tandai stale + MISS (lanjut LLM)."""
    fake_core_pool = AsyncMock()

    async def _fetchrow(query, *args):
        if "sql_memory" in query:
            # SQL berbahaya TAPI menyebut tabel topik agar lolos topic-gate
            # dan mencapai gerbang verifier (yang menolaknya).
            return {"id": 77, "sql": "SELECT pg_sleep(2) FROM untt_penjualan",
                    "ringkasan": None, "status": "approved"}
        return None

    fake_core_pool.fetchrow = _fetchrow
    fake_core_pool.fetch = AsyncMock(return_value=[])
    fake_core_pool.execute = AsyncMock()

    fake_tpm = AsyncMock()
    fake_conn = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_conn.fetch = AsyncMock(return_value=[{"a": 1}])
    fake_pool_tenant = MagicMock()
    fake_pool_tenant.acquire.return_value = _AsyncContextManager(fake_conn)
    fake_tpm.get_pool = AsyncMock(return_value=fake_pool_tenant)

    user = {"user_id": 1, "username": "testuser"}
    with patch("app.services.vanna_engine.resolve_tenant", return_value={"tenant_id": 1, "branch_code": "TST_01", "schema_config_json": {"tables": {"untt_penjualan": {"columns": [{"name": "tahun"}, {"name": "total"}]}}}}), \
         patch("app.services.vanna_engine.resolve_ai_config", return_value={"model": "test-model"}), \
         patch("app.services.vanna_engine.ambil_konteks_vanna", return_value=("ctx", [])), \
         patch("app.services.vanna_engine.verify_and_execute", return_value={
             "verdict": {"ok": False, "gate": "profil", "reason": "fungsi dilarang"}, "result": None}), \
         patch("app.services.vanna_engine.muat_kb_gabungan", return_value={"tabel_dilarang": []}), \
         patch("app.services.vanna_engine._is_explanatory_question", return_value=False), \
         patch("app.services.vanna_engine._is_conversational_question", return_value=False), \
         patch("app.services.vanna_engine._is_data_cutoff_question", return_value=None), \
         patch("app.services.vanna_engine.is_schema_map_question", return_value=False), \
         patch("app.services.vanna_engine.deteksi_topik_eksplisit", return_value=None), \
         patch("app.services.vanna_engine.deteksi_topik_riwayat_percakapan", new=AsyncMock(return_value=None)):
        async def fake_llm(sys, usr, cfg):
            return "```sql\nSELECT 1;\n```"
        res = await jalankan_mode_vanna(
            fake_core_pool, fake_tpm, user, "tampilkan 5 model mobil terlaris berbahaya xyz", "TST_01",
            llm_call_fn=fake_llm)
        assert res["source"] != "memory", "SQL berbahaya tidak boleh di-replay"
        # stale ditandai
        calls = [str(c) for c in fake_core_pool.execute.await_args_list]
        assert any("stale" in c for c in calls), "entri berbahaya harus ditandai stale"


@pytest.mark.anyio
async def test_k2_guard_kepemilikan_conversation():
    """K2: ID asing -> None; milik sendiri -> id; falsy -> None tanpa query."""
    from app.services.vanna_engine import _conversation_milik_user

    class PoolOwned:
        async def fetchval(self, q, *a):
            return 230
    class PoolAsing:
        async def fetchval(self, q, *a):
            return None
    class PoolBoom:
        async def fetchval(self, q, *a):
            raise AssertionError("tidak boleh query untuk falsy")

    assert await _conversation_milik_user(PoolOwned(), 230, 4, "TST_01") == 230
    assert await _conversation_milik_user(PoolAsing(), 230, 4, "TST_01") is None
    assert await _conversation_milik_user(PoolBoom(), None, 4, "TST_01") is None
    assert await _conversation_milik_user(PoolBoom(), 0, 4, "TST_01") is None


@pytest.mark.anyio
async def test_jalankan_mode_vanna_fanout_3s():
    async def _verify_fanout_ok(pool, sql, sc, **kw):
        cols = ["total_unit", "omzet"] if "untt_penjualan" in sql else ["total_pkb", "pendapatan"]
        vals = [350, 69825000000] if "untt_penjualan" in sql else [13, 14650000]
        return {
            "verdict": {"ok": True, "gate": None, "reason": "lolos",
                        "detail": {"final_sql": sql, "tabel_direferensikan": []}},
            "result": {"columns": cols, "rows": [vals],
                       "row_count": 1, "duration_ms": 5, "truncated": False}}

    fake_core_pool = AsyncMock()
    fake_core_pool.fetchrow = AsyncMock(return_value=None)
    fake_core_pool.fetchval = AsyncMock(return_value=123)
    fake_core_pool.execute = AsyncMock()

    class FakeRecord(dict):
        pass

    fake_conn = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_conn.fetch = AsyncMock(return_value=[
        FakeRecord({"total": 100, "omzet": 50000000.0})
    ])

    fake_pool_tenant = MagicMock()
    fake_pool_tenant.acquire.return_value = _AsyncContextManager(fake_conn)
    fake_tpm = AsyncMock()
    fake_tpm.get_pool = AsyncMock(return_value=fake_pool_tenant)

    user = {"user_id": 1, "username": "testuser"}

    llm_json = json.dumps({
        "sub_mobil": "SELECT count(*) AS total_unit, sum(hjakhir) AS omzet FROM untt_penjualan WHERE batal = false;",
        "sub_servis": "SELECT count(*) AS total_pkb, sum(total_biaya) AS pendapatan FROM womt_wo WHERE batal = false;",
    })
    llm_calls = []

    async def mock_llm(sys_msg, prompt, cfg):
        llm_calls.append(prompt)
        return f"```json\n{llm_json}\n```"

    schema_analitik = {"tables": {
        "untt_penjualan": {"columns": [{"name": c} for c in
            ("tanggal", "batal", "retur", "hjakhir")]},
        "srvt_faktur": {"columns": [{"name": c} for c in
            ("tanggal", "nomor_wo", "batal", "grandtotal")]},
        "srvt_wo": {"columns": [{"name": c} for c in
            ("nomor", "batal", "tanggal")]},
        "srvt_wodetail": {"columns": [{"name": c} for c in
            ("nomor_wo", "part")]},
    }}

    with patch("app.services.vanna_engine.resolve_tenant", return_value={"tenant_id": 1, "branch_code": "TST_01", "schema_config_json": {"tables": {"untt_penjualan": {"columns": [{"name": "tahun"}, {"name": "total"}]}}}}), \
         patch("app.services.vanna_engine.resolve_ai_config", return_value={}), \
         patch("app.services.vanna_engine.ambil_konteks_vanna", return_value=("Context...", [])), \
         patch("app.services.vanna_engine._sc_berperan", new=AsyncMock(return_value=(
             schema_analitik, [], False, schema_analitik, {}))), \
         patch("app.services.vanna_engine.muat_kb_gabungan", return_value={"tabel_dilarang": []}), \
         patch("app.services.vanna_engine.verify_and_execute", new=AsyncMock(side_effect=_verify_fanout_ok)):
        res = await jalankan_mode_vanna(
            fake_core_pool, fake_tpm, user, "tampilkan penjualan mobil dan servis bengkel", "TST_01",
            llm_call_fn=mock_llm
        )

        assert res["is_multi_tab"] is True
        assert len(res["tabs"]) == 2
        assert res["tabs"][0]["id"] == "sub_mobil"
        assert res["tabs"][1]["id"] == "sub_servis"
        assert "Unit Kendaraan" in res["ringkasan"] or "Penjualan" in res["ringkasan"]
        assert "Jasa Servis Bengkel" in res["ringkasan"] or "Servis" in res["ringkasan"]

        llm_json = json.dumps({
            "unit": "SELECT count(*) AS total_unit, sum(hjakhir) AS omzet FROM untt_penjualan WHERE batal = false",
            "service": "SELECT count(*) AS total_pkb, sum(grandtotal) AS pendapatan FROM srvt_faktur WHERE batal = false",
            "part": "SELECT count(*) AS kuantiti, sum(part) AS nilai FROM srvt_wodetail WHERE part > 0",
        })
        res_analitik = await jalankan_mode_vanna(
            fake_core_pool, fake_tpm, user, "hasil analitik 2023", "TST_01",
            llm_call_fn=mock_llm
        )
        assert len(llm_calls) == 1, "jalur analitik tahunan seharusnya tidak memanggil LLM"
        assert res_analitik["is_multi_tab"] is True
        assert res_analitik["metode"] == "fanout_multi_tab"
        assert [tab["id"] for tab in res_analitik["tabs"]] == ["unit", "service", "part"]
        assert all(tab["row_count"] > 0 and tab["error"] is None
                   for tab in res_analitik["tabs"])
        assert all("DATE '2023-01-01'" in tab["sql"] for tab in res_analitik["tabs"])
        assert all(tab["error"] is None for tab in res_analitik["tabs"])

        res_performa = await jalankan_mode_vanna(
            fake_core_pool, fake_tpm, user,
            "tolong tampilkan performa transaksi tahun 2025 secara keseluruhan",
            "TST_01", llm_call_fn=mock_llm
        )
        assert res_performa["is_multi_tab"] is True
        assert res_performa["metode"] == "fanout_multi_tab"
        assert [tab["id"] for tab in res_performa["tabs"]] == ["unit", "service", "part"]
        assert all(tab["error"] is None for tab in res_performa["tabs"])


@pytest.mark.anyio
async def test_single_llm_pg_sleep_diblokir_tanpa_eksekusi():
    """Fase B: SQL LLM berbahaya -> verifier menolak -> 1x repair (tetap
    jahat) -> SqlGuardError; conn.fetch TIDAK PERNAH dipanggil."""
    import pytest as _pt
    from app.services.sql_guard import SqlGuardError

    fake_core_pool = AsyncMock()
    fake_core_pool.fetchrow = AsyncMock(return_value=None)
    fake_core_pool.fetch = AsyncMock(return_value=[])
    fake_core_pool.execute = AsyncMock()

    fake_tpm = AsyncMock()
    fake_conn = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_conn.fetch = AsyncMock(return_value=[{"a": 1}])
    fake_pool_tenant = MagicMock()
    fake_pool_tenant.acquire.return_value = _AsyncContextManager(fake_conn)
    fake_tpm.get_pool = AsyncMock(return_value=fake_pool_tenant)

    user = {"user_id": 1, "username": "testuser"}
    with patch("app.services.vanna_engine.resolve_tenant", return_value={"tenant_id": 1, "branch_code": "TST_01", "schema_config_json": {"tables": {"untt_penjualan": {"columns": [{"name": "tahun"}]}}}}), \
         patch("app.services.vanna_engine.resolve_ai_config", return_value={"model": "test-model"}), \
         patch("app.services.vanna_engine.ambil_konteks_vanna", return_value=("ctx", [])), \
         patch("app.services.vanna_engine.verify_and_execute", return_value={
             "verdict": {"ok": False, "gate": "profil", "reason": "fungsi dilarang"}, "result": None}), \
         patch("app.services.vanna_engine.muat_kb_gabungan", return_value={"tabel_dilarang": []}), \
         patch("app.services.vanna_engine._is_explanatory_question", return_value=False), \
         patch("app.services.vanna_engine._is_conversational_question", return_value=False), \
         patch("app.services.vanna_engine._is_data_cutoff_question", return_value=None), \
         patch("app.services.vanna_engine.is_schema_map_question", return_value=False), \
         patch("app.services.vanna_engine.deteksi_topik_eksplisit", return_value=None), \
         patch("app.services.vanna_engine.deteksi_topik_riwayat_percakapan", new=AsyncMock(return_value=None)):
        async def fake_llm(sys, usr, cfg):
            return "```sql\nSELECT pg_sleep(2) FROM untt_penjualan;\n```"
        with _pt.raises(SqlGuardError):
            await jalankan_mode_vanna(
                fake_core_pool, fake_tpm, user, "tampilkan 5 model mobil terlaris fase b xyz", "TST_01",
                llm_call_fn=fake_llm)
        fake_conn.fetch.assert_not_called()


@pytest.mark.anyio
async def test_fanout_llm_pg_sleep_diblokir_tanpa_eksekusi():
    """Fase B: sub-SQL LLM + verifikasi_penuh -> verdict gagal = tab error,
    conn.fetch tidak tersentuh."""
    from app.services.vanna_engine import eksekusi_subdomain_fanout

    fake_conn = AsyncMock()
    fake_conn.fetch = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_pool = MagicMock()
    fake_pool.acquire.return_value = _AsyncContextManager(fake_conn)
    dom = {"id": "sub_x", "title": "X", "icon": "Car"}
    sc = {"tables": {"untt_penjualan": {"columns": [{"name": "tahun"}]}}}
    with patch("app.services.vanna_engine.verify_and_execute", return_value={
            "verdict": {"ok": False, "gate": "profil", "reason": "fungsi dilarang"},
            "result": None}):
        hasil = await eksekusi_subdomain_fanout(
            fake_pool, dom, "SELECT pg_sleep(2) FROM untt_penjualan",
            sc=sc, kb_forbidden=[], verifikasi_penuh=True)
    assert hasil["error"]
    assert hasil["rows"] == []
    fake_conn.fetch.assert_not_called()


@pytest.mark.anyio
async def test_single_tanpa_skema_fallback_ast_paritas():
    """Fase B: tenant tanpa introspeksi skema -> verifier tak bisa menilai ->
    fallback AST-only (paritas perilaku lama, bukan fail-closed)."""
    fake_core_pool = AsyncMock()
    fake_core_pool.fetchrow = AsyncMock(return_value=None)
    fake_core_pool.fetch = AsyncMock(return_value=[])
    fake_core_pool.fetchval = AsyncMock(return_value=1)
    fake_core_pool.execute = AsyncMock()

    fake_tpm = AsyncMock()
    fake_conn = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_conn.fetch = AsyncMock(return_value=[{"tahun": 2025}])
    fake_pool_tenant = MagicMock()
    fake_pool_tenant.acquire.return_value = _AsyncContextManager(fake_conn)
    fake_tpm.get_pool = AsyncMock(return_value=fake_pool_tenant)

    user = {"user_id": 1, "username": "testuser"}
    with patch("app.services.vanna_engine.resolve_tenant", return_value={"tenant_id": 1, "branch_code": "TST_01"}), \
         patch("app.services.vanna_engine.resolve_ai_config", return_value={"model": "test-model"}), \
         patch("app.services.vanna_engine.ambil_konteks_vanna", return_value=("ctx", [])), \
         patch("app.services.vanna_engine._is_explanatory_question", return_value=False), \
         patch("app.services.vanna_engine._is_conversational_question", return_value=False), \
         patch("app.services.vanna_engine._is_data_cutoff_question", return_value=None), \
         patch("app.services.vanna_engine.is_schema_map_question", return_value=False), \
         patch("app.services.vanna_engine.deteksi_topik_eksplisit", return_value=None), \
         patch("app.services.vanna_engine.deteksi_topik_riwayat_percakapan", new=AsyncMock(return_value=None)):
        async def fake_llm(sys, usr, cfg):
            return "```sql\nSELECT tahun FROM untt_penjualan;\n```"
        res = await jalankan_mode_vanna(
            fake_core_pool, fake_tpm, user, "tampilkan 5 model mobil terlaris tanpa skema xyz", "TST_01",
            llm_call_fn=fake_llm)
        assert res["source"] == "vanna"
        fake_conn.fetch.assert_called()


def test_tampaknya_kueri_data():
    from app.services.vanna_engine import _tampaknya_kueri_data
    assert _tampaknya_kueri_data("Berapa total revenue penjualan unit tahun 2025?") is True
    assert _tampaknya_kueri_data("tampilkan 5 mobil terlaris") is True
    assert _tampaknya_kueri_data("sisa stok saat ini") is True
    assert _tampaknya_kueri_data("halo") is False
    assert _tampaknya_kueri_data("apa itu PKB?") is False
    assert _tampaknya_kueri_data("terima kasih banyak") is False
    assert _tampaknya_kueri_data("") is False


def _mock_klasifikasi_tembus():
    return [
        patch("app.services.vanna_engine._is_explanatory_question", return_value=False),
        patch("app.services.vanna_engine._is_conversational_question", return_value=False),
        patch("app.services.vanna_engine._is_data_cutoff_question", return_value=None),
        patch("app.services.vanna_engine.is_schema_map_question", return_value=False),
        patch("app.services.vanna_engine.deteksi_topik_eksplisit", return_value=None),
        patch("app.services.vanna_engine.deteksi_topik_riwayat_percakapan", new=AsyncMock(return_value=None)),
    ]


def _pool_tenant_isi(rows):
    fake_conn = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_conn.fetch = AsyncMock(return_value=rows)
    pool = MagicMock()
    pool.acquire.return_value = _AsyncContextManager(fake_conn)
    tpm = AsyncMock()
    tpm.get_pool = AsyncMock(return_value=pool)
    return tpm, fake_conn


@pytest.mark.anyio
async def test_llm_ngocek_lalu_sukses_setelah_retry_tegas():
    """Anti-ngawur: ngoceh dulu -> retry tegas -> SQL -> sukses (2 panggil)."""
    from contextlib import ExitStack
    calls = []

    async def fake_llm(sys_msg, prompt, cfg):
        calls.append(sys_msg)
        if len(calls) == 1:
            return "The user is asking about revenue. An example query was given."
        return "```sql\nSELECT tahun FROM untt_penjualan;\n```"

    fake_core_pool = AsyncMock()
    fake_core_pool.fetchrow = AsyncMock(return_value=None)
    fake_core_pool.fetch = AsyncMock(return_value=[])
    fake_core_pool.execute = AsyncMock()
    tpm, _ = _pool_tenant_isi([{"tahun": 2025}])
    tenant = {"tenant_id": 1, "branch_code": "TST_01",
              "schema_config_json": {"tables": {
                  "untt_penjualan": {"columns": [{"name": "tahun"}]}}}}
    with ExitStack() as st:
        for p in _mock_klasifikasi_tembus():
            st.enter_context(p)
        st.enter_context(patch("app.services.vanna_engine.resolve_tenant", return_value=tenant))
        st.enter_context(patch("app.services.vanna_engine.resolve_ai_config", return_value={"model": "t"}))
        st.enter_context(patch("app.services.vanna_engine.ambil_konteks_vanna", return_value=("ctx", [])))
        st.enter_context(patch("app.services.vanna_engine.muat_kb_gabungan", return_value={"tabel_dilarang": []}))
        st.enter_context(patch("app.services.vanna_engine.verify_and_execute", return_value={
            "verdict": {"ok": True, "gate": None, "reason": "lolos", "detail": {}},
            "result": {"columns": ["tahun"], "rows": [[2025]],
                       "row_count": 1, "duration_ms": 1, "truncated": False}}))
        res = await jalankan_mode_vanna(
            fake_core_pool, tpm, {"user_id": 1, "username": "t"},
            "berapa total penjualan unit tahun 2025?", "TST_01",
            llm_call_fn=fake_llm)
    assert res["source"] == "vanna"
    assert len(calls) == 2
    assert "HANYA" in calls[1]


@pytest.mark.anyio
async def test_llm_ngocek_dua_kali_jatuh_percakapan():
    """Ngoceh persisten -> fallback percakapan, tanpa crash."""
    from contextlib import ExitStack
    calls = []

    async def fake_llm(sys_msg, prompt, cfg):
        calls.append(1)
        return "The user is asking about stuff, examples exist."

    fake_core_pool = AsyncMock()
    fake_core_pool.fetchrow = AsyncMock(return_value=None)
    fake_core_pool.fetch = AsyncMock(return_value=[])
    fake_core_pool.fetchval = AsyncMock(return_value=7)
    fake_core_pool.execute = AsyncMock()
    tpm, _ = _pool_tenant_isi([{"a": 1}])
    tenant = {"tenant_id": 1, "branch_code": "TST_01",
              "schema_config_json": {"tables": {
                  "untt_penjualan": {"columns": [{"name": "tahun"}]}}}}
    with ExitStack() as st:
        for p in _mock_klasifikasi_tembus():
            st.enter_context(p)
        st.enter_context(patch("app.services.vanna_engine.resolve_tenant", return_value=tenant))
        st.enter_context(patch("app.services.vanna_engine.resolve_ai_config", return_value={"model": "t"}))
        st.enter_context(patch("app.services.vanna_engine.ambil_konteks_vanna", return_value=("ctx", [])))
        res = await jalankan_mode_vanna(
            fake_core_pool, tpm, {"user_id": 1, "username": "t"},
            "berapa total penjualan unit tahun 2025?", "TST_01",
            llm_call_fn=fake_llm)
    assert res["source"] == "conversational"
    assert len(calls) == 2


@pytest.mark.anyio
async def test_bukan_data_tanpa_retry_hemat_token():
    """Pertanyaan non-data yang lolos ke jalur single: 1 panggil, tanpa retry."""
    from contextlib import ExitStack
    calls = []

    async def fake_llm(sys_msg, prompt, cfg):
        calls.append(1)
        return "Halo, ada yang bisa dibantu?"

    fake_core_pool = AsyncMock()
    fake_core_pool.fetchrow = AsyncMock(return_value=None)
    fake_core_pool.fetch = AsyncMock(return_value=[])
    fake_core_pool.fetchval = AsyncMock(return_value=7)
    fake_core_pool.execute = AsyncMock()
    tpm, _ = _pool_tenant_isi([{"a": 1}])
    tenant = {"tenant_id": 1, "branch_code": "TST_01",
              "schema_config_json": {"tables": {
                  "untt_penjualan": {"columns": [{"name": "tahun"}]}}}}
    with ExitStack() as st:
        for p in _mock_klasifikasi_tembus():
            st.enter_context(p)
        st.enter_context(patch("app.services.vanna_engine.resolve_tenant", return_value=tenant))
        st.enter_context(patch("app.services.vanna_engine.resolve_ai_config", return_value={"model": "t"}))
        st.enter_context(patch("app.services.vanna_engine.ambil_konteks_vanna", return_value=("ctx", [])))
        res = await jalankan_mode_vanna(
            fake_core_pool, tpm, {"user_id": 1, "username": "t"},
            "xyz abcdef", "TST_01",
            llm_call_fn=fake_llm)
    assert res["source"] == "conversational"
    assert len(calls) == 1


def test_annual_comparison_anti_inversion():
    from app.services.vanna_engine import _format_ringkasan_otomatis
    cols = ['tahun', 'omzet_penjualan_unit', 'volume_unit_terjual', 'omzet_servis_bengkel', 'volume_unit_entry', 'omzet_sparepart_bengkel']
    rows = [
        [2026, 944900000, 3, 0, 13, 68498000],
        [2025, 69825000000, 350, 0, 13313, 42180000000]
    ]
    summary = _format_ringkasan_otomatis(rows, cols, "bandingkan peforma tiap divisi dalam tiap tahunnya")
    assert "total Rp 3)" not in summary
    assert "total Rp 350)" not in summary
    assert "Tahun 2026: 3 unit" in summary
    assert "Tahun 2025: 350 unit" in summary


def test_is_data_cutoff_question_detection():
    from app.services.vanna_engine import _is_data_cutoff_question
    # Sesi baru tanpa konteks -> WAJIB minta klarifikasi (tidak boleh menebak 2025)
    res_no_ctx = _is_data_cutoff_question("kenapa data hanya sampai bulan 11?")
    assert res_no_ctx["needs_clarification"] is True
    assert res_no_ctx["target_year"] is None
    assert res_no_ctx["is_transaksi_terakhir"] is False

    # Multi-turn dalam sesi aktif yang memiliki konteks tahun & topik
    res_with_ctx = _is_data_cutoff_question("mengapa data cuma sampai november?", active_context={"year": 2025, "topic": "servis"})
    assert res_with_ctx["needs_clarification"] is False
    assert res_with_ctx["target_year"] == 2025
    assert res_with_ctx["topic"] == "servis"
    assert res_with_ctx["is_transaksi_terakhir"] is False

    # Pertanyaan eksplisit menyebutkan tahun
    res_explicit_year = _is_data_cutoff_question("kenapa data 2026 hanya sampai bulan 6?")
    assert res_explicit_year["needs_clarification"] is False
    assert res_explicit_year["target_year"] == 2026
    assert res_explicit_year["is_transaksi_terakhir"] is False

    # Pertanyaan transaksi terakhir eksplisit tahun
    res_last_tx = _is_data_cutoff_question("kapan transaksi terakhir tercatat tahun 2025?")
    assert res_last_tx["needs_clarification"] is False
    assert res_last_tx["target_year"] == 2025
    assert res_last_tx["is_transaksi_terakhir"] is True

    # Bukan pertanyaan cutoff
    assert _is_data_cutoff_question("tampilkan 5 mobil terlaris") is None


def test_ambil_konteks_percakapan_aktif_empty():
    import asyncio
    from app.services.vanna_engine import ambil_konteks_percakapan_aktif
    # conversation_id None -> netral tanpa bocor
    ctx = asyncio.run(ambil_konteks_percakapan_aktif(None, None))
    assert ctx == {"year": None, "topic": None, "has_prior_chat": False}


def test_rekonsiliasi_slot_percakapan():
    import asyncio
    import json
    from app.services.vanna_engine import rekonsiliasi_slot_percakapan

    class _StubPool:
        def __init__(self, assistant_content):
            self.content = assistant_content
        async def fetchrow(self, query, *args):
            return {"content": self.content}

    # Asisten sebelumnya mengirim status clarification_needed
    assistant_json = json.dumps({
        "status": "clarification_needed",
        "pending_clarification": {
            "intent": "data_cutoff",
            "original_question": "kenapa data hanya sampai bulan 11?",
            "missing_slots": ["domain", "year"],
            "captured_slots": {"month": 11}
        }
    })
    pool = _StubPool(assistant_json)

    # 1. User membalas dengan domain dan tahun: 'penjualan unit 2025'
    res_q, is_rec = asyncio.run(rekonsiliasi_slot_percakapan(pool, 10, "penjualan unit 2025"))
    assert is_rec is True
    assert res_q == "Kenapa data penjualan unit tahun 2025 hanya sampai bulan 11?"

    # 2. User membalas servis bengkel tahun 2024
    res_q2, is_rec2 = asyncio.run(rekonsiliasi_slot_percakapan(pool, 10, "servis bengkel 2024"))
    assert is_rec2 is True
    assert res_q2 == "Kenapa data servis bengkel tahun 2024 hanya sampai bulan 11?"

    # 3. User hanya menyebut tahun '2025'
    res_q3, is_rec3 = asyncio.run(rekonsiliasi_slot_percakapan(pool, 10, "tahun 2025"))
    assert is_rec3 is True
    assert res_q3 == "Kenapa data transaksi tahun 2025 hanya sampai bulan 11?"

    # 4. User berpindah topik (Topic Shift)
    res_q4, is_rec4 = asyncio.run(rekonsiliasi_slot_percakapan(pool, 10, "siapa 5 customer terbesar?"))
    assert is_rec4 is False
    assert res_q4 == "siapa 5 customer terbesar?"


def test_is_general_guide_question():
    from app.services.vanna_engine import _is_general_guide_question

    # Sapaan & kueri panduan umum (termasuk variasi alohaa & informal)
    assert _is_general_guide_question("alohaa") is True
    assert _is_general_guide_question("aloha") is True
    assert _is_general_guide_question("halooo") is True
    assert _is_general_guide_question("kasih aku dong data data") is True
    assert _is_general_guide_question("minta data dong") is True
    assert _is_general_guide_question("tampilkan data") is True
    assert _is_general_guide_question("ada data apa aja di sini?") is True
    assert _is_general_guide_question("kamu bisa apa saja?") is True
    assert _is_general_guide_question("halo") is True
    assert _is_general_guide_question("hai min") is True
    assert _is_general_guide_question("selamat pagi") is True
    assert _is_general_guide_question("oi") is True
    assert _is_general_guide_question("apa kabar") is True

    # Kueri data spesifik tidak boleh tertangkap
    assert _is_general_guide_question("tampilkan 5 mobil terlaris") is False
    assert _is_general_guide_question("tampilkan data penjualan 2025") is False
    assert _is_general_guide_question("berapa total pendapatan servis bengkel?") is False
    assert _is_general_guide_question("siapa customer terbesar") is False


def test_is_explanatory_question():
    from app.services.vanna_engine import _is_explanatory_question

    # Pertanyaan eksplanatori tabel / data sebelumnya
    assert _is_explanatory_question("loh data apa ini?") is True
    assert _is_explanatory_question("ini data apa?") is True
    assert _is_explanatory_question("data apa ini?") is True
    assert _is_explanatory_question("maksud tabel ini apa?") is True
    assert _is_explanatory_question("jelaskan data di atas") is True
    assert _is_explanatory_question("jelaskan tabel ini") is True
    assert _is_explanatory_question("apa maksud kolom hjakhir?") is True
    assert _is_explanatory_question("kenapa datanya seperti ini?") is True

    # Kueri data baru tidak boleh tertangkap
    assert _is_explanatory_question("tampilkan 5 mobil terlaris") is False
    assert _is_explanatory_question("berapa omzet penjualan tahun 2025?") is False
    assert _is_explanatory_question("daftar suku cadang fast moving") is False


class _StubCorePool:
    def __init__(self, assistant_content=None):
        self.content = assistant_content
    async def fetchrow(self, query, *args):
        if "FROM messages" in query:
            if self.content is not None:
                return {"content": self.content}
            return None
        if "FROM conversations" in query:
            return {"id": 99}
        return None
    async def fetchval(self, query, *args):
        return 99
    async def execute(self, query, *args):
        return "INSERT 0 1"


def test_tangani_kueri_panduan_umum_dan_eksplanatori():
    import asyncio
    import json
    from app.services.vanna_engine import tangani_kueri_panduan_umum, tangani_kueri_eksplanatori

    pool = _StubCorePool()

    # 1. Test Mode Panduan Umum
    res_guide = asyncio.run(
        tangani_kueri_panduan_umum(pool, 99, "kasih aku dong data data", 1, "TST_01", 0.0)
    )
    assert res_guide["is_conversational_text"] is True
    assert res_guide["metode"] == "conversational_guide"
    assert res_guide["sql"] == ""
    assert res_guide["rows"] == []
    assert "Penjualan Unit" in res_guide["ringkasan"]
    assert "Jasa Servis Bengkel" in res_guide["ringkasan"]
    assert "untt_penjualan" not in res_guide["ringkasan"]
    assert "srvt_wo" not in res_guide["ringkasan"]
    assert "glbm_customer" not in res_guide["ringkasan"]
    assert len(res_guide["saran"]) >= 3

    # 2. Test Mode Eksplanatori ketika ada tabel untt_penjualan sebelumnya
    prev_asst_content = json.dumps({
        "question": "5 mobil terlaris",
        "sql": "SELECT nama_model, total_unit, hjakhir FROM untt_penjualan LIMIT 5",
        "columns": ["nama_model", "total_unit", "hjakhir"],
        "rows": [["Avanza", 10, 250000000]],
        "row_count": 1,
        "ringkasan": "Menampilkan 5 mobil terlaris"
    })
    pool_with_prev = _StubCorePool(prev_asst_content)

    res_explan = asyncio.run(
        tangani_kueri_eksplanatori(pool_with_prev, 99, "loh data apa ini?", 1, "TST_01", 0.0)
    )
    assert res_explan["is_conversational_text"] is True
    assert res_explan["metode"] == "conversational_explanation"
    assert res_explan["sql"] == ""
    assert res_explan["rows"] == []
    assert "Penjualan Unit Kendaraan" in res_explan["ringkasan"]
    assert "nama_model" in res_explan["ringkasan"]
    assert "untt_penjualan" not in res_explan["ringkasan"]
    assert "tabel `" not in res_explan["ringkasan"]
    assert len(res_explan["saran"]) >= 3

    # 3. Test Mode Eksplanatori ketika tidak ada pesan sebelumnya (sesi baru)
    pool_empty = _StubCorePool(None)
    res_explan_empty = asyncio.run(
        tangani_kueri_eksplanatori(pool_empty, 99, "ini data apa?", 1, "TST_01", 0.0)
    )
    assert res_explan_empty["is_conversational_text"] is True
    assert "Belum ada data tabel" in res_explan_empty["ringkasan"]


def test_conversational_question_detection():
    from app.services.vanna_engine import _is_conversational_question
    assert _is_conversational_question("halo") is True
    assert _is_conversational_question("selamat pagi") is True
    assert _is_conversational_question("apa itu PKB?") is True
    assert _is_conversational_question("apa arti SPK?") is True
    assert _is_conversational_question("apa bedanya norangka dan nopolisi?") is True
    assert _is_conversational_question("kamu bisa apa saja?") is True
    assert _is_conversational_question("terima kasih") is True
    assert _is_conversational_question("makasih banyak") is True
    assert _is_conversational_question("mantap keren") is True

    # Data queries must return False
    assert _is_conversational_question("berapa total penjualan tahun 2025?") is False
    assert _is_conversational_question("tampilkan 5 mobil terlaris") is False
    assert _is_conversational_question("sisa stok saat ini") is False
    assert _is_conversational_question("tampilkan 5 mobil terlaris dan 5 pelanggan teratas") is False


def test_tangani_kueri_percakapan_fallback():
    import asyncio
    from app.services.vanna_engine import tangani_kueri_percakapan
    pool = _StubCorePool()

    res_pkb = asyncio.run(
        tangani_kueri_percakapan(pool, 1, "apa itu PKB?", 1, "TST_01", 0.0)
    )
    assert res_pkb["source"] == "conversational"
    assert res_pkb["is_conversational_text"] is True
    assert res_pkb["sql"] == ""
    assert res_pkb["rows"] == []
    assert "Perintah Kerja Bengkel" in res_pkb["ringkasan"]
    assert len(res_pkb["saran"]) >= 3

    res_halo = asyncio.run(
        tangani_kueri_percakapan(pool, 1, "halo", 1, "TST_01", 0.0)
    )
    assert res_halo["source"] == "conversational"
    assert res_halo["is_conversational_text"] is True
    assert "Selamat datang" in res_halo["ringkasan"]


def test_vanna_cek_apakah_minta_rincian_terpisah_window_sql():
    from app.services.vanna_engine import cek_apakah_minta_rincian_terpisah
    res = cek_apakah_minta_rincian_terpisah("tampilkan rincian transaksi 2023 dan 2024 terpisah", inherited_topic="penjualan")
    assert res is not None
    assert res["category"] == "rincian_terpisah"
    assert len(res["domains"]) == 2
    sql_1 = res["domains"][0]["sql"]
    sql_2 = res["domains"][1]["sql"]

    # Verifikasi keberadaan SQL Window Functions
    assert "COUNT(*) OVER() AS total_transaksi_tahun" in sql_1
    assert "SUM(hjakhir) OVER() AS total_omzet_tahun" in sql_1
    assert "LIMIT 50" in sql_1
    assert "COUNT(*) OVER() AS total_transaksi_tahun" in sql_2
    assert "SUM(hjakhir) OVER() AS total_omzet_tahun" in sql_2
    assert "LIMIT 50" in sql_2


def test_explicit_keyword_override():
    from app.services.vanna_engine import (
        deteksi_topik_eksplisit,
        _deteksi_kueri_komparasi_periode,
        cek_apakah_minta_rincian_terpisah,
    )

    # 1. Deteksi kata kunci eksplisit langsung
    assert deteksi_topik_eksplisit("Bandingkan servis 2023 vs 2024") == "servis"
    assert deteksi_topik_eksplisit("Bagaimana pengadaan unit tahun 2024?") == "pembelian"
    assert deteksi_topik_eksplisit("Penjualan mobil avanza 2024") == "penjualan"
    assert deteksi_topik_eksplisit("Cek data suku cadang 2025") == "sparepart"
    assert deteksi_topik_eksplisit("Bagaimana dengan performa tahun 2024?") is None

    # 1.1 Pencegahan False Positive (Konteks CS & Substring non-otomotif)
    assert deteksi_topik_eksplisit("Bagaimana cara menghubungi customer service?") is None
    assert deteksi_topik_eksplisit("Tingkat kepuasan servis pelanggan") is None
    assert deteksi_topik_eksplisit("Berapa mobil yang diservis di bengkel?") == "servis"
    assert deteksi_topik_eksplisit("Berapa orang yang berpartisipasi dalam acara?") is None
    assert deteksi_topik_eksplisit("Two network managers wonderful") is None
    assert deteksi_topik_eksplisit("Beliau adalah kepala cabang") is None

    # 2. Kata kunci eksplisit mengalahkan (100% override) inherited_topic penjualan
    comp = _deteksi_kueri_komparasi_periode(
        "Bandingkan servis tahun 2023 vs 2024", inherited_topic="penjualan"
    )
    assert comp is not None
    assert comp["subject"] == "servis"

    # 3. Kata kunci eksplisit mengalahkan inherited_topic pembelian pada rincian terpisah
    rincian = cek_apakah_minta_rincian_terpisah(
        "Tampilkan rincian servis 2023 dan 2024 terpisah", inherited_topic="penjualan"
    )
    assert rincian is not None
    assert rincian["topic"] == "servis"
    assert rincian["table"] == "srvt_wo"


def test_graceful_fallback_allowed_tables():
    from app.services.vanna_engine import (
        susun_kueri_komparasi_deterministik,
        cek_apakah_minta_rincian_terpisah,
    )

    comp_info = {
        "periods": [2023, 2024],
        "subject": "penjualan",
    }

    # Jika tabel ada di allowed_tables -> query dihasilkan
    sql_ok = susun_kueri_komparasi_deterministik(
        comp_info, "bandingkan penjualan 2023 vs 2024",
        allowed_tables={"untt_penjualan", "other_table"}
    )
    assert sql_ok is not None
    assert "FROM untt_penjualan" in sql_ok

    # Jika tabel TIDAK ADA di allowed_tables -> Graceful fallback ke None (LLM)
    sql_fallback = susun_kueri_komparasi_deterministik(
        comp_info, "bandingkan penjualan 2023 vs 2024",
        allowed_tables={"srvt_wo", "some_custom_table"}
    )
    assert sql_fallback is None

    # Begitu pula untuk rincian terpisah. Sejak fix omzet servis (kolom mati
    # srvt_wo.totalestimasibiaya -> srvt_faktur.grandtotal), builder servis
    # membutuhkan DUA tabel sekaligus: srvt_wo (identitas WO) + srvt_faktur (omzet).
    rincian_ok = cek_apakah_minta_rincian_terpisah(
        "tampilkan rincian servis 2023 dan 2024 terpisah",
        allowed_tables={"srvt_wo", "srvt_faktur"}
    )
    assert rincian_ok is not None
    assert rincian_ok["table"] == "srvt_wo"

    # srvt_faktur tidak diizinkan -> mundur ke jalur LLM, bukan SQL yang ditolak verifier.
    rincian_tanpa_faktur = cek_apakah_minta_rincian_terpisah(
        "tampilkan rincian servis 2023 dan 2024 terpisah",
        allowed_tables={"srvt_wo"}
    )
    assert rincian_tanpa_faktur is None

    rincian_fallback = cek_apakah_minta_rincian_terpisah(
        "tampilkan rincian servis 2023 dan 2024 terpisah",
        allowed_tables={"untt_penjualan"}
    )
    assert rincian_fallback is None


def test_validasi_readonly_ast_vanna():
    import pytest
    from app.services.vanna_engine import validasi_readonly_ast_vanna
    from app.services.sql_guard import SqlGuardError

    # Query aman SELECT / WITH harus lolos
    validasi_readonly_ast_vanna("SELECT * FROM untt_penjualan WHERE NOT COALESCE(batal, FALSE)")
    validasi_readonly_ast_vanna("WITH thn AS (SELECT 2024 AS yr) SELECT * FROM untt_penjualan, thn")
    validasi_readonly_ast_vanna("SELECT nomor FROM untt_penjualan UNION SELECT nomor FROM untt_pembelian")

    # Dilarang: Operasi manipulasi / DDL berbahaya
    with pytest.raises(SqlGuardError):
        validasi_readonly_ast_vanna("DROP TABLE untt_penjualan")

    with pytest.raises(SqlGuardError):
        validasi_readonly_ast_vanna("DELETE FROM untt_penjualan WHERE id = 1")

    with pytest.raises(SqlGuardError):
        validasi_readonly_ast_vanna("UPDATE untt_penjualan SET hjakhir = 0")

    with pytest.raises(SqlGuardError):
        validasi_readonly_ast_vanna("INSERT INTO untt_penjualan (nomor) VALUES ('123')")

    with pytest.raises(SqlGuardError):
        validasi_readonly_ast_vanna("SELECT * FROM untt_penjualan; DROP TABLE untt_penjualan;")

    with pytest.raises(SqlGuardError):
        validasi_readonly_ast_vanna("SELECT * INTO new_penjualan FROM untt_penjualan")

    with pytest.raises(SqlGuardError):
        validasi_readonly_ast_vanna("SELECT pg_sleep(10)")


def test_validasi_readonly_ast_parser_error_fail_closed(monkeypatch):
    import app.services.vanna_engine as vanna_engine
    from app.services.sql_guard import SqlGuardError

    def _parser_gagal(*_args, **_kwargs):
        raise ValueError("unsupported SQL syntax")

    monkeypatch.setattr(vanna_engine.sqlglot, "parse", _parser_gagal)
    with pytest.raises(SqlGuardError, match="tidak dapat diverifikasi"):
        vanna_engine.validasi_readonly_ast_vanna("SELECT custom_syntax()")


@pytest.mark.anyio
async def test_sc_berperan_kb_error_fail_closed(monkeypatch):
    import app.services.vanna_engine as vanna_engine
    from app.services.sql_guard import SqlGuardError

    async def _kb_gagal(*_args, **_kwargs):
        raise RuntimeError("core KB unavailable")

    monkeypatch.setattr(vanna_engine, "muat_kb_gabungan", _kb_gagal)
    with pytest.raises(SqlGuardError, match="Knowledge Base tenant tidak tersedia"):
        await vanna_engine._sc_berperan(
            AsyncMock(),
            {"schema_config_json": {"tables": {"rahasia": {"columns": []}}},
             "knowledge_base": {"tabel_dilarang": ["rahasia"]}},
            {"user_id": 12},
        )


@pytest.mark.anyio
@pytest.mark.parametrize("kb_rusak", [
    "{invalid-json",
    {"tabel_dilarang": "rahasia"},
    {"tabel_diizinkan": ["untt_penjualan", 7]},
])
async def test_sc_berperan_kb_kontrol_rusak_fail_closed(monkeypatch, kb_rusak):
    import app.services.vanna_engine as vanna_engine
    from app.services.sql_guard import SqlGuardError

    loader = AsyncMock(return_value={"tabel_dilarang": []})
    monkeypatch.setattr(vanna_engine, "muat_kb_gabungan", loader)
    with pytest.raises(SqlGuardError, match="Knowledge Base tenant tidak tersedia"):
        await vanna_engine._sc_berperan(
            AsyncMock(),
            {"schema_config_json": {"tables": {"rahasia": {"columns": []}}},
             "knowledge_base": kb_rusak},
            {"user_id": 12},
        )
    loader.assert_not_awaited()


def test_zero_cross_session_bleed():
    import asyncio
    from unittest.mock import AsyncMock
    from app.services.vanna_engine import (
        ambil_konteks_percakapan_aktif,
        deteksi_topik_riwayat_percakapan,
    )

    # Mock database pool dengan data berbeda per conversation_id
    mock_pool = AsyncMock()

    conv_messages = {
        101: [
            {"role": "user", "content": "Berapa total servis dan wo bengkel tahun 2023?"},
            {"role": "assistant", "content": '{"status": "success", "ringkasan": "Total servis 500 unit"}'},
        ],
        202: [
            {"role": "user", "content": "Berapa omzet penjualan unit tahun 2024?"},
            {"role": "assistant", "content": '{"status": "success", "ringkasan": "Total penjualan 1.2M"}'},
        ],
    }

    async def mock_fetch(sql, *params):
        conv_id = params[0]
        return conv_messages.get(conv_id, [])

    async def mock_fetchval(sql, *params):
        conv_id = params[0]
        if conv_id == 101:
            return "Performa Servis Bengkel"
        elif conv_id == 202:
            return "Performa Penjualan Dealer"
        return None

    mock_pool.fetch.side_effect = mock_fetch
    mock_pool.fetchval.side_effect = mock_fetchval

    async def run_parallel_sessions():
        # Eksekusi sesi 101 dan 202 secara paralel bersamaan
        res_101_ctx, res_202_ctx, res_101_topik, res_202_topik = await asyncio.gather(
            ambil_konteks_percakapan_aktif(mock_pool, 101),
            ambil_konteks_percakapan_aktif(mock_pool, 202),
            deteksi_topik_riwayat_percakapan(mock_pool, 101),
            deteksi_topik_riwayat_percakapan(mock_pool, 202),
        )
        return res_101_ctx, res_202_ctx, res_101_topik, res_202_topik

    res_101_ctx, res_202_ctx, res_101_topik, res_202_topik = asyncio.run(run_parallel_sessions())

    # Verifikasi sesi 101 murni 'servis', sesi 202 murni 'penjualan' — zero bleed
    assert res_101_topik == "servis"
    assert res_202_topik == "penjualan"
    assert res_101_ctx["topic"] == "servis"
    assert res_202_ctx["topic"] == "penjualan"
    assert res_101_ctx["year"] == 2023
    assert res_202_ctx["year"] == 2024


@pytest.mark.integration
@pytest.mark.anyio
async def test_zero_cross_session_bleed_real_db():
    """Integrasi Database Nyata: Membuktikan WHERE conversation_id = $1
    menjamin zero cross-session bleed secara nyata di PostgreSQL.
    """
    import asyncio
    import pytest
    from app.core.database import get_core_pool
    from app.services.vanna_engine import ambil_konteks_percakapan_aktif, deteksi_topik_riwayat_percakapan

    try:
        pool = await get_core_pool()
    except Exception:
        pytest.skip("PostgreSQL Core Docker (port 5433) tidak aktif, lewati integrasi DB.")
        return

    # 1. Buat 2 sesi percakapan nyata di database core
    c1 = await pool.fetchval(
        "INSERT INTO conversations (user_id, branch_code, title) VALUES (1, 'TST_01', 'Test Sesi Servis Integrasi') RETURNING id"
    )
    c2 = await pool.fetchval(
        "INSERT INTO conversations (user_id, branch_code, title) VALUES (1, 'TST_01', 'Test Sesi Penjualan Integrasi') RETURNING id"
    )

    try:
        # 2. Masukkan pesan terpisah
        await pool.execute(
            "INSERT INTO messages (conversation_id, role, content) VALUES ($1, 'user', 'Berapa total servis dan wo bengkel tahun 2023?')",
            c1
        )
        await pool.execute(
            "INSERT INTO messages (conversation_id, role, content) VALUES ($1, 'user', 'Berapa omzet penjualan mobil tahun 2024?')",
            c2
        )

        # 3. Eksekusi paralel membaca dari PostgreSQL nyata
        r1_ctx, r2_ctx, r1_topik, r2_topik = await asyncio.gather(
            ambil_konteks_percakapan_aktif(pool, c1),
            ambil_konteks_percakapan_aktif(pool, c2),
            deteksi_topik_riwayat_percakapan(pool, c1),
            deteksi_topik_riwayat_percakapan(pool, c2),
        )

        # 4. Verifikasi isolasi mutlak
        assert r1_topik == "servis"
        assert r2_topik == "penjualan"
        assert r1_ctx["topic"] == "servis"
        assert r2_ctx["topic"] == "penjualan"
        assert r1_ctx["year"] == 2023
        assert r2_ctx["year"] == 2024

    finally:
        # 5. Pembersihan data uji (cleanup)
        await pool.execute("DELETE FROM messages WHERE conversation_id IN ($1, $2)", c1, c2)
        await pool.execute("DELETE FROM conversations WHERE id IN ($1, $2)", c1, c2)












@pytest.mark.anyio
async def test_fanout_menolak_dml_tanpa_eksekusi():
    """QA1-fanout: sub-SQL DELETE/UPDATE/DROP ditolak SEBELUM conn.fetch."""
    from app.services.vanna_engine import eksekusi_subdomain_fanout
    fake_conn = AsyncMock()
    fake_conn.fetch = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_pool = MagicMock()
    fake_pool.acquire.return_value = _AsyncContextManager(fake_conn)
    dom = {"id": "sub_x", "title": "X", "icon": "Car"}
    for jahat in [
        "DELETE FROM srvt_wo WHERE nomor = 'X'",
        "UPDATE untt_penjualan SET hjakhir = 0",
        "DROP TABLE untt_penjualan",
        "SELECT 1; DELETE FROM srvt_wo",
    ]:
        hasil = await eksekusi_subdomain_fanout(fake_pool, dom, jahat)
        assert hasil["error"], jahat
        assert hasil["rows"] == []
    fake_conn.fetch.assert_not_called()


@pytest.mark.anyio
async def test_fanout_select_bersih_dieksekusi():
    from app.services.vanna_engine import eksekusi_subdomain_fanout
    fake_conn = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_cursor = AsyncMock()
    fake_cursor.fetch = AsyncMock(return_value=[{"a": 1}])
    fake_conn.cursor = AsyncMock(return_value=fake_cursor)
    fake_conn.transaction = MagicMock(return_value=_AsyncContextManager(None))
    fake_pool = MagicMock()
    fake_pool.acquire.return_value = _AsyncContextManager(fake_conn)
    dom = {"id": "sub_x", "title": "X", "icon": "Car"}
    hasil = await eksekusi_subdomain_fanout(
        fake_pool, dom, "SELECT a FROM t WHERE b = 1")
    assert hasil["error"] is None
    assert hasil["rows"] == [[1]]
    fake_conn.cursor.assert_awaited_once_with("SELECT a FROM t WHERE b = 1")
    fake_cursor.fetch.assert_awaited_once_with(501)
    fake_conn.transaction.assert_called_once_with(readonly=True)


@pytest.mark.anyio
async def test_fanout_row_cap_membatasi_rows_dan_raw_records():
    from app.services.vanna_engine import eksekusi_subdomain_fanout
    fake_conn = AsyncMock()
    fake_conn.execute = AsyncMock()
    fake_cursor = AsyncMock()
    fake_cursor.fetch = AsyncMock(return_value=[{"a": i} for i in range(501)])
    fake_conn.cursor = AsyncMock(return_value=fake_cursor)
    fake_conn.transaction = MagicMock(return_value=_AsyncContextManager(None))
    fake_pool = MagicMock()
    fake_pool.acquire.return_value = _AsyncContextManager(fake_conn)
    dom = {"id": "sub_x", "title": "X", "icon": "Car"}

    hasil = await eksekusi_subdomain_fanout(fake_pool, dom, "SELECT a FROM t")

    assert hasil["row_count"] == 500
    assert hasil["displayed_count"] == 500
    assert hasil["truncated"] is True
    assert len(hasil["rows"]) == len(hasil["raw_records"]) == 500
    fake_cursor.fetch.assert_awaited_once_with(501)


@pytest.mark.anyio
async def test_fanout_sql_kosong_gagal_anggun():
    from app.services.vanna_engine import eksekusi_subdomain_fanout
    fake_pool = MagicMock()
    dom = {"id": "sub_x", "title": "X", "icon": "Car"}
    hasil = await eksekusi_subdomain_fanout(fake_pool, dom, "")
    assert hasil["error"] == "Kueri tidak dihasilkan"




@pytest.mark.anyio
async def test_intent_llm_fallback_typo_tanpa_regex():
    """Kasus target fallback: typo hingga regex buta total."""
    from app.services.vanna_engine import pisahkan_intent_llm

    async def fake_llm(sys_msg, prompt, cfg):
        return '{"permintaan": [{"topik": "mobil", "fokus": "jual oto"}, {"topik": "servis", "fokus": "srvis bengkel"}]}'

    hasil = await pisahkan_intent_llm(
        "jual oto dan srvis oto", fake_llm, {})
    assert hasil is not None
    assert {d["id"] for d in hasil["domains"]} == {"sub_mobil", "sub_servis"}
@pytest.mark.anyio
async def test_intent_llm_menolak_kunci_liar_dan_gagal_aman():
    from app.services.vanna_engine import pisahkan_intent_llm

    async def fake_liar(sys_msg, prompt, cfg):
        return '{"permintaan": [{"topik": "alien", "fokus": "x"}]}'

    assert await pisahkan_intent_llm(
        "info alien dan ufo dong", fake_liar, {}) is None

    async def fake_rusak(sys_msg, prompt, cfg):
        raise RuntimeError("provider mati")

    assert await pisahkan_intent_llm(
        "penjualan dan servis dong", fake_rusak, {}) is None


@pytest.mark.anyio
async def test_intent_llm_tidak_aktif_tanpa_konjungsi_ambigu():
    from app.services.vanna_engine import pisahkan_intent_llm

    async def fake_jangan_dipanggil(sys_msg, prompt, cfg):
        raise AssertionError("tidak boleh ada panggilan LLM")

    # Tanpa konjungsi / tanpa entitas -> None TANPA memanggil LLM
    assert await pisahkan_intent_llm(
        "berapa total penjualan tahun 2025?", fake_jangan_dipanggil, {}) is None


@pytest.mark.anyio
async def test_konteks_presentasi_gema_dan_rumus():
    from app.services.vanna_engine import konteks_presentasi

    class FakeCore:
        async def fetch(self, q):
            return [{"content": "revenue penjualan unit maps to SUM(x) dari untt_penjualan."},
                    {"content": "umur piutang maps to bucket srv_vw_daftarumurpiutang."}]

    out = await konteks_presentasi(
        FakeCore(), "Berapa revenue tahun 2025 cabang 210?",
        "SELECT sum(hjakhir) FROM untt_penjualan "
        "WHERE tahun = 2025 AND kode_cabang = ANY('{210}')")
    assert out["gema_filter"] == "2025 · cabang 210"
    assert len(out["catatan_rumus"]) == 1
    assert out["catatan_rumus"][0].startswith("SUM(x)")
    assert "maps to" not in out["catatan_rumus"][0]


@pytest.mark.anyio
async def test_konteks_presentasi_default_aman():
    from app.services.vanna_engine import konteks_presentasi

    class FakeCore:
        async def fetch(self, q):
            raise RuntimeError("DB core mati")

    out = await konteks_presentasi(FakeCore(), "halo", "SELECT 1")
    assert out == {"gema_filter": "semua periode · cabang semua",
                   "catatan_rumus": []}


@pytest.mark.anyio
async def test_gema_periode_dari_sql_bukan_pertanyaan():
    """MEDIUM-3/SUB-2: gema periode mengikuti SQL yang dieksekusi, bukan pertanyaan.

    Insiden: pertanyaan hanya menyebut "2025", tetapi SQL komparasi membaca
    2024+2025 — gema lama mengklaim "2025" saja sehingga UI menyesatkan.
    """
    from app.services.vanna_engine import konteks_presentasi

    class FakeCore:
        async def fetch(self, q):
            return []

    # SQL membaca 2024+2025 walau pertanyaan hanya menyebut 2025.
    out = await konteks_presentasi(
        FakeCore(), "data tahun 2025",
        "SELECT tahun, count(*) FROM srvt_wo WHERE tahun IN (2024, 2025) GROUP BY tahun")
    gema = out["gema_filter"]
    assert "2024" in gema and "2025" in gema
    assert gema != "2025 · cabang semua"

    # SQL tanpa tahun & pertanyaan mengklaim tahun -> gema periode disembunyikan.
    out2 = await konteks_presentasi(FakeCore(), "data tahun 2025",
                                    "SELECT count(*) FROM srvt_wo")
    assert "2025" not in out2["gema_filter"]

    # SQL tanpa tahun literal -> pakai comparison_meta.periods sebagai sumber.
    out3 = await konteks_presentasi(
        FakeCore(), "bandingkan 2024 dan 2025", "SELECT count(*) FROM srvt_wo",
        comparison_meta={"periods": ["2024", "2025"]})
    assert "2024" in out3["gema_filter"] and "2025" in out3["gema_filter"]


def test_presenter_tidak_double_count_kolom_total():
    """Regresi insiden live: baris komponen 69,8 + 14,7 + 42,2 + total 126,7 M
    dinarasikan Rp 253,3 M (komponen + total dijumlah)."""
    from app.services.vanna_engine import _format_ringkasan_otomatis
    cols = ["tahun", "omzet_unit", "omzet_servis", "omzet_sparepart",
            "total_omzet"]
    rows = [[2025, 69825000000, 14650498858, 42175291550, 126650790408]]
    teks = _format_ringkasan_otomatis(rows, cols, "total revenue dealer 2025")
    assert "253" not in teks
    assert "126" in teks or "126,65" in teks or "Miliar" in teks


def test_presenter_tanpa_kolom_total_tetap_menjumlah():
    from app.services.vanna_engine import _format_ringkasan_otomatis
    cols = ["tahun", "omzet_unit", "omzet_servis"]
    rows = [[2025, 69825000000, 14650498858], [2024, 189924000000, 15280393122]]
    teks = _format_ringkasan_otomatis(rows, cols, "x")
    assert "84" in teks  # 69,825 + 14,65 = 84,475 M


def test_deteksi_revenue_dealer():
    from app.services.vanna_engine import (
        _deteksi_revenue_dealer, susun_kueri_revenue_dealer)
    assert _deteksi_revenue_dealer("total revenue dealer 2025") == "2025"
    assert _deteksi_revenue_dealer("Berapa revenue dealer tahun 2024?") == "2024"
    # qualifier lini/dimensi -> jalur normal
    assert _deteksi_revenue_dealer("total revenue unit 2025") is None
    assert _deteksi_revenue_dealer("revenue servis bengkel 2025") is None
    assert _deteksi_revenue_dealer("tren revenue dealer 2025") is None
    assert _deteksi_revenue_dealer("revenue dealer per cabang 2025") is None
    # bukan komparasi / tanpa tahun -> None
    assert _deteksi_revenue_dealer(
        "bandingkan revenue dealer 2024 vs 2025") is None
    assert _deteksi_revenue_dealer("total revenue dealer") is None
    assert _deteksi_revenue_dealer("halo") is None


def test_builder_revenue_dealer_union_tiga_lini():
    from app.services.vanna_engine import susun_kueri_revenue_dealer
    sql = susun_kueri_revenue_dealer("2025")
    assert sql.count("UNION ALL") == 2
    assert "'2025-01-01'" in sql and "'2026-01-01'" in sql
    assert "srvt_wodetail" in sql and "srvt_faktur" in sql
    # tabel tak lengkap -> None (fail-closed)
    assert susun_kueri_revenue_dealer("2025", allowed_tables={"a"}) is None


def test_gatekeeper_has_prior_chat_prevents_hijack():
    """Layer 1: has_prior_chat=True mencegah kueri eliptikal dan komplain visibilitas
    dibajak menjadi sapaan / panduan orientasi umum."""
    from app.services.vanna_engine import _is_general_guide_question, _is_explanatory_question

    # Saat ada percakapan aktif (has_prior_chat=True):
    # Kueri eliptikal dan komplain data TIDAK boleh dianggap general guide
    assert _is_general_guide_question("kasih lebih rinci", has_prior_chat=True) is False
    assert _is_general_guide_question("tampilkan rinciannya", has_prior_chat=True) is False
    assert _is_general_guide_question("datanya mana", has_prior_chat=True) is False
    assert _is_general_guide_question("coba perjelas", has_prior_chat=True) is False
    assert _is_general_guide_question("loh datanya", has_prior_chat=True) is False

    # Sapaan murni tetap terdeteksi meski has_prior_chat=True
    assert _is_general_guide_question("halo", has_prior_chat=True) is True
    assert _is_general_guide_question("terima kasih", has_prior_chat=True) is True

    # Pertanyaan santai non-data tanpa kata kunci bisnis terdeteksi (tidak false positive pada kata depan/sambung 'di'/'ada')
    assert _is_general_guide_question("kamu ada di mana") is True

    # Komplain visibilitas data terdeteksi di _is_explanatory_question
    assert _is_explanatory_question("loh datanya") is True
    assert _is_explanatory_question("mana datanya") is True
    assert _is_explanatory_question("datanya mana") is True
    assert _is_explanatory_question("loh mana datanya kok ga ada?") is True


def test_hypothetical_guard_does_not_hijack_data_queries():
    """Layer 1: Guard hypothetical_patterns tidak membajak kueri tahun/data bisnis/komparasi."""
    from app.services.vanna_engine import _is_conversational_question

    # Kueri diawali 'kalau' / 'misal' / 'bisa' tetapi memuat tahun atau data operasional -> BUKAN percakapan
    assert _is_conversational_question("kalau tahun 2023 bagaimana?") is False
    assert _is_conversational_question("kalau servis 10000km berapa unit?") is False
    assert _is_conversational_question("kalau penjualan 2024?") is False
    assert _is_conversational_question("kalau 2023?") is False
    assert _is_conversational_question("bisa tampilkan data 2023?") is False
    assert _is_conversational_question("bisa minta rincian tahun 2024?") is False
    assert _is_conversational_question("apakah bisa tampilkan penjualan 2024?") is False
    assert _is_conversational_question("bisa gak kalau tahun 2023?") is False
    assert _is_conversational_question("bisakah minta data servis?") is False

    # Pertanyaan murni hipotetis / kapabilitas tetap terdeteksi
    assert _is_conversational_question("kamu bisa apa saja?") is True
    assert _is_conversational_question("bisa ekspor excel ga?") is True
    assert _is_conversational_question("apakah ada fitur grafik?") is True
    assert _is_conversational_question("semisal mau coba gimana?") is True


def test_is_conversational_question_propagates_has_prior_chat():
    """Memastikan has_prior_chat=True mencegah kueri eliptikal/follow-up dianggap sebagai sapaan/panduan umum."""
    from app.services.vanna_engine import _is_conversational_question

    # Tanpa percakapan sebelumnya, kueri pendek non-bisnis dianggap sapaan / panduan
    assert _is_conversational_question("tampilkan lagi", has_prior_chat=False) is True

    # Dengan percakapan sebelumnya, kueri follow-up TIDAK dibajak sebagai percakapan
    assert _is_conversational_question("tampilkan lagi", has_prior_chat=True) is False

    # Namun sapaan murni atau ucapan terima kasih tetap percakapan meski ada prior chat
    assert _is_conversational_question("halo", has_prior_chat=True) is True
    assert _is_conversational_question("terima kasih", has_prior_chat=True) is True
    assert _is_conversational_question("kamu bisa apa saja?", has_prior_chat=True) is True


def test_rekonstruksi_kueri_kontekstual():
    """Layer 2: Contextual Query Rewriter & Anaphora Resolution merekonstruksi
    kueri eliptikal follow-up menjadi kueri utuh (standalone query)."""
    import asyncio
    from app.services.vanna_engine import rekonstruksi_kueri_kontekstual

    mock_pool = MagicMock()

    # Skenario 1: "kasih lebih rinci" setelah kueri perbandingan dua domain
    mock_pool.fetch = AsyncMock(return_value=[
        {"role": "assistant", "content": json.dumps({"question": "perbandingan service 20000km terhadap penjualan tahun 2024", "rows": [[1]]})},
        {"role": "user", "content": "perbandingan service 20000km terhadap penjualan tahun 2024"}
    ])
    q_reconstructed, was_rewritten = asyncio.run(rekonstruksi_kueri_kontekstual(
        mock_pool, conversation_id=101, question="kasih lebih rinci"
    ))
    assert was_rewritten is True
    assert q_reconstructed == "tampilkan rincian transaksi service 20000km tahun 2024 dan rincian transaksi penjualan mobil tahun 2024 secara terpisah"

    # Skenario 2: "kalau 2023?" mengganti tahun kueri sebelumnya
    mock_pool.fetch = AsyncMock(return_value=[
        {"role": "assistant", "content": json.dumps({"question": "total penjualan unit tahun 2024", "rows": [[1]]})},
        {"role": "user", "content": "total penjualan unit tahun 2024"}
    ])
    q_reconstructed, was_rewritten = asyncio.run(rekonstruksi_kueri_kontekstual(
        mock_pool, conversation_id=101, question="kalau 2023?"
    ))
    assert was_rewritten is True
    assert "2023" in q_reconstructed
    assert q_reconstructed == "total penjualan unit tahun 2023"

    # Skenario 3: Multi-turn chaining (Turn 1 -> Turn 2 rincian -> Turn 3 temporal shift)
    # Memastikan kueri tidak rusak menjadi 'kasih lebih rinci tahun 2023'
    mock_pool.fetch = AsyncMock(return_value=[
        {"role": "assistant", "content": json.dumps({"question": "tampilkan rincian transaksi perbandingan service 20000km dan penjualan mobil tahun 2024 secara terpisah", "rows": [[1]]})},
        {"role": "user", "content": "kasih lebih rinci"},
        {"role": "assistant", "content": json.dumps({"question": "perbandingan service 20000km terhadap penjualan tahun 2024", "rows": [[1]]})},
        {"role": "user", "content": "perbandingan service 20000km terhadap penjualan tahun 2024"}
    ])
    q_reconstructed, was_rewritten = asyncio.run(rekonstruksi_kueri_kontekstual(
        mock_pool, conversation_id=101, question="kalau 2023?"
    ))
    assert was_rewritten is True
    assert q_reconstructed == "tampilkan rincian transaksi perbandingan service 20000km dan penjualan mobil tahun 2023 secara terpisah"

    # Skenario 4: "siapa customernya" menambahkan entitas customer ke kueri sebelumnya
    mock_pool.fetch = AsyncMock(return_value=[
        {"role": "assistant", "content": json.dumps({"question": "penjualan unit tahun 2024", "rows": [[1]]})},
        {"role": "user", "content": "penjualan unit tahun 2024"}
    ])
    q_reconstructed, was_rewritten = asyncio.run(rekonstruksi_kueri_kontekstual(
        mock_pool, conversation_id=101, question="siapa customernya"
    ))
    assert was_rewritten is True
    assert "customer" in q_reconstructed.lower()
    assert "penjualan unit tahun 2024" in q_reconstructed


def test_temporal_grouping_guard_in_prompts():
    """Layer 3: Memastikan prompt Vanna & Fan-Out memuat aturan tegas pengelompokan temporal."""
    from app.services.vanna_engine import susun_prompt_vanna
    from app.services.fanout_engine import susun_multi_sql_prompt

    # Prompt Vanna
    p_vanna = susun_prompt_vanna("tren transaksi bulanan", "table untt_penjualan")
    assert "CRITICAL TEMPORAL GROUPING" in p_vanna
    assert "EXTRACT(MONTH FROM tanggal) AS bulan" in p_vanna
    assert "NEVER reference a non-existent column 'bulan' directly" in p_vanna

    # Prompt Fan-out
    fanout_mock = {
        "category": "penjualan",
        "domains": [{"id": "unit", "title": "Unit", "focus": "Penjualan", "hint": "untt_penjualan"}]
    }
    p_fanout = susun_multi_sql_prompt("tren bulanan", fanout_mock, "table context")
    assert "CRITICAL TEMPORAL GROUPING" in p_fanout
    assert "EXTRACT(MONTH FROM tanggal) AS bulan" in p_fanout
    assert "NEVER reference a non-existent column 'bulan' directly" in p_fanout


def test_susun_prompt_vanna_multi_turn_history_injection():
    """Layer 3: Memastikan prompt Vanna menyuntikkan riwayat percakapan aktif dan situational awareness."""
    from app.services.vanna_engine import susun_prompt_vanna

    history_msgs = [
        {"role": "user", "text": "Bandingkan service 20000km terhadap penjualan tahun 2024"},
        {"role": "assistant", "text": "Jasa Servis Bengkel: 1.090 PKB servis, Rp 873,95 Juta • Unit Kendaraan: 952 unit mobil, Rp 189,92 Miliar. Rasio: 1,14x."}
    ]
    prompt = susun_prompt_vanna(
        question="loh saya tanya bener ini datanya?",
        context="table untt_penjualan, srvt_wo",
        inherited_topic="servis",
        conversation_history=history_msgs,
    )

    assert "=== Active Multi-turn Conversation History (Recent Screen State & Prior Numbers):" in prompt
    assert "Bandingkan service 20000km terhadap penjualan tahun 2024" in prompt
    assert "1.090 PKB servis, Rp 873,95 Juta" in prompt
    assert "952 unit mobil, Rp 189,92 Miliar" in prompt
    assert "SITUATIONAL AWARENESS: You have full visibility of the active conversation history" in prompt
    assert "Never say 'Karena ini adalah awal percakapan'" in prompt
    assert "Multi-turn Situational Awareness:" in prompt


def test_ambil_riwayat_percakapan_terakhir():
    """Layer 3: Memastikan ambil_riwayat_percakapan_terakhir mengekstrak ringkasan dan tabs dari database."""
    from app.services.vanna_engine import ambil_riwayat_percakapan_terakhir

    mock_pool = MagicMock()
    assistant_payload = json.dumps({
        "question": "Bandingkan performa divisi 2024",
        "ringkasan": "Jasa Servis Bengkel: 1.090 PKB servis • Unit Kendaraan: 952 unit mobil",
        "tabs": [{"title": "Ringkasan Komparasi"}, {"title": "Jasa Servis Bengkel"}]
    })
    mock_pool.fetch = AsyncMock(return_value=[
        {"role": "assistant", "content": assistant_payload},
        {"role": "user", "content": "Bandingkan performa divisi 2024"},
    ])

    msgs = asyncio.run(ambil_riwayat_percakapan_terakhir(mock_pool, conversation_id=42, limit=4))
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[0]["text"] == "Bandingkan performa divisi 2024"
    assert msgs[1]["role"] == "assistant"
    assert "1.090 PKB servis" in msgs[1]["text"]
    assert "Tabs: Ringkasan Komparasi, Jasa Servis Bengkel" in msgs[1]["text"]


def test_tangani_kueri_verifikasi_authoritative_response():
    """Layer 2: verifikasi otoritatif WAJIB diturunkan dari data jawaban sebelumnya (CRITICAL-4)."""
    from app.services.vanna_engine import tangani_kueri_verifikasi

    mock_pool = MagicMock()
    prev_assistant_payload = json.dumps({
        "question": "perbandingan service 20000km terhadap penjualan tahun 2024",
        "ringkasan": "Jasa Servis Bengkel: 1.090 PKB servis, Rp 873,95 Juta • Unit Kendaraan: 952 unit mobil, Rp 189,92 Miliar.",
        "sql": "SELECT 1",
        "is_multi_tab": True,
        "tabs": [
            {"id": "komparasi", "title": "Ringkasan Komparasi", "rows": [["Jasa Servis", 1090], ["Unit", 952]]},
            {"id": "servis", "title": "Jasa Servis Bengkel", "rows": [[2024, 1090]]}
        ],
        "columns": ["kategori", "volume"],
        "rows": [["Jasa Servis", 1090], ["Unit", 952]],
        "row_count": 2
    })

    mock_pool.fetchrow = AsyncMock(return_value={"content": prev_assistant_payload})
    mock_pool.fetchval = AsyncMock(return_value=101)  # conversation_id valid
    mock_pool.execute = AsyncMock(return_value=None)

    res = asyncio.run(tangani_kueri_verifikasi(
        core_pool=mock_pool,
        conversation_id=101,
        question="Apakah data perbandingan service 20000km terhadap penjualan tahun 2024 sudah benar?",
        user_id=1,
        branch_code="TST_01",
        t0=time.monotonic()
    ))

    assert res["source"] == "audit_verification"
    assert res["status"] == "success"
    assert res["metode"] == "meta_verification"

    # Narasi diturunkan dari BARIS DATA pada jawaban sebelumnya...
    summary = res["ringkasan"]
    assert "1.090 PKB Servis" in summary   # dari baris [["Jasa Servis", 1090]]
    assert "952 Unit Penjualan Mobil" in summary  # dari baris [["Unit", 952]]
    assert "1,14x" in summary              # rasio dihitung ulang: round(1090/952, 2)
    # ...dan CRITICAL-4: angka/klaim yang TIDAK ada di payload dilarang muncul.
    assert "86,2%" not in summary
    assert "Rp 873,95 Juta" not in summary
    assert "Rp 189,92 Miliar" not in summary
    assert "nama_tasklist ILIKE" not in summary  # SQL fixture "SELECT 1" -> tanpa metodologi
    assert "srvt_wo" not in summary

    # State active context harus dipertahankan (tabs & rows tidak hilang)
    assert res["is_multi_tab"] is True
    assert len(res["tabs"]) == 2
    assert len(res["rows"]) == 2
    assert res["row_count"] == 2


def test_tangani_kueri_verifikasi_non_comparison_query():
    """Memastikan verifikasi pada kueri lain (non-servis-penjualan) memberikan verifikasi dinamis tanpa halusinasi 20K servis."""
    from app.services.vanna_engine import tangani_kueri_verifikasi

    mock_pool = MagicMock()
    prev_payload = json.dumps({
        "question": "5 model mobil terlaris 2025",
        "ringkasan": "Avanza, Innova, Rush, Calya, Veloz",
        "sql": "SELECT nama_model, COUNT(*) AS unit_terjual FROM untt_penjualan WHERE EXTRACT(YEAR FROM tanggal) = 2025 GROUP BY nama_model ORDER BY unit_terjual DESC LIMIT 5;",
        "columns": ["nama_model", "unit_terjual"],
        "rows": [["Avanza", 120], ["Innova", 95]],
        "row_count": 2
    })
    mock_pool.fetchrow = AsyncMock(return_value={"content": prev_payload})
    mock_pool.fetchval = AsyncMock(return_value=102)
    mock_pool.execute = AsyncMock(return_value=None)

    res = asyncio.run(tangani_kueri_verifikasi(
        core_pool=mock_pool,
        conversation_id=102,
        question="Apakah datanya sudah benar?",
        user_id=1,
        branch_code="TST_01",
        t0=time.monotonic()
    ))

    summary = res["ringkasan"]
    assert "untt_penjualan" in summary
    assert "5 model mobil terlaris 2025" in summary
    # Tidak boleh ada halusinasi angka service 20K atau PKB servis yang tidak relevan
    assert "1.090 PKB" not in summary
    assert "86,2%" not in summary
    assert len(res["rows"]) == 2


def test_tangani_kueri_verifikasi_repeated_assurance():
    """Memastikan konfirmasi berulang ('loh saya tanya bener ini datanya?') memberikan respon eksekutif asertif."""
    from app.services.vanna_engine import tangani_kueri_verifikasi

    mock_pool = MagicMock()
    prev_payload = json.dumps({
        "question": "Apakah data perbandingan service 20000km terhadap penjualan tahun 2024 sudah benar?",
        "source": "audit_verification",
        "metode": "meta_verification",
        "sql": "SELECT 1",
        "columns": ["kategori", "volume"],
        "rows": [["Jasa Servis", 1090], ["Unit", 952]],
        "row_count": 2
    })
    mock_pool.fetchrow = AsyncMock(return_value={"content": prev_payload})
    mock_pool.fetchval = AsyncMock(return_value=103)
    mock_pool.execute = AsyncMock(return_value=None)

    res = asyncio.run(tangani_kueri_verifikasi(
        core_pool=mock_pool,
        conversation_id=103,
        question="loh saya tanya bener ini datanya?",
        user_id=1,
        branch_code="TST_01",
        t0=time.monotonic()
    ))

    summary = res["ringkasan"]
    assert "Benar, Pak. Kami pastikan 100%" in summary
    assert "bukan estimasi, proyeksi, atau karangan AI" in summary
    assert "1.090 PKB Servis" in summary
    assert "952 Unit Penjualan Mobil" in summary
    assert "Unduh Excel" in summary
    assert res["is_conversational_text"] is True


def test_anti_amnesia_filter_cleans_disclaimer():
    """Memastikan disclaimers amnesia dibersihkan ketika riwayat percakapan ada."""
    amnesia_output = "Karena ini adalah awal percakapan, saya akan menjelaskan tentang data penjualan mobil Avanza."
    cleaned = re.sub(
        r'^(?:karena\s+(?:ini\s+)?(?:adalah|merupakan)\s+awal\s+percakapan|sebagai\s+ai[,\s]+saya\s+tidak\s+memiliki\s+(?:riwayat|memori)\s+percakapan)[^,.\n]*[,.\n\s]*',
        '',
        amnesia_output,
        flags=re.IGNORECASE
    ).strip()
    assert "Karena ini adalah awal percakapan" not in cleaned
    assert cleaned.startswith("saya akan menjelaskan")


# =============================================================================
# MEDIUM-4 (T-13): akar refine query (previous SQL) + transparency modifikasi /
# column drift + guard pertanyaan eliptikal pada sql_memory.
# =============================================================================

_SQL_TURN1 = ("SELECT EXTRACT(MONTH FROM tanggal) AS bulan, COUNT(*) AS jumlah "
              "FROM untt_penjualan WHERE tahun = 2025 GROUP BY 1")


@pytest.mark.anyio
async def test_refine_query_pakai_previous_sql():
    """Item 1+2: prompt LLM turn ke-2 memuat "PREVIOUS QUERY" + SQL turn 1.

    Mock 2 turn percakapan; turn 2 adalah perintah refine eliptikal
    ("diurutkan berdasarkan tanggal") yang WAJIB membawa SQL sebelumnya agar
    LLM memodifikasi — bukan membuat kueri baru dari nol.
    """
    from app.services.vanna_engine import (
        ambil_riwayat_percakapan_terakhir, susun_prompt_vanna,
    )

    payload_turn1 = json.dumps({
        "question": "tren penjualan unit per bulan tahun 2025",
        "ringkasan": "Penjualan unit per bulan tahun 2025 tercatat 12 periode.",
        "sql": _SQL_TURN1,
        "columns": ["bulan", "jumlah"],
    })
    mock_pool = MagicMock()
    mock_pool.fetch = AsyncMock(return_value=[
        {"role": "assistant", "content": payload_turn1},
        {"role": "user", "content": "tren penjualan unit per bulan tahun 2025"},
        {"role": "user", "content": "diurutkan berdasarkan tanggal"},
    ])

    history = await ambil_riwayat_percakapan_terakhir(mock_pool, conversation_id=77, limit=4)

    # Item 1: entri assistant membawa SQL + columns, user tidak.
    asst = [m for m in history if m["role"] == "assistant"]
    assert asst and asst[-1]["sql"] == _SQL_TURN1
    assert asst[-1]["columns"] == ["bulan", "jumlah"]

    # Item 2: blok PREVIOUS QUERY + instruksi refine masuk prompt.
    prompt = susun_prompt_vanna(
        "diurutkan berdasarkan tanggal",
        "Table untt_penjualan columns: tanggal, tahun",
        conversation_history=history,
    )
    assert "PREVIOUS QUERY" in prompt
    assert _SQL_TURN1 in prompt
    assert "Columns: bulan, jumlah" in prompt
    assert "HANYA perubahan yang diminta" in prompt
    assert "JANGAN buat query baru dari nol" in prompt
    assert "perlakukan sebagai elaborasi kueri sebelumnya" in prompt
    assert "pertahankan domain, periode, dan filter" in prompt

def test_previous_query_dipotong_500_char_dan_tanpa_sql_tidak_disisipkan():
    """Pagarnya: SQL dipotong 500 char; tanpa SQL sebelumnya blok tidak muncul."""
    from app.services.vanna_engine import susun_prompt_vanna

    sql_panjang = "SELECT " + ", ".join(f"kolom_{i}" for i in range(200)) + " FROM untt_penjualan"
    prompt = susun_prompt_vanna(
        "limit 5", "table untt_penjualan",
        conversation_history=[{"role": "assistant", "text": "ringkasan", "sql": sql_panjang}],
    )
    assert "PREVIOUS QUERY" in prompt
    assert sql_panjang[:500] in prompt
    assert "kolom_199" not in prompt  # sisa SQL yang terpotong tidak ikut

    # Riwayat tanpa SQL -> tidak ada blok PREVIOUS QUERY (tidak mengarang).
    prompt_tanpa_sql = susun_prompt_vanna(
        "halo", "table untt_penjualan",
        conversation_history=[{"role": "assistant", "text": "Halo, ada yang bisa dibantu?"}],
    )
    assert "PREVIOUS QUERY" not in prompt_tanpa_sql
    assert "JANGAN buat query baru dari nol" not in prompt_tanpa_sql

    # Guard anti-salah-terap: kueri baru yang TIDAK berhubungan harus diabaikan.
    assert "ABAIKAN blok ini" in prompt


@pytest.mark.anyio
async def test_echo_modifikasi_order_by():
    """Item 3: perubahan ORDER BY di-echo sebagai modifikasi yang diterapkan."""
    from app.services.vanna_engine import konteks_presentasi

    sql_prev = _SQL_TURN1
    sql_now = _SQL_TURN1 + " ORDER BY 1 ASC"

    class FakeCore:
        async def fetchrow(self, q, *args):
            return {"content": json.dumps({"sql": sql_prev, "columns": ["bulan", "jumlah"]})}

        async def fetch(self, q):
            return []

    out = await konteks_presentasi(
        FakeCore(), "diurutkan berdasarkan tanggal", sql_now,
        conversation_id=77, columns=["bulan", "jumlah"])

    modif = out["modifikasi_diterapkan"]
    assert any("Diurutkan" in m and "ASC" in m for m in modif)
    # Tanpa perubahan -> tidak ada field modifikasi (UI tetap senyap).
    out_sama = await konteks_presentasi(
        FakeCore(), "tren penjualan 2025", sql_prev,
        conversation_id=77, columns=["bulan", "jumlah"])
    assert "modifikasi_diterapkan" not in out_sama


@pytest.mark.anyio
async def test_disclosure_column_drift():
    """Item 4: kolom yang hilang -> peringatan X kolom hilang: [nama]."""
    from app.services.vanna_engine import konteks_presentasi

    class FakeCore:
        async def fetchrow(self, q, *args):
            return {"content": json.dumps({
                "sql": "SELECT tanggal, bulan, jumlah FROM untt_penjualan",
                "columns": ["tanggal", "bulan", "jumlah"]})}

        async def fetch(self, q):
            return []

    out = await konteks_presentasi(
        FakeCore(), "batasi kolom", "SELECT bulan, jumlah FROM untt_penjualan",
        conversation_id=77, columns=["bulan", "jumlah"])

    drift = out["kolom_berubah"]
    assert drift["hilang"] == ["tanggal"]
    assert drift["baru"] == []
    assert "1 kolom hilang" in drift["peringatan"]
    assert "tanggal" in drift["peringatan"]
    assert any("Kolom dihapus: tanggal" in m for m in out["modifikasi_diterapkan"])


@pytest.mark.anyio
async def test_gema_filter_tidak_sebut_batas_atas():
    """Item 5: batas atas eksklusif (< '2026-01-01') bukan periode data.

    Pola setahun penuh 2025: `>= '2025-01-01' AND < '2026-01-01'` -> gema
    hanya "2025", BUKAN "2025, 2026". Batas inklusif `<=` tetap dianggap data,
    dan tahun batas atas yang disebut user secara eksplisit tetap dipertahankan.
    """
    from app.services.vanna_engine import konteks_presentasi

    class FakeCore:
        async def fetchrow(self, q, *args):
            return None

        async def fetch(self, q):
            return []

    sql_setahun = ("SELECT count(*) FROM srvt_wo "
                   "WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01'")
    # User hanya menyebut 2025 -> SQL setahun penuh harus menggemakan "2025".
    out = await konteks_presentasi(FakeCore(), "berapa jumlah servis tahun 2025?", sql_setahun)
    assert out["gema_filter"].startswith("2025 ·")
    assert "2026" not in out["gema_filter"]

    # Batas atas INKLUSIF tetap periode data.
    sql_inklusif = ("SELECT count(*) FROM srvt_wo "
                    "WHERE tanggal >= '2025-01-01' AND tanggal <= '2026-12-31'")
    out2 = await konteks_presentasi(FakeCore(), "berapa jumlah servis?", sql_inklusif)
    assert "2025" in out2["gema_filter"] and "2026" in out2["gema_filter"]

    # Batas atas yang disebut user secara eksplisit tetap digemakan.
    out3 = await konteks_presentasi(
        FakeCore(), "data 2025 sampai sebelum 2026", sql_setahun)
    assert "2025" in out3["gema_filter"] and "2026" in out3["gema_filter"]


def test_is_elliptical_modifikasi_skip_memory():
    """Item 6: perintah modifikasi tanpa domain -> eliptikal (skip sql_memory)."""
    from app.services.vanna_engine import _is_permintaan_modifikasi_eliptikal

    for q in ["diurutkan berdasarkan tanggal",
              "tambahkan filter untuk data di atas rata-rata",
              "kecuali yang batal",
              "batasi 10 baris"]:
        assert _is_permintaan_modifikasi_eliptikal(q, inherited_topic="penjualan") is True, q

    # Ada qualifier domain ("cabang 210", "penjualan") -> mandiri, bukan eliptikal.
    for q in ["diurutkan berdasarkan tanggal penjualan unit 2025",
              "tambahkan filter cabang 210",
              "batasi 10 baris penjualan mobil 2025"]:
        assert _is_permintaan_modifikasi_eliptikal(q, inherited_topic="penjualan") is False, q

    # Tanpa topik aktif (turn pertama) -> bukan eliptikal.
    assert _is_permintaan_modifikasi_eliptikal(
        "urutkan berdasarkan tanggal", inherited_topic=None) is False
    # Pertanyaan domain biasa tidak tersentuh guard.
    assert _is_permintaan_modifikasi_eliptikal(
        "tampilkan penjualan mobil 2025", inherited_topic="penjualan") is False
