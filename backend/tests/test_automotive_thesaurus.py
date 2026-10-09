"""Test suite untuk Smart Automotive Domain Thesaurus & Semantic RAG Injection."""
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from app.services.automotive_thesaurus import (
    deteksi_konteks_domain,
    susun_instruksi_domain,
    ambil_semua_aturan_thesaurus,
    AUTOMOTIVE_DOMAIN_RULES,
)
from app.services.vanna_pgvector import (
    cari_konteks_pgvector,
    injeksi_thesaurus_ke_pgvector,
)


def test_deteksi_konteks_penjualan_unit():
    """Menguji deteksi istilah slang omzet dan penjualan unit mobil."""
    res = deteksi_konteks_domain("berapa total omzet penjualan mobil tahun 2025?")
    categories = [r["category"] for r in res]
    assert "penjualan_unit" in categories
    assert any("untt_penjualan" in r["primary_tables"] for r in res)


def test_deteksi_konteks_servis_dan_wo():
    """Menguji deteksi istilah bengkel, work order, dan mekanik."""
    res = deteksi_konteks_domain("tampilkan daftar WO servis bulan ini beserta mekanik")
    categories = [r["category"] for r in res]
    assert "servis_bengkel" in categories
    assert any("srvt_wo" in r["primary_tables"] for r in res)


def test_deteksi_konteks_sparepart():
    """Menguji deteksi suku cadang dan inventori gudang."""
    res = deteksi_konteks_domain("apakah stok sparepart oli masih tersedia di gudang?")
    categories = [r["category"] for r in res]
    assert "suku_cadang_inventori" in categories
    assert any("srvm_parts" in r["primary_tables"] for r in res)
    assert any("srvt_stockparts" in r["primary_tables"] for r in res)


def test_deteksi_konteks_customer_dan_pelanggan():
    """Menguji deteksi entitas customer dan loyalitas pelanggan."""
    res = deteksi_konteks_domain("siapa 5 top customer dengan transaksi terbanyak?")
    categories = [r["category"] for r in res]
    assert "pelanggan_customer" in categories
    assert any("glbm_customer" in r["primary_tables"] for r in res)


def test_susun_instruksi_domain():
    """Menguji perakitan teks panduan bisnis domain otomotif."""
    rules = deteksi_konteks_domain("omzet penjualan")
    instruksi = susun_instruksi_domain(rules)
    assert "=== DOMAIN BUSINESS RULES & SCHEMA CONVENTIONS (AUTOMOTIVE DMS) ===" in instruksi
    assert "untt_penjualan.batal = false AND untt_penjualan.retur = false" in instruksi
    assert "SUM(untt_penjualan.hjakhir)" in instruksi


def test_ambil_semua_aturan_thesaurus():
    """Menguji pengambilan seluruh kamus aturan untuk vektorisasi."""
    entries = ambil_semua_aturan_thesaurus()
    assert len(entries) == len(AUTOMOTIVE_DOMAIN_RULES)
    for entry in entries:
        assert "Domain: Automotive DMS" in entry["content"]
        assert "Rules:" in entry["content"]
        assert isinstance(entry["tables"], list)


@pytest.mark.anyio
async def test_cari_konteks_pgvector_menyertakan_aturan_domain():
    """Menguji apakah pencarian pgvector menyertakan domain guidelines secara otomatis."""
    mock_pool = MagicMock()
    mock_pool.fetch = AsyncMock(return_value=[
        {"content": "Table untt_penjualan (nomor varchar, hjakhir numeric)", "item_type": "ddl"}
    ])
    mock_pool.fetchrow = AsyncMock(return_value=None)

    with patch("app.services.vanna_pgvector.hitung_embedding", AsyncMock(return_value=[0.1] * 384)):
        context, tables = await cari_konteks_pgvector(mock_pool, "TST_01", "berapa omzet tahun 2025?")

        assert "=== DOMAIN BUSINESS RULES & SCHEMA CONVENTIONS (AUTOMOTIVE DMS) ===" in context
        assert "untt_penjualan" in tables


@pytest.mark.anyio
async def test_injeksi_thesaurus_ke_pgvector():
    """Menguji fungsi vektorisasi massal aturan kamus otomotif ke database core."""
    mock_pool = MagicMock()
    mock_pool.execute = AsyncMock()
    mock_pool.fetchrow = AsyncMock(return_value={"id": 999})
    mock_pool.fetch=AsyncMock(return_value=[{'branch_code':'TST_01','schema_config_json':{}},
                                          {'branch_code':'TST_03','schema_config_json':{}}])

    with patch("app.services.vanna_pgvector.hitung_embedding", AsyncMock(return_value=[0.1] * 384)), \
         patch('app.services.kb_scope.item_applies',return_value=True):
        count = await injeksi_thesaurus_ke_pgvector(mock_pool)
        assert count == 2*len(AUTOMOTIVE_DOMAIN_RULES)
        assert mock_pool.fetchrow.call_count == count
        assert {c.args[1] for c in mock_pool.fetchrow.call_args_list}=={'TST_01','TST_03'}


# ---------------------------------------------------------------------------
# Regresi POC Vanna: kolom mati `srvt_wo.totalestimasibiaya`.
#
# Temuan: kolom itu bernilai 0 di SELURUH 138.738 baris `srvt_wo` (terverifikasi
# langsung ke DB tenant TST_01). Thesaurus versi lama justru meng-endorse kolom
# itu sebagai "omzet servis" (kategori servis_bengkel, komparasi_performa_tahunan,
# dan bengkel_gr_bp_dan_sa), sehingga kriteria verdict engine custom untuk Q4
# salah dan Test D sempat salah verdict. Omzet servis yang benar ada di
# `srvt_faktur.grandtotal` (KB global #9648/#9649/#9655).
# ---------------------------------------------------------------------------

KOLOM_MATI = "totalestimasibiaya"
RUMUS_OMZET_SERVIS = "SUM(srvt_faktur.grandtotal)"


def test_kolom_mati_tidak_ada_di_seluruh_aturan_thesaurus():
    """Kolom mati tidak boleh lagi disebut di guideline thesaurus mana pun."""
    teks = susun_instruksi_domain(AUTOMOTIVE_DOMAIN_RULES)
    assert KOLOM_MATI not in teks.lower()


def test_kolom_mati_tidak_ada_di_entry_kb_vektor():
    """Bahan vektorisasi tenant_vector_kb juga wajib bebas kolom mati."""
    for entry in ambil_semua_aturan_thesaurus():
        assert KOLOM_MATI not in entry["content"].lower(), entry["category"]


def test_aturan_servis_bengkel_pakai_grandtotal_srvt_faktur():
    """Kategori servis_bengkel wajib mengarahkan omzet ke srvt_faktur.grandtotal."""
    rules = deteksi_konteks_domain("berapa omzet servis bengkel tahun 2025?")
    kategori = {r["category"] for r in rules}
    assert "servis_bengkel" in kategori

    teks = susun_instruksi_domain(rules)
    assert RUMUS_OMZET_SERVIS in teks
    assert "srvt_faktur.nomor_wo = srvt_wo.nomor" in teks

    # srvt_faktur harus tersedia sebagai tabel acuan kategori ini
    tabel_servis = next(r["primary_tables"] for r in rules if r["category"] == "servis_bengkel")
    assert "srvt_faktur" in tabel_servis


def test_aturan_rincian_mekanik_memakai_identitas_transaksi_yang_tepat():
    rules = deteksi_konteks_domain(
        "laporan jumlah servis per mekanik tahun 2025")
    service_rule = next(
        rule for rule in rules if rule["category"] == "servis_bengkel")
    text = susun_instruksi_domain([service_rule]).lower()

    assert "srvt_fakturdetail.kode_mechanic" in text
    assert "srvt_fakturdetail.nomor_faktur = srvt_faktur.nomor" in text
    assert "count(distinct srvt_faktur.nomor_wo)" in text
    assert "jangan menganggap srvt_wo.nama_foreman" in text
    assert "srvt_fakturdetail" in service_rule["primary_tables"]


def test_kriteria_komparasi_performa_tahunan_pakai_grandtotal_srvt_faktur():
    """Kriteria verdict Q4 (komparasi divisi tahunan) tidak lagi menuntut kolom mati."""
    rules = deteksi_konteks_domain("bandingkan performa tiap divisi dalam tiap tahunnya")
    kategori = {r["category"] for r in rules}
    assert "komparasi_performa_tahunan" in kategori

    teks = susun_instruksi_domain(rules)
    assert RUMUS_OMZET_SERVIS in teks
    assert KOLOM_MATI not in teks.lower()

    tabel_komparasi = next(
        r["primary_tables"] for r in rules if r["category"] == "komparasi_performa_tahunan")
    assert "srvt_faktur" in tabel_komparasi


def test_aturan_revenue_per_faktur_pakai_grandtotal_srvt_faktur():
    """Rata-rata revenue per faktur servis (KB global #9655) memakai srvt_faktur."""
    rules = deteksi_konteks_domain("rata-rata revenue per faktur servis bengkel")
    teks = susun_instruksi_domain(rules)
    assert "SUM(srvt_faktur.grandtotal) / COUNT(srvt_faktur.nomor)" in teks
    assert KOLOM_MATI not in teks.lower()


def test_aturan_gr_bp_tidak_mengarang_mapping_atau_menyebut_detail_sebagai_omzet():
    rule = next(
        item for item in AUTOMOTIVE_DOMAIN_RULES
        if item["category"] == "bengkel_gr_bp_dan_sa"
    )
    text = " ".join(rule["guidelines"]).lower()

    assert "belum terverifikasi" in text
    assert "jangan menafsirkan srvt_wo.jenisservice atau bodypaint" in text
    assert "nilai komponen detail pekerjaan" in text
    assert "bukan omzet faktur" in text
    assert "srvt_faktur.grandtotal" in text
    assert "bodypaint = false untuk general repair" not in text


@pytest.mark.integration
@pytest.mark.anyio
async def test_query_omzet_servis_menghasilkan_angka_positif():
    """Integrasi DB tenant nyata: rumus omzet servis thesaurus harus > 0.

    Membuktikan di database nyata bahwa:
      1. `srvt_faktur` ada di whitelist tenant (`tabel_diizinkan`), sehingga
         tabel pengganti itu memang boleh dipakai verifier; dan
      2. SUM(srvt_faktur.grandtotal) non-batal > 0 (angka riil, bukan 0);
      3. kolom mati `srvt_wo.totalestimasibiaya` memang 0 — alasan rumus lama
         selalu menghasilkan 0.

    Dilewati (skip) bila core PostgreSQL / DB tenant tidak tersedia.
    """
    import json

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
        try:
            tenant = await resolve_tenant(core, "TST_01")
            pool = await manager.get_pool(tenant)
        except Exception:
            pytest.skip("DB tenant TST_01 tidak dapat dijangkau, lewati integrasi DB.")
            return

        kb = tenant.get("knowledge_base")
        if isinstance(kb, str):
            kb = json.loads(kb)
        kb = kb or {}
        diizinkan = kb.get("tabel_diizinkan") or []
        dilarang = kb.get("tabel_dilarang") or []
        # Bila tenant memakai allowlist eksplisit, srvt_faktur wajib ada di dalamnya.
        if diizinkan:
            assert "srvt_faktur" in diizinkan, (
                "srvt_faktur (sumber omzet servis) tidak ada di tabel_diizinkan tenant")
        assert "srvt_faktur" not in dilarang

        async with pool.acquire() as tconn:
            omzet = await tconn.fetchval(
                "SELECT COALESCE(SUM(grandtotal), 0) FROM srvt_faktur "
                "WHERE NOT COALESCE(batal, false)"
            )
            angka_kolom_mati = await tconn.fetchval(
                "SELECT COALESCE(SUM(totalestimasibiaya), 0) FROM srvt_wo "
                "WHERE NOT COALESCE(batal, false)"
            )

        assert omzet and omzet > 0, (
            f"omzet servis dari srvt_faktur.grandtotal harus > 0, dapat {omzet}")
        assert angka_kolom_mati == 0, (
            "kolom mati srvt_wo.totalestimasibiaya diharapkan 0; "
            "bila kini berisi data, aturan thesaurus perlu ditinjau ulang")
    finally:
        await manager.close_all()
        await core.close()
