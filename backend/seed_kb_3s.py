"""Script Seeding & Sinkronisasi Knowledge Base 3S (Global KB vs Tenant KB).

1. Menambahkan 8 Golden Few-Shot Dealership Templates ke global_knowledge_base.
2. Vektorisasi 8 Golden Templates ke tenant_vector_kb (branch_code = 'GLOBAL').
3. Vektorisasi seluruh aturan Automotive Domain Thesaurus ke tenant_vector_kb.
4. Memperbarui knowledge_base JSONB pada tabel tenants untuk TST_01 (Allowlist 12 tabel, catatan kolom, relasi, glossary).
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

# Reviewed templates share the same source as the KB correction package.
from app.services.kb_query_examples import (EXAMPLE_CORRECTIONS, MONTHLY_SALES,
    PARTS_RANKING, CUSTOMER_UNITS, PURCHASE_COMPARISON, current_stock)
from app.services.kb_corrections import review_metadata, correct_tenant_kb

ANNUAL_OPERATIONAL = """SELECT EXTRACT(YEAR FROM tanggal)::int AS tahun,'Penjualan unit valid' AS metrik,
COUNT(*) AS jumlah,SUM(hjakhir) AS nilai_tercatat FROM untt_penjualan
WHERE NOT COALESCE(batal,false) AND NOT COALESCE(retur,false) GROUP BY EXTRACT(YEAR FROM tanggal)::int
UNION ALL SELECT EXTRACT(YEAR FROM tanggal)::int,'Faktur servis',COUNT(*),SUM(grandtotal)
FROM srvt_faktur WHERE NOT COALESCE(batal,false) GROUP BY EXTRACT(YEAR FROM tanggal)::int
UNION ALL SELECT EXTRACT(YEAR FROM tanggal)::int,'Kunjungan WO',COUNT(*),NULL::numeric
FROM srvt_wo WHERE NOT COALESCE(batal,false) GROUP BY EXTRACT(YEAR FROM tanggal)::int
ORDER BY tahun,metrik"""

MONTHLY_VISITS_JASA = """WITH wo AS(SELECT DATE_TRUNC('month',tanggal) AS bulan,COUNT(*) AS kunjungan
FROM srvt_wo WHERE NOT COALESCE(batal,false) GROUP BY DATE_TRUNC('month',tanggal)),
f AS(SELECT DATE_TRUNC('month',tanggal) AS bulan,COUNT(*) AS faktur,SUM(total_jasa) AS jasa
FROM srvt_faktur WHERE NOT COALESCE(batal,false) GROUP BY DATE_TRUNC('month',tanggal))
SELECT COALESCE(wo.bulan,f.bulan) AS bulan,wo.kunjungan,f.faktur,f.jasa
FROM wo FULL JOIN f ON wo.bulan=f.bulan ORDER BY bulan"""

GOLDEN_TEMPLATES = [
    {'question':'Bandingkan metrik penjualan unit, faktur servis dan kunjungan WO per tahun',
     'category':'komparasi_performa_tahunan','title':'Metrik tahunan dengan sumber tanggal masing-masing',
     'tables':['untt_penjualan','srvt_faktur','srvt_wo'],'sql':ANNUAL_OPERATIONAL},
    {'question':'Tren penjualan unit dan omzet per bulan','category':'penjualan_unit',
     'title':'Penjualan valid bulanan','tables':['untt_penjualan'],'sql':MONTHLY_SALES},
    {'question':'Unit entry dan pendapatan jasa servis bengkel per bulan','category':'servis_bengkel',
     'title':'Kunjungan WO dan komponen jasa faktur, tanggal sumber independen',
     'tables':['srvt_wo','srvt_faktur'],'sql':MONTHLY_VISITS_JASA},
    {'question':EXAMPLE_CORRECTIONS[9634]['question'],'category':'suku_cadang_inventori',
     'title':'Ranking identitas parts menurut DPP faktur','tables':['srvt_faktur','srvt_fakturdetail','srvm_parts'],'sql':PARTS_RANKING},
    {'question':'Top 10 customer dengan pembelian unit terbanyak','category':'pelanggan_customer',
     'title':'Ranking jumlah unit per identitas pelanggan','tables':['untt_penjualan','untt_pesanankendaraan','glbm_customer'],'sql':CUSTOMER_UNITS},
    {'question':'Bandingkan pembelian unit kendaraan tahun 2025 dan 2026','category':'pembelian_unit',
     'title':'Pembelian valid menurut tahun invoice','tables':['untt_pembelian'],'sql':PURCHASE_COMPARISON},
    {'question':EXAMPLE_CORRECTIONS[9637]['question'],'category':'stok_unit',
     'title':'Stok fisik pada periode terakhir tersedia, bukan ready availability',
     'tables':['untt_stockfisikkendaraan'],'sql':EXAMPLE_CORRECTIONS[9637]['sql']},
    {'question':EXAMPLE_CORRECTIONS[9638]['question'],'category':'suku_cadang_inventori',
     'title':'Snapshot parts <=5 termasuk anomali negatif','tables':['srvt_stockparts'],'sql':EXAMPLE_CORRECTIONS[9638]['sql']},
]

# Definisi Tenant KB Terstruktur untuk TST_01
TENANT_KB_TST_01 = {
    "tabel_diizinkan": [
        "untt_penjualan",
        "untt_pembelian",
        "untt_pesanankendaraan",
        "untt_datakendaraan",
        "untm_tipe",
        "untm_model",
        "srvt_wo",
        "srvt_wodetail",
        "srvt_stockparts",
        "glbm_customer",
        "glbm_cabang",
        "vw_untt_penjualan"
    ],
    "tabel_dilarang": [],
    "kolom_dikecualikan": [],
    "catatan_kolom": {
        "untt_penjualan.nomor": "Nomor faktur penjualan kendaraan",
        "untt_penjualan.tanggal": "timestamp tanggal transaksi penjualan",
        "untt_penjualan.nomor_pesanan": "Nomor pesanan kendaraan / SPK yang mendasari transaksi penjualan",
        "untt_penjualan.batal": "boolean, filter penjualan sah: batal = false",
        "untt_penjualan.retur": "boolean, filter penjualan sah: retur = false",
        "untt_penjualan.hjakhir": "Total omzet / harga jual akhir kendaraan",
        "untt_penjualan.diskon": "Nilai potongan diskon penjualan unit",
        "untt_pembelian.nomor": "Nomor faktur pembelian unit kendaraan",
        "untt_pembelian.hpdpp": "Harga beli kendaraan sebelum pajak / DPP (Dasar Pengenaan Pajak)",
        "untt_pembelian.hpppn": "Nilai PPN pembelian unit kendaraan",
        "untt_pembelian.hpunit": "Nilai pembelian unit tersimpan, tidak selalu tepat sama dengan hpdpp+hpppn",
        "untt_pembelian.tanggal": "Tanggal pembelian unit kendaraan (tipe timestamp)",
        "untt_pembelian.tglinvoice": "Tanggal invoice/transaksi pembelian kendaraan (tipe timestamp, kolom utama untuk filter waktu pembelian/transaksi)",
        "untt_pesanankendaraan.nomor": "Nomor SPK / Surat Pesanan Kendaraan",
        "untt_pesanankendaraan.nomor_customer": "Nomor referensi customer yang memesan unit kendaraan",
        "untt_pesanankendaraan.batal": "boolean, filter SPK sah: batal = false",
        "untt_datakendaraan.norangka": "Nomor rangka kendaraan / VIN",
        "untt_datakendaraan.kode_tipe": "Kode tipe kendaraan (FK ke untm_tipe.kode)",
        "untt_datakendaraan.thnpembuatan": "Tahun perakitan/pembuatan unit kendaraan (tipe varchar string tahun seperti '2025'/'2026', BUKAN tanggal transaksi)",
        "untm_tipe.kode": "kode tipe kendaraan (misal: 3K6A)",
        "untm_tipe.nama": "nama lengkap tipe kendaraan (misal: WR-V 1.5 E MT)",
        "untm_tipe.aktif": "boolean, tipe aktif jika aktif = true",
        "untm_model.kode": "kode model kendaraan",
        "untm_model.nama": "nama model kendaraan (misal: BR-V, HR-V, CR-V, BRIO)",
        "srvt_wo.nomor": "Nomor Work Order (PKB) servis bengkel",
        "srvt_wo.tanggal": "timestamp tanggal masuk kendaraan / buka WO servis",
        "srvt_wo.nomor_customer": "Nomor referensi customer yang servis kendaraan (FK ke glbm_customer.nomor)",
        "srvt_wo.nopolisi": "Nomor polisi kendaraan yang diservis",
        "srvt_wo.norangka": "Nomor rangka kendaraan yang diservis (FK ke untt_datakendaraan.norangka)",
        "srvt_wo.totalestimasibiaya": "Estimasi biaya WO, bukan nilai faktur atau pendapatan terealisasi",
        "srvt_wo.batal": "boolean, filter work order bengkel yang valid: batal = false",
        "srvt_wodetail.nomor_wo": "Nomor WO referensi ke srvt_wo.nomor",
        "srvt_wodetail.nama_tasklist": "Nama pekerjaan/keluhan dan klasifikasi paket kilometer, bukan identitas pasti produk parts",
        "srvt_wodetail.jasa": "Nilai moneter ongkos jasa servis bengkel (SUM(jasa) WHERE jasa > 0)",
        "srvt_wodetail.part": "Nilai moneter pemakaian suku cadang bengkel (SUM(part) WHERE part > 0)",
        "srvt_wodetail.bahan": "Nilai moneter pemakaian bahan (oli, cat, grease) di bengkel",
        "srvt_stockparts.kode_parts": "Kode unik suku cadang di gudang bengkel",
        "srvt_stockparts.stockawal": "Jumlah stok awal suku cadang periode berjalan",
        "srvt_stockparts.masuk": "Jumlah penerimaan/masuk suku cadang ke gudang",
        "srvt_stockparts.keluar": "Jumlah pengeluaran/terjual suku cadang dari gudang",
        "srvt_stockparts.cogs": "Harga pokok penjualan (HPP) / cost of goods sold per unit sparepart",
        "glbm_customer.nomor": "Nomor ID customer unik",
        "glbm_customer.nama": "Nama lengkap customer / perusahaan",
        "glbm_customer.kota": "Kota domisili customer",
        "glbm_cabang.kode": "Kode cabang dealer",
        "glbm_cabang.nama": "Nama cabang dealer",
        "vw_untt_penjualan.nomor": "Nomor faktur / penjualan unit kendaraan",
        "vw_untt_penjualan.namacustomer": "Nama customer pembeli unit kendaraan"
    },
    "relasi_tabel": [
        {
            "tabel": "untt_penjualan",
            "kolom": "nomor_pesanan",
            "merujuk_tabel": "untt_pesanankendaraan",
            "merujuk_kolom": "nomor"
        },
        {
            "tabel": "untt_pesanankendaraan",
            "kolom": "nomor_customer",
            "merujuk_tabel": "glbm_customer",
            "merujuk_kolom": "nomor"
        },
        {
            "tabel": "untt_penjualan",
            "kolom": "norangka",
            "merujuk_tabel": "untt_datakendaraan",
            "merujuk_kolom": "norangka"
        },
        {
            "tabel": "untt_pembelian",
            "kolom": "norangka",
            "merujuk_tabel": "untt_datakendaraan",
            "merujuk_kolom": "norangka"
        },
        {
            "tabel": "untt_datakendaraan",
            "kolom": "kode_tipe",
            "merujuk_tabel": "untm_tipe",
            "merujuk_kolom": "kode"
        },
        {
            "tabel": "untm_tipe",
            "kolom": "kode_model",
            "merujuk_tabel": "untm_model",
            "merujuk_kolom": "kode"
        },
        {
            "tabel": "srvt_wo",
            "kolom": "nomor_customer",
            "merujuk_tabel": "glbm_customer",
            "merujuk_kolom": "nomor"
        },
        {
            "tabel": "srvt_wo",
            "kolom": "norangka",
            "merujuk_tabel": "untt_datakendaraan",
            "merujuk_kolom": "norangka"
        },
        {
            "tabel": "srvt_wodetail",
            "kolom": "nomor_wo",
            "merujuk_tabel": "srvt_wo",
            "merujuk_kolom": "nomor"
        },
        {
            "tabel": "untt_penjualan",
            "kolom": "kode_cabang",
            "merujuk_tabel": "glbm_cabang",
            "merujuk_kolom": "kode"
        },
        {
            "tabel": "srvt_wo",
            "kolom": "kode_cabang",
            "merujuk_tabel": "glbm_cabang",
            "merujuk_kolom": "kode"
        }
    ],
    "glossary": [
        {
            "istilah": "performa divisi",
            "arti": "Performa operasional gabungan: Penjualan Unit (untt_penjualan), Servis Bengkel (srvt_wo), dan Suku Cadang Bengkel (srvt_wodetail.part > 0)"
        },
        {
            "istilah": "unit entry",
            "arti": "Jumlah kunjungan servis / unit mobil masuk bengkel: COUNT(srvt_wo.nomor) WHERE batal = false"
        },
        {
            "istilah": "omzet jasa servis",
            "arti": "Nilai total faktur servis memakai srvt_faktur.grandtotal. Komponen pendapatan jasa memakai total_jasa. Keduanya memakai tanggal/status faktur, berbeda dari estimasi atau detail WO. Klarifikasi ukuran bila konteks belum menentukan pilihan."
        },
        {
            "istilah": "penjualan sparepart bengkel",
            "arti": "Total penjualan sparepart pada pekerjaan bengkel: SUM(srvt_wodetail.part) WHERE part > 0"
        },
        {
            "istilah": "sisa stok sparepart",
            "arti": "Sisa fisik sparepart di gudang: (stockawal + masuk - keluar) dari srvt_stockparts"
        },
        {
            "istilah": "harga total pembelian",
            "arti": "untt_pembelian.hpunit (nilai total DPP + PPN)"
        },
        {
            "istilah": "harga beli sebelum pajak",
            "arti": "untt_pembelian.hpdpp"
        },
        {
            "istilah": "customer penjualan",
            "arti": "Data customer pembeli unit terhubung melalui untt_penjualan.nomor_pesanan -> untt_pesanankendaraan.nomor, lalu untt_pesanankendaraan.nomor_customer -> glbm_customer.nomor, atau view vw_untt_penjualan.namacustomer"
        }
    ],
    "nilai_map": {},
    "contoh_tanya": [
        "Bandingkan performa tiap divisi dalam tiap tahunnya",
        "Tren penjualan unit dan omzet per bulan",
        "Unit entry dan pendapatan jasa servis bengkel per bulan",
        "Top 10 sparepart dengan nilai penjualan tertinggi di bengkel",
        "Top 10 customer dengan pembelian unit terbanyak",
        "Bandingkan pembelian unit kendaraan tahun 2025 dan 2026",
        "Stok unit kendaraan per tipe mobil",
        "Stok sparepart bengkel yang menipis"
    ]
}


async def seed_global_kb(conn):
    # Name retained for callers, but physical SQL belongs only to TST_01.
    from app.services.knowledge_base import parse_stored_kb
    from app.services.kb_scope import SCOPE_VERSION
    from hashlib import sha256
    row=await conn.fetchrow('SELECT knowledge_base FROM tenants WHERE branch_code=$1','TST_01')
    if not row:return
    kb=parse_stored_kb(row['knowledge_base'])
    items={item['id']:item for item in kb.get('knowledge_items',[])}
    for item in GOLDEN_TEMPLATES:
        q = item["question"]
        sql = item["sql"].strip()
        meta = json.dumps({
            **review_metadata('query_example'),
            "category": item["category"],
            "title": item["title"],
            "tables": item["tables"]
        })
        content = f"Question: {q}\nSQL: {sql}"

        key='seed:'+sha256(q.encode()).hexdigest()[:16]
        items[key]={'id':key,'kind':'example','content':content,'question':q,'sql_example':sql,
                    'metadata':{**json.loads(meta),'kb_scope':'tenant','branch_code':'TST_01','scope_version':SCOPE_VERSION}}
    kb['knowledge_items']=list(items.values())
    await conn.execute('UPDATE tenants SET knowledge_base=$1::jsonb,updated_at=CURRENT_TIMESTAMP WHERE branch_code=$2',json.dumps(kb),'TST_01')


async def vectorize_golden_templates(conn):
    logger.info("=== 2. VEKTORISASI 8 GOLDEN TEMPLATES KE tenant_vector_kb (GLOBAL) ===")
    for item in GOLDEN_TEMPLATES:
        q = item["question"]
        sql = item["sql"].strip()
        text_to_embed = f"Question: {q}\nSQL: {sql}"
        
        vec = await hitung_embedding(text_to_embed, provider="local")
        v_id = await simpan_vektor_item(
            conn,
            branch_code="TST_01",
            item_type="sql_example",
            content=sql,
            embedding=vec,
            metadata={
                **review_metadata('query_example'),
                "question": q,
                "category": item["category"],
                "title": item["title"],
                "tables": item["tables"],
                "trained_at": time.time()
                ,"kb_scope":"tenant","branch_code":"TST_01"
            }
        )
        logger.info("Vektor tersimpan: [%d] for question '%s'", v_id, q)


async def vectorize_thesaurus(conn):
    logger.info("=== 3. VEKTORISASI ATURAN AUTOMOTIVE THESAURUS KE tenant_vector_kb (GLOBAL) ===")
    count = await injeksi_thesaurus_ke_pgvector(conn, embedding_provider="local")
    logger.info("Total aturan thesaurus tervektorisasi: %d", count)


async def update_tenant_kb_tst01(conn):
    logger.info("=== 4. MEMPERBARUI TENANT KB UNTUK TST_01 PADA TABEL tenants ===")
    row = await conn.fetchrow('SELECT knowledge_base,schema_config_json FROM tenants WHERE branch_code=$1','TST_01')
    if not row: return
    old = json.loads(row['knowledge_base']) if isinstance(row['knowledge_base'], str) else row['knowledge_base']
    schema = json.loads(row['schema_config_json']) if isinstance(row['schema_config_json'], str) else row['schema_config_json']
    # Preserve existing access policies and custom definitions. A seed must not
    # reset a working tenant to the original 12-table prototype.
    if old:
        logger.info('Existing KB retained; use reviewed maintenance to correct specific entries')
        return
    kb_json = json.dumps(correct_tenant_kb(TENANT_KB_TST_01, schema or {}))
    await conn.execute(
        """
        UPDATE tenants
        SET knowledge_base = $1::jsonb, updated_at = CURRENT_TIMESTAMP
        WHERE branch_code = $2
        """,
        kb_json, 'TST_01'
    )
    logger.info("Berhasil memperbarui tenant KB TST_01 (Allowlist 12 tabel, catatan kolom, relasi, glossary)")


async def main():
    conn = await asyncpg.connect(
        host=settings.core_db_host,
        port=settings.core_db_port,
        user=settings.core_db_user,
        password=settings.core_db_password,
        database=settings.core_db_name
    )
    try:
        await update_tenant_kb_tst01(conn)
        await seed_global_kb(conn)
        await vectorize_golden_templates(conn)
        await vectorize_thesaurus(conn)
        logger.info("=== SEMUA PROSES SEEDING & SINKRONISASI KB 3S SELESAI DENGAN SUKSES! ===")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
