"""Regresi periode omzet servis: TANGGAL FAKTUR (`f.tanggal`), bukan tanggal WO.

Keputusan atasan (standar akuntansi / revenue recognition): omzet servis diakui
pada TANGGAL FAKTUR `srvt_faktur.tanggal`, BUKAN tanggal buka WO
`srvt_wo.tanggal`. POC Vanna sudah benar sejak awal (filter `f.tanggal`).

Bukti selisih pada DB tenant TST_01 (tahun 2025, non-batal):
  - filter `srvt_faktur.tanggal` -> Rp 14.650.498.858  (13.298 faktur)  <- BENAR
  - filter `srvt_wo.tanggal`     -> Rp 14.646.639.247  (13.282 faktur)  <- SALAH
  - selisih Rp 3.859.611 = faktur yang tanggalnya beda tahun dari WO-nya.

Audit live (audit_logs id 4158) membuktikan jalur LLM menjawab pertanyaan
"total omzet servis bengkel tahun 2025" dengan
`FROM srvt_wo w JOIN srvt_faktur f ON f.nomor_wo = w.nomor ... WHERE w.tanggal >= ...`
sehingga angkanya melenceng. Karena itu aturan periode wajib ikut ke prompt
hasil retrieval konteks (thesaurus), bukan hanya ke jalur SQL deterministik.
"""
import pytest

from app.services.automotive_thesaurus import (
    AUTOMOTIVE_DOMAIN_RULES,
    ambil_semua_aturan_thesaurus,
    deteksi_konteks_domain,
    susun_instruksi_domain,
)
from app.services.vanna_engine import (
    cek_apakah_minta_rincian_terpisah,
    susun_kueri_komparasi_deterministik,
    susun_prompt_vanna,
)

OMZET_SERVIS_2025_FAKTUR = 14_650_498_858
OMZET_SERVIS_2025_WO = 14_646_639_247  # angka salah (tanggal WO) — jangan kembali

PERTANYAAN = "total omzet servis bengkel tahun 2025"
KATEGORI_SERVIS = ("servis_bengkel", "komparasi_performa_tahunan", "bengkel_gr_bp_dan_sa")
WHITELIST_SERVIS = {"srvt_wo", "srvt_faktur"}


# ---------------------------------------------------------------------------
# 1. Aturan thesaurus (sumber konteks prompt) wajib menyebut tanggal faktur.
# ---------------------------------------------------------------------------

def test_aturan_servis_mewajibkan_tanggal_faktur():
    """Semua kategori yang menghitung omzet servis menyebut periode = tanggal faktur."""
    rules = deteksi_konteks_domain(PERTANYAAN)
    kategori = {r["category"] for r in rules}
    assert "servis_bengkel" in kategori

    teks = susun_instruksi_domain(rules)
    assert "srvt_faktur.tanggal" in teks
    assert "srvt_wo.tanggal" in teks  # disebut eksplisit sebagai yang DILARANG
    assert "revenue recognition" in teks.lower()

    # Aturan inti tetap utuh (tidak diregresi ke kolom mati).
    assert "SUM(srvt_faktur.grandtotal)" in teks
    assert "totalestimasibiaya" not in teks.lower()


def test_setiap_aturan_omzet_servis_di_thesaurus_punya_aturan_periode():
    """Tiap kategori penghitung omzet servis wajib membawa aturan periode tanggal faktur."""
    aturan_servis = [r for r in AUTOMOTIVE_DOMAIN_RULES if r["category"] in KATEGORI_SERVIS]
    assert aturan_servis, "kategori omzet servis tidak ditemukan"

    for rule in aturan_servis:
        teks = "\n".join(rule["guidelines"])
        assert "srvt_faktur.tanggal" in teks, rule["category"]


def test_bahan_vektorisasi_kb_membawa_aturan_periode():
    """tenant_vector_kb (hasil vektorisasi thesaurus) juga memuat aturan tanggal faktur."""
    entries = {e["category"]: e["content"] for e in ambil_semua_aturan_thesaurus()}
    assert "srvt_faktur.tanggal" in entries["servis_bengkel"]
    assert "srvt_faktur.tanggal" in entries["komparasi_performa_tahunan"]


# ---------------------------------------------------------------------------
# 2. Prompt jalur LLM (tempat insiden nyata terjadi) wajib memuat larangan.
# ---------------------------------------------------------------------------

def test_prompt_vanna_memuat_aturan_periode_omzet_servis():
    prompt = susun_prompt_vanna(PERTANYAAN, "Table srvt_faktur",
                                tabel_diizinkan=WHITELIST_SERVIS)
    assert "PERIODE OMZET SERVIS" in prompt
    assert "srvt_faktur.tanggal" in prompt
    # Hukum batal/retur tetap berlaku untuk kedua tabel.
    assert "NOT COALESCE(srvt_faktur.batal, false)" in prompt
    assert "NOT COALESCE(w.batal, false)" in prompt


def test_blok_previous_query_melarang_ganti_kolom_tanggal_omzet():
    """Refine turn sebelumnya tak boleh menyeret kembali filter tanggal WO."""
    from app.services.vanna_engine import _blok_previous_query

    blok = _blok_previous_query([
        {"role": "assistant", "sql": "SELECT 1 FROM srvt_wo w JOIN srvt_faktur f ON f.nomor_wo = w.nomor",
         "columns": ["total_omzet_servis"]},
    ])
    assert "srvt_faktur.tanggal" in blok


# ---------------------------------------------------------------------------
# 3. Jalur SQL deterministik (0 token) tetap memakai tanggal faktur.
# ---------------------------------------------------------------------------

def test_rincian_terpisah_servis_filter_tanggal_faktur():
    info = cek_apakah_minta_rincian_terpisah(
        "tampilkan rincian transaksi servis 2024 dan 2025 terpisah",
        inherited_topic="servis", allowed_tables=WHITELIST_SERVIS)
    assert info is not None
    for domain in info["domains"]:
        sql = domain["sql"]
        assert "YEAR FROM f.tanggal" in sql, sql
        assert "w.tanggal" not in sql, sql


def test_komparasi_servis_filter_tanggal_faktur():
    sql = susun_kueri_komparasi_deterministik(
        {"periods": [2024, 2025], "subject": "servis"},
        "bandingkan jumlah servis 2024 vs 2025",
        allowed_tables=WHITELIST_SERVIS)
    assert sql is not None
    assert "YEAR FROM f.tanggal" in sql, sql
    assert "w.tanggal" not in sql, sql
    # Jumlah WO tetap dari srvt_wo (metrik kunjungan, bukan omzet).
    assert "COUNT(DISTINCT w.nomor) AS jumlah_wo" in sql, sql


# ---------------------------------------------------------------------------
# 4. Integrasi DB tenant nyata: angka wajib 14.650.498.858, bukan 14.646.639.247.
# ---------------------------------------------------------------------------

@pytest.mark.integration
@pytest.mark.anyio
async def test_db_omzet_servis_2025_sesuai_tanggal_faktur():
    """Komparasi SQL deterministik di DB nyata: 2025 = Rp 14.650.498.858."""
    from tests.test_vanna_omzet_servis import _pool_tenant

    manager, pool, core, tenant = await _pool_tenant()
    try:
        import json

        kb = tenant.get("knowledge_base")
        if isinstance(kb, str):
            kb = json.loads(kb)
        diizinkan = set((kb or {}).get("tabel_diizinkan") or [])

        sql = susun_kueri_komparasi_deterministik(
            {"periods": [2024, 2025], "subject": "servis"},
            "bandingkan performa servis tahun 2024 vs 2025",
            allowed_tables=diizinkan)
        assert sql is not None

        async with pool.acquire() as conn:
            recs = await conn.fetch(sql)
            fakta = {int(r["tahun"]): int(r["total_biaya_servis"]) for r in recs}

            # Pembanding: filter tanggal WO (angka lama yang SALAH).
            salah = await conn.fetchval("""
                SELECT COALESCE(SUM(f.grandtotal), 0)
                FROM srvt_faktur f JOIN srvt_wo w ON f.nomor_wo = w.nomor
                WHERE NOT COALESCE(f.batal, FALSE) AND NOT COALESCE(w.batal, FALSE)
                  AND w.tanggal >= DATE '2025-01-01' AND w.tanggal < DATE '2026-01-01'
            """)

        assert fakta[2025] == OMZET_SERVIS_2025_FAKTUR, fakta
        assert int(salah) == OMZET_SERVIS_2025_WO, salah
        assert fakta[2025] != OMZET_SERVIS_2025_WO
        assert fakta[2024] > 0, fakta
    finally:
        await manager.close_all()
        await core.close()
