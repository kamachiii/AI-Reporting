"""Script Seeding & Sinkronisasi Knowledge Base 3S — KB GLOBAL + THESAURUS SAJA.

Lingkup skrip ini (dan hanya ini):
1. Menambahkan 8 Golden Few-Shot Dealership Templates ke global_knowledge_base.
2. Vektorisasi 8 Golden Templates ke tenant_vector_kb (branch_code = 'GLOBAL').
3. Vektorisasi seluruh aturan Automotive Domain Thesaurus ke tenant_vector_kb.

Skrip ini TIDAK PERNAH menulis `tenants` / KB tenant — dijaga test
`tests/test_seed_kb_tenant_isolation.py` (modul ini tidak boleh mengeluarkan
SQL apa pun ke tabel `tenants`).

KB TENANT dikelola di tempat lain:
- Admin panel  : PUT /admin/tenants/{branch_code}/knowledge-base
                 (validasi `validate_kb` + audit `admin_audit`).
- Promosi KB   : menu promosi (menambahkan `contoh_tanya` ke KB tenant).
- Bootstrap tenant BARU (KB masih kosong): `python scripts/apply_kb_tenant.py
  --branch <KODE> --confirm` — fail-closed, menolak menulis bila KB live sudah
  berisi DAN berbeda dari snapshot.

KENAPA tenant KB dikeluarkan dari sini (jangan dihidupkan lagi):
- Konstanta `TENANT_KB_TST_01` (dihapus) adalah salinan BASI KB live TST_01:
  allowlist 12 tabel dari 19 tabel live (tanpa `srvt_faktur`, `srvm_parts`,
  `glbm_bank`, `untt_pesananaccessories`, ...) dan `contoh_tanya` berbentuk
  list[str] — bentuk yang DITOLAK `validate_kb` (8 error).
- Menjalankan `update_tenant_kb_tst01()` dahulu MENIMPA KB live sehingga
  `srvt_faktur` hilang dari allowlist -> rumus omzet servis
  `SUM(srvt_faktur.grandtotal)` (fix Rp 14,65 M) kembali Rp 0, dan alur
  promosi KB TST_01 selalu gagal 422 karena `contoh_tanya` ikut tertimpa.

PERINGATAN SEBELUM MENJALANKAN (baca dulu):
- JANGAN dipakai untuk sinkronisasi thesaurus. Selaras migration 019, pakai
  POST /admin/vanna/sync-thesaurus (injeksi_thesaurus_ke_pgvector) yang
  bersih-lalu-tulis.
"""
import asyncio
import json
import logging
import time
import asyncpg
from app.core.config import settings
from app.services.automotive_thesaurus import ambil_semua_aturan_thesaurus
from app.services.vanna_pgvector import hitung_embedding, injeksi_thesaurus_ke_pgvector, simpan_vektor_item

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# 8 Golden Few-Shot Dealership Templates
GOLDEN_TEMPLATES = [
    {
        "question": "Bandingkan performa tiap divisi dalam tiap tahunnya",
        "category": "komparasi_performa_tahunan",
        "title": "Komparasi Performa Tahunan Operasional",
        "tables": ["untt_penjualan", "srvt_faktur", "srvt_wo", "srvt_wodetail"],
        "sql": """SELECT 
    tahun,
    COALESCE(SUM(omzet_unit), 0) AS omzet_penjualan_unit,
    COALESCE(SUM(unit_terjual), 0) AS volume_unit_terjual,
    COALESCE(SUM(omzet_servis), 0) AS omzet_servis_bengkel,
    COALESCE(SUM(unit_servis), 0) AS volume_unit_entry,
    COALESCE(SUM(omzet_sparepart), 0) AS omzet_sparepart_bengkel
FROM (
    SELECT 
        EXTRACT(YEAR FROM tanggal)::INT AS tahun,
        SUM(hjakhir) AS omzet_unit,
        COUNT(nomor) AS unit_terjual,
        0::NUMERIC AS omzet_servis,
        0::BIGINT AS unit_servis,
        0::NUMERIC AS omzet_sparepart
    FROM untt_penjualan
    WHERE NOT COALESCE(batal, FALSE) AND NOT COALESCE(retur, FALSE)
    GROUP BY EXTRACT(YEAR FROM tanggal)::INT
    UNION ALL
    SELECT 
        EXTRACT(YEAR FROM f.tanggal)::INT AS tahun,
        0::NUMERIC AS omzet_unit,
        0::BIGINT AS unit_terjual,
        COALESCE(SUM(f.grandtotal), 0) AS omzet_servis,
        COUNT(DISTINCT w.nomor) AS unit_servis,
        0::NUMERIC AS omzet_sparepart
    FROM srvt_faktur f
    JOIN srvt_wo w ON f.nomor_wo = w.nomor
    WHERE NOT COALESCE(f.batal, FALSE) AND NOT COALESCE(w.batal, FALSE)
    GROUP BY EXTRACT(YEAR FROM f.tanggal)::INT
    UNION ALL
    SELECT 
        EXTRACT(YEAR FROM w.tanggal)::INT AS tahun,
        0::NUMERIC AS omzet_unit,
        0::BIGINT AS unit_terjual,
        0::NUMERIC AS omzet_servis,
        0::BIGINT AS unit_servis,
        SUM(d.part) AS omzet_sparepart
    FROM srvt_wodetail d
    JOIN srvt_wo w ON d.nomor_wo = w.nomor
    WHERE NOT COALESCE(w.batal, FALSE) AND d.part > 0
    GROUP BY EXTRACT(YEAR FROM w.tanggal)::INT
) sub
GROUP BY tahun
ORDER BY tahun DESC;"""
    },
    {
        "question": "Tren penjualan unit dan omzet per bulan",
        "category": "penjualan_unit",
        "title": "Tren Omzet dan Volume Penjualan Unit Kendaraan Bulanan",
        "tables": ["untt_penjualan"],
        "sql": """SELECT 
    TO_CHAR(DATE_TRUNC('month', tanggal), 'YYYY-MM') AS bulan,
    COUNT(nomor) AS volume_unit,
    COALESCE(SUM(hjakhir), 0) AS total_omzet
FROM untt_penjualan
WHERE NOT COALESCE(batal, FALSE) AND NOT COALESCE(retur, FALSE)
GROUP BY DATE_TRUNC('month', tanggal)
ORDER BY DATE_TRUNC('month', tanggal) DESC
LIMIT 24;"""
    },
    {
        "question": "Unit entry dan pendapatan jasa servis bengkel per bulan",
        "category": "servis_bengkel",
        "title": "Tren Unit Entry dan Pendapatan Servis Bengkel Bulanan",
        "tables": ["srvt_wo", "srvt_faktur"],
        "sql": """SELECT 
    TO_CHAR(DATE_TRUNC('month', w.tanggal), 'YYYY-MM') AS bulan,
    COUNT(DISTINCT w.nomor) AS unit_entry,
    COALESCE(SUM(f.grandtotal), 0) AS total_pendapatan_servis
FROM srvt_wo w
LEFT JOIN srvt_faktur f
       ON f.nomor_wo = w.nomor
      AND NOT COALESCE(f.batal, FALSE)
WHERE NOT COALESCE(w.batal, FALSE)
GROUP BY DATE_TRUNC('month', w.tanggal)
ORDER BY DATE_TRUNC('month', w.tanggal) DESC
LIMIT 24;"""
    },
    {
        "question": "Top 10 sparepart dengan nilai penjualan tertinggi di bengkel",
        "category": "suku_cadang_inventori",
        "title": "Peringkat 10 Suku Cadang Terlaris Berdasarkan Nilai Nominal Pemakaian WO",
        "tables": ["srvt_wodetail", "srvt_wo"],
        "sql": """SELECT 
    d.nama_tasklist AS nama_sparepart,
    COUNT(d.nomor_wo) AS frekuensi_pemakaian,
    COALESCE(SUM(d.part), 0) AS total_nilai_penjualan
FROM srvt_wodetail d
JOIN srvt_wo w ON d.nomor_wo = w.nomor
WHERE NOT COALESCE(w.batal, FALSE) AND d.part > 0
GROUP BY d.nama_tasklist
ORDER BY total_nilai_penjualan DESC
LIMIT 10;"""
    },
    {
        "question": "Top 10 customer dengan pembelian unit terbanyak",
        "category": "pelanggan_customer",
        "title": "Peringkat 10 Pelanggan dengan Pembelian Unit Kendaraan Terbanyak (2-Hop SPK)",
        "tables": ["untt_penjualan", "untt_pesanankendaraan", "glbm_customer"],
        "sql": """SELECT 
    c.nomor AS kode_customer,
    c.nama AS nama_customer,
    c.kota,
    COUNT(p.nomor) AS total_unit_dibeli,
    COALESCE(SUM(p.hjakhir), 0) AS total_pembelian
FROM untt_penjualan p
JOIN untt_pesanankendaraan spk ON p.nomor_pesanan = spk.nomor
JOIN glbm_customer c ON spk.nomor_customer = c.nomor
WHERE NOT COALESCE(p.batal, FALSE) AND NOT COALESCE(p.retur, FALSE)
GROUP BY c.nomor, c.nama, c.kota
ORDER BY total_pembelian DESC
LIMIT 10;"""
    },
    {
        "question": "Bandingkan pembelian unit kendaraan tahun 2025 dan 2026",
        "category": "pembelian_unit",
        "title": "Perbandingan Pembelian Stok Unit Kendaraan Tahun 2025 vs 2026",
        "tables": ["untt_pembelian"],
        "sql": """SELECT 
    EXTRACT(YEAR FROM tglinvoice)::INT AS tahun_invoice,
    COUNT(nomor) AS total_unit_dibeli,
    COALESCE(SUM(hpunit), 0) AS total_nilai_pembelian
FROM untt_pembelian
WHERE EXTRACT(YEAR FROM tglinvoice) IN (2025, 2026)
GROUP BY EXTRACT(YEAR FROM tglinvoice)::INT
ORDER BY tahun_invoice ASC;"""
    },
    {
        "question": "Stok unit kendaraan per tipe mobil",
        "category": "stok_unit",
        "title": "Jumlah Ketersediaan Stok Unit Kendaraan Ready Berdasarkan Tipe Mobil",
        "tables": ["untt_datakendaraan", "untm_tipe"],
        "sql": """SELECT 
    t.kode AS kode_tipe,
    t.nama AS nama_tipe,
    COUNT(k.norangka) AS total_unit_ready
FROM untt_datakendaraan k
JOIN untm_tipe t ON k.kode_tipe = t.kode
GROUP BY t.kode, t.nama
ORDER BY total_unit_ready DESC
LIMIT 20;"""
    },
    {
        "question": "Stok sparepart bengkel yang menipis",
        "category": "suku_cadang_inventori",
        "title": "Daftar Suku Cadang Bengkel dengan Sisa Stok Fisik Kritis (<= 5 Unit)",
        "tables": ["srvt_stockparts"],
        "sql": """SELECT 
    kode_parts,
    (stockawal + masuk - keluar) AS sisa_stok,
    cogs AS harga_pokok
FROM srvt_stockparts
WHERE (stockawal + masuk - keluar) <= 5 AND (stockawal + masuk - keluar) >= 0
ORDER BY sisa_stok ASC
LIMIT 25;"""
    }
]

# KB tenant TIDAK dikelola dari sini: allowlist `tabel_diizinkan`, `catatan_kolom`,
# `glossary`, dan relasi TIDAK BOLEH ditulis oleh seed script (dulu konstanta
# `TENANT_KB_TST_01` di sini menimpa KB live dan menghapus `srvt_faktur`).
# Sumber kebenaran: admin panel PUT /admin/tenants/{branch_code}/knowledge-base
# (validasi + audit) dan promosi KB. Bootstrap tenant baru (KB masih kosong):
# `python scripts/apply_kb_tenant.py --branch <KODE> --confirm` (fail-closed).


async def seed_global_kb(conn):
    logger.info("=== 1. MENYIMPAN 8 GOLDEN TEMPLATES KE global_knowledge_base ===")
    for item in GOLDEN_TEMPLATES:
        q = item["question"]
        sql = item["sql"].strip()
        meta = json.dumps({
            "category": item["category"],
            "title": item["title"],
            "tables": item["tables"]
        })
        content = f"Question: {q}\nSQL: {sql}"

        # Periksa apakah sudah ada berdasarkan pertanyaan
        existing = await conn.fetchrow(
            "SELECT id FROM global_knowledge_base WHERE kind = 'example' AND question = $1",
            q
        )
        if existing:
            await conn.execute(
                """
                UPDATE global_knowledge_base
                SET content = $1, sql_example = $2, metadata = $3::jsonb, updated_at = CURRENT_TIMESTAMP
                WHERE id = $4
                """,
                content, sql, meta, existing["id"]
            )
            logger.info("Diperbarui: [%d] %s", existing["id"], q)
        else:
            new_id = await conn.fetchval(
                """
                INSERT INTO global_knowledge_base (kind, content, question, sql_example, metadata, created_at, updated_at)
                VALUES ('example', $1, $2, $3, $4::jsonb, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                RETURNING id
                """,
                content, q, sql, meta
            )
            logger.info("Ditambahkan: [%d] %s", new_id, q)


async def vectorize_golden_templates(conn):
    logger.info("=== 2. VEKTORISASI 8 GOLDEN TEMPLATES KE tenant_vector_kb (GLOBAL) ===")
    for item in GOLDEN_TEMPLATES:
        q = item["question"]
        sql = item["sql"].strip()
        text_to_embed = f"Question: {q}\nSQL: {sql}"
        
        vec = await hitung_embedding(text_to_embed, provider="local")
        v_id = await simpan_vektor_item(
            conn,
            branch_code="GLOBAL",
            item_type="sql_example",
            content=sql,
            embedding=vec,
            metadata={
                "question": q,
                "category": item["category"],
                "title": item["title"],
                "tables": item["tables"],
                "trained_at": time.time()
            }
        )
        logger.info("Vektor tersimpan: [%d] for question '%s'", v_id, q)


async def vectorize_thesaurus(conn):
    logger.info("=== 3. VEKTORISASI ATURAN AUTOMOTIVE THESAURUS KE tenant_vector_kb (GLOBAL) ===")
    count = await injeksi_thesaurus_ke_pgvector(conn, embedding_provider="local")
    logger.info("Total aturan thesaurus tervektorisasi: %d", count)


async def main():
    conn = await asyncpg.connect(
        host=settings.core_db_host,
        port=settings.core_db_port,
        user=settings.core_db_user,
        password=settings.core_db_password,
        database=settings.core_db_name
    )
    try:
        await seed_global_kb(conn)
        await vectorize_golden_templates(conn)
        await vectorize_thesaurus(conn)
        logger.info("=== SEMUA PROSES SEEDING & SINKRONISASI KB 3S SELESAI DENGAN SUKSES! ===")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
