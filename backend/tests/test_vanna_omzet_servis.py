"""Regresi omzet servis: `srvt_wo.totalestimasibiaya` (kolom mati) -> `srvt_faktur.grandtotal`.

Konteks (branch master, HEAD 370238f): perbaikan thesaurus (370238f) mengganti
rumus omzet servis ke `SUM(srvt_faktur.grandtotal)`, tetapi JALUR YANG BENAR-BENAR
DIPANGGIL CHAT masih memakai kolom mati `srvt_wo.totalestimasibiaya`:

  1. `cek_apakah_minta_rincian_terpisah` -> `SUM(totalestimasibiaya) OVER()`
     sebagai `total_omzet_tahun` (dipakai jalur fanout multi-tab).
  2. `susun_kueri_komparasi_deterministik` (subject servis) -> `SUM(totalestimasibiaya)`
     sebagai `total_biaya_servis` (dipakai jalur komparasi 0-token).

Kolom `srvt_wo.totalestimasibiaya` bernilai 0 di SELURUH 138.738 baris DB tenant
TST_01, sehingga kedua jalur itu selalu menjawab Rp 0 padahal omzet servis 2025
nyata = Rp 14.650.498.858 (14,65 Miliar).

Fix: kedua builder memakai `srvt_faktur f JOIN srvt_wo w ON f.nomor_wo = w.nomor`
dengan `SUM(f.grandtotal)` + filter `NOT COALESCE(f.batal, FALSE)` dan
`NOT COALESCE(w.batal, FALSE)`.
"""
import pytest

from app.services.vanna_engine import (
    FILTER_BATAL_RETUR_APPLIED,
    _terapkan_filter_batal_retur,
    cek_apakah_minta_rincian_terpisah,
    susun_kueri_komparasi_deterministik,
    validasi_readonly_ast_vanna,
)

KOLOM_MATI = "totalestimasibiaya"
RUMUS_OMZET = "SUM(f.grandtotal)"
JOIN_FAKTUR_WO = "ON f.nomor_wo = w.nomor"
# Angka terverifikasi 2025 di DB tenant TST_01 (lihat susun_kueri_revenue_dealer).
OMZET_SERVIS_2025 = 14_650_498_858

WHITELIST_SERVIS = {"srvt_wo", "srvt_faktur"}
PERTANYAAN_RINCIAN = "tampilkan rincian transaksi servis 2024 dan 2025 terpisah"


# ---------------------------------------------------------------------------
# Unit: bentuk SQL kedua builder (tanpa DB)
# ---------------------------------------------------------------------------

def test_rincian_servis_pakai_grandtotal_srvt_faktur():
    """Rincian servis terpisah: omzet dari srvt_faktur.grandtotal, bukan kolom mati."""
    info = cek_apakah_minta_rincian_terpisah(
        PERTANYAAN_RINCIAN, inherited_topic="servis",
        allowed_tables=WHITELIST_SERVIS)
    assert info is not None
    assert info["category"] == "rincian_terpisah"
    assert info["table"] == "srvt_wo"
    assert len(info["domains"]) == 2

    for domain in info["domains"]:
        sql = domain["sql"]
        assert KOLOM_MATI not in sql, sql
        assert RUMUS_OMZET in sql, sql
        assert JOIN_FAKTUR_WO in sql, sql
        assert "FROM srvt_faktur f" in sql, sql
        assert "NOT COALESCE(f.batal, FALSE)" in sql, sql
        assert "NOT COALESCE(w.batal, FALSE)" in sql, sql
        # Kontrak jalur fanout: window total per tahun + LIMIT 50 tetap utuh.
        assert "SUM(f.grandtotal) OVER() AS total_omzet_tahun" in sql, sql
        assert "COUNT(*) OVER() AS total_transaksi_tahun" in sql, sql
        assert "LIMIT 50" in sql, sql
        # SQL deterministik internal wajib lolos gerbang AST.
        validasi_readonly_ast_vanna(sql)


def test_rincian_servis_kolom_tampil_tetap_lengkap():
    """Kolom identitas WO (nomor/customer/nopolisi) tetap tampil dari srvt_wo."""
    info = cek_apakah_minta_rincian_terpisah(
        PERTANYAAN_RINCIAN, inherited_topic="servis",
        allowed_tables=WHITELIST_SERVIS)
    sql = info["domains"][0]["sql"]
    for kolom in ("f.nomor", "f.tanggal", "w.nomor_customer", "w.nopolisi", "f.grandtotal"):
        assert kolom in sql, (kolom, sql)


def test_komparasi_tahunan_servis_pakai_grandtotal_srvt_faktur():
    """Komparasi tahunan servis: omzet dari srvt_faktur.grandtotal, bukan kolom mati."""
    sql = susun_kueri_komparasi_deterministik(
        {"periods": [2024, 2025], "subject": "servis"},
        "bandingkan jumlah servis 2024 vs 2025",
        allowed_tables=WHITELIST_SERVIS)
    assert sql is not None
    assert KOLOM_MATI not in sql, sql
    assert RUMUS_OMZET in sql, sql
    assert JOIN_FAKTUR_WO in sql, sql
    assert "FROM srvt_faktur f" in sql, sql
    assert "NOT COALESCE(f.batal, FALSE)" in sql, sql
    assert "NOT COALESCE(w.batal, FALSE)" in sql, sql
    assert "AS total_biaya_servis" in sql, sql
    # HIGH-3 tetap aman: hitungan WO memakai alias kuantitas, bukan nama moneter.
    assert "AS jumlah_wo" in sql, sql
    assert "AS total_servis" not in sql, sql
    validasi_readonly_ast_vanna(sql)


def test_disclosure_filter_batal_tidak_regresi():
    """Kedua SQL baru tetap diklasifikasi 'applied' (tidak memicu peringatan data batal)."""
    info = cek_apakah_minta_rincian_terpisah(
        PERTANYAAN_RINCIAN, inherited_topic="servis",
        allowed_tables=WHITELIST_SERVIS)
    for domain in info["domains"]:
        _, status = _terapkan_filter_batal_retur(
            domain["sql"], PERTANYAAN_RINCIAN, izinkan_repair=False)
        assert status == FILTER_BATAL_RETUR_APPLIED, (domain["id"], status)

    sql_komp = susun_kueri_komparasi_deterministik(
        {"periods": [2024, 2025], "subject": "servis"},
        "bandingkan jumlah servis 2024 vs 2025")
    _, status = _terapkan_filter_batal_retur(
        sql_komp, "bandingkan jumlah servis 2024 vs 2025", izinkan_repair=False)
    assert status == FILTER_BATAL_RETUR_APPLIED, status


def test_whitelist_servis_wajib_ada_srvt_faktur():
    """Tanpa srvt_faktur di whitelist tenant, builder servis mundur ke jalur LLM (None).

    Bukti tidak ada SQL yang menunjuk tabel di luar izin verifier; perilaku
    graceful-fallback lama dipertahankan.
    """
    assert cek_apakah_minta_rincian_terpisah(
        PERTANYAAN_RINCIAN, inherited_topic="servis",
        allowed_tables={"srvt_wo"}) is None
    assert cek_apakah_minta_rincian_terpisah(
        PERTANYAAN_RINCIAN, inherited_topic="servis",
        allowed_tables={"srvt_wo", "srvt_faktur"}) is not None

    comp = {"periods": [2024, 2025], "subject": "servis"}
    assert susun_kueri_komparasi_deterministik(
        comp, "bandingkan servis 2024 vs 2025", allowed_tables={"srvt_wo"}) is None
    assert susun_kueri_komparasi_deterministik(
        comp, "bandingkan servis 2024 vs 2025",
        allowed_tables={"srvt_wo", "srvt_faktur"}) is not None


def test_non_servis_tidak_terdampak():
    """Jalur non-servis tetap memakai tabel tunggalnya (tanpa join faktur)."""
    sql = susun_kueri_komparasi_deterministik(
        {"periods": [2024, 2025], "subject": "penjualan"},
        "bandingkan penjualan 2024 vs 2025",
        allowed_tables={"untt_penjualan"})
    assert sql is not None
    assert "FROM untt_penjualan" in sql
    assert "srvt_faktur" not in sql

    rincian = cek_apakah_minta_rincian_terpisah(
        "tampilkan rincian transaksi penjualan 2024 dan 2025 terpisah",
        allowed_tables={"untt_penjualan"})
    assert rincian is not None
    assert "FROM untt_penjualan" in rincian["domains"][0]["sql"]
    assert "srvt_faktur" not in rincian["domains"][0]["sql"]


# ---------------------------------------------------------------------------
# Integrasi DB tenant nyata: bukti total > 0 (bukan Rp 0)
# ---------------------------------------------------------------------------

async def _pool_tenant(branch="TST_01"):
    """Pool tenant + knowledge_base-nya; skip bila DB tidak tersedia."""
    import asyncpg

    from app.core.config import settings
    from app.services.chat_pipeline import resolve_tenant
    from app.services.tenant_pool import TenantPoolManager

    try:
        core = await asyncpg.connect(
            host=settings.core_db_host,
            port=settings.core_db_port,
            user=settings.core_db_user,
            password=settings.core_db_password,
            database=settings.core_db_name,
        )
    except Exception:
        pytest.skip("Core PostgreSQL (port 5433) tidak aktif, lewati integrasi DB.")
        return

    # Manager terpisah supaya singleton global app tidak tercemar test ini.
    manager = TenantPoolManager(max_pools=1, pool_max_size=2)
    try:
        tenant = await resolve_tenant(core, branch)
        pool = await manager.get_pool(tenant)
    except Exception:
        await manager.close_all()
        await core.close()
        pytest.skip(f"DB tenant {branch} tidak dapat dijangkau, lewati integrasi DB.")
        return
    return manager, pool, core, tenant


@pytest.mark.integration
@pytest.mark.anyio
async def test_db_rincian_servis_total_omzet_positif():
    """Rincian servis 2024 & 2025 di DB nyata: total_omzet_tahun > 0 (bukan Rp 0)."""
    import json

    manager, pool, core, tenant = await _pool_tenant()
    try:
        kb = tenant.get("knowledge_base")
        if isinstance(kb, str):
            kb = json.loads(kb)
        kb = kb or {}
        diizinkan = set(kb.get("tabel_diizinkan") or [])
        dilarang = set(kb.get("tabel_dilarang") or [])
        # Langkah verifikasi: srvt_faktur (sumber omzet servis) memang boleh dipakai.
        assert "srvt_faktur" in diizinkan, "srvt_faktur tidak ada di tabel_diizinkan tenant"
        assert "srvt_faktur" not in dilarang

        info = cek_apakah_minta_rincian_terpisah(
            PERTANYAAN_RINCIAN, inherited_topic="servis",
            allowed_tables=diizinkan)
        assert info is not None, "whitelist tenant nyata menolak builder rincian servis"

        async with pool.acquire() as tconn:
            per_tahun = {}
            for domain in info["domains"]:
                recs = await tconn.fetch(domain["sql"])
                assert recs, f"{domain['id']}: tidak ada baris"
                total = recs[0]["total_omzet_tahun"]
                per_tahun[domain["id"]] = total
                assert total is not None and total > 0, (
                    f"{domain['id']}: total_omzet_tahun harus > 0, dapat {total}")

        assert per_tahun["thn_2025"] == pytest.approx(OMZET_SERVIS_2025, rel=0.01), per_tahun
        assert per_tahun["thn_2024"] > 0, per_tahun
    finally:
        await manager.close_all()
        await core.close()


@pytest.mark.integration
@pytest.mark.anyio
async def test_db_komparasi_tahunan_servis_total_positif():
    """Komparasi tahunan servis di DB nyata: total_biaya_servis > 0 tiap tahun."""
    import json

    manager, pool, core, tenant = await _pool_tenant()
    try:
        kb = tenant.get("knowledge_base")
        if isinstance(kb, str):
            kb = json.loads(kb)
        kb = kb or {}
        diizinkan = set(kb.get("tabel_diizinkan") or [])

        sql = susun_kueri_komparasi_deterministik(
            {"periods": [2024, 2025], "subject": "servis"},
            "bandingkan performa servis tahun 2024 vs 2025",
            allowed_tables=diizinkan)
        assert sql is not None, "whitelist tenant nyata menolak builder komparasi servis"

        async with pool.acquire() as tconn:
            recs = await tconn.fetch(sql)

        assert recs, "komparasi servis tidak menghasilkan baris"
        hasil = {int(r["tahun"]): r for r in recs}
        assert set(hasil) == {2024, 2025}, sorted(hasil)
        for tahun, row in hasil.items():
            assert row["total_biaya_servis"] > 0, (tahun, row["total_biaya_servis"])
            assert row["jumlah_wo"] > 0, (tahun, row["jumlah_wo"])
        assert hasil[2025]["total_biaya_servis"] == pytest.approx(
            OMZET_SERVIS_2025, rel=0.01), hasil[2025]["total_biaya_servis"]
    finally:
        await manager.close_all()
        await core.close()


@pytest.mark.integration
@pytest.mark.anyio
@pytest.mark.parametrize("branch", ["TST_01", "TST_02"])
async def test_db_fanout_servis_km_2023_di_bawah_statement_timeout(branch):
    """Regresi live untuk substring tasklist yang sebelumnya scan 927 ribu baris."""
    import re
    import time

    from app.core.config import settings

    manager, pool, core, _tenant = await _pool_tenant(branch)
    sql = """
        SELECT COUNT(DISTINCT w.nomor) AS jumlah_pkb,
               COUNT(DISTINCT f.nomor) AS jumlah_faktur,
               COALESCE(SUM(f.grandtotal), 0) AS omzet
        FROM srvt_wo w
        JOIN (
            SELECT DISTINCT d.nomor_wo
            FROM srvt_wodetail d
            WHERE (
                d.nama_tasklist ILIKE '% 20.000%'
                OR d.nama_tasklist ILIKE '20.000%'
                OR d.nama_tasklist ILIKE '% 20K%'
                OR d.nama_tasklist ILIKE '20K%'
                OR d.nama_tasklist ILIKE '%(20K)%'
                OR d.nama_tasklist ILIKE '% 20000%'
                OR d.nama_tasklist ILIKE '20000%'
            )
            AND d.nama_tasklist NOT ILIKE '%120K%'
            AND d.nama_tasklist NOT ILIKE '%220K%'
            AND d.nama_tasklist NOT ILIKE '%120.000%'
            AND d.nama_tasklist NOT ILIKE '%220.000%'
        ) d20 ON d20.nomor_wo = w.nomor
        JOIN srvt_faktur f ON f.nomor_wo = w.nomor
        WHERE w.batal = false
          AND NOT COALESCE(f.batal, false)
          AND f.tanggal >= DATE '2023-01-01'
          AND f.tanggal < DATE '2024-01-01'
    """
    timeout = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(ms|s|min)?\s*", settings.statement_timeout)
    assert timeout, f"format STATEMENT_TIMEOUT tidak dikenali: {settings.statement_timeout!r}"
    timeout_ms = float(timeout.group(1)) * {None: 1, "ms": 1, "s": 1000, "min": 60_000}[timeout.group(2)]
    try:
        async with pool.acquire() as conn:
            async with conn.transaction(readonly=True):
                await conn.execute(
                    f"SET LOCAL statement_timeout = '{settings.statement_timeout}'"
                )
                started = time.perf_counter()
                plan = await conn.fetch("EXPLAIN (ANALYZE, BUFFERS) " + sql)
                wall_ms = (time.perf_counter() - started) * 1000

        plan_text = "\n".join(row[0] for row in plan)
        match = re.search(r"Execution Time: ([0-9.]+) ms", plan_text)
        assert match, plan_text
        execution_ms = float(match.group(1))
        assert "Bitmap Index Scan on idx_srvt_wodetail_nama_tasklist_trgm" in plan_text, plan_text
        assert execution_ms < timeout_ms, (branch, execution_ms, timeout_ms, plan_text)
        assert wall_ms < timeout_ms, (branch, wall_ms, timeout_ms, plan_text)
    finally:
        await manager.close_all()
        await core.close()
