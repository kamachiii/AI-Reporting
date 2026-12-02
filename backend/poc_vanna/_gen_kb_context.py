"""M6 - Generator `kb_context.py`: ekstraksi KB lengkap dari mesin custom.

Mengapa generator, bukan file tulis-tangan
------------------------------------------
Aturan domain diambil LANGSUNG dari `app/services/automotive_thesaurus.py`
(diimpor, bukan disalin) supaya tidak ada aturan yang hilang atau salah ketik.
Skema tabel & contoh SQL diambil dari tabel core `global_knowledge_base`
(2.447 item) dengan ID eksplisit. Fakta angka diverifikasi ke DB clone.

Hasilnya ditulis sebagai `kb_context.py` yang **mandiri** (tanpa dependensi
`app` maupun `asyncpg`) supaya bisa diimpor dari skrip POC mandiri.

Jalankan (dari folder backend/):
    .venv\\Scripts\\python.exe poc_vanna\\_gen_kb_context.py

Batasan: script hanya MEMBACA mesin custom + core DB. Tidak mengubah apa pun.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = Path(__file__).resolve().parents[1]
KELUARAN = Path(__file__).resolve().parents[1] / "app" / "services" / "agen" / "kb_context.py"

sys.path.insert(0, str(BACKEND))

from app.services.automotive_thesaurus import (  # noqa: E402
    AUTOMOTIVE_DOMAIN_RULES,
)
from app.services.kb_corrections import GLOBAL_TEXT_CORRECTIONS, EVIDENCE_SOURCE  # noqa: E402

# ---------------------------------------------------------------------------
# ID item `global_knowledge_base` yang dipakai (dipilih manual: relevan untuk
# domain operasional dealer 3S: unit, servis, sparepart, customer).
# ---------------------------------------------------------------------------
KB_SKEMA_ID = {
    1596: "untt_penjualan",
    1291: "srvt_wo",
    1040: "srvt_faktur",
    1045: "srvt_fakturdetail",
    922: "srvm_mechanic",
    1297: "srvt_wodetail",
    1432: "untm_salesman",
    1480: "untt_datakendaraan",
    1435: "untm_tipe",
    178: "glbm_customer",
    1605: "untt_pesanankendaraan",
    1260: "srvt_stockparts",
    942: "srvm_parts",
    176: "glbm_cabang",
    1567: "untt_pembelian",
    7222: "untt_pembelian (kolom kunci)",
    7223: "untt_penjualan (kolom kunci)",
}

KB_SKEMA_KATA_KUNCI = {
    "srvt_fakturdetail": ["servis", "mekanik", "teknisi", "mechanic", "technician"],
    "srvm_mechanic": ["mekanik", "teknisi", "mechanic", "technician"],
}

# Item KB global berupa "aturan/glosarium" (kind='text', bukan daftar kolom).
KB_ATURAN_GLOBAL_ID = [
    2404, 2405, 2406,
    9643, 9644, 9645, 9646, 9648, 9649, 9650, 9651, 9654, 9655, 9656, 9657,
    9664, 16895,
]

# Contoh SQL tervalidasi (kind='example') yang relevan domain operasional.
KB_CONTOH_ID = [
    2, 4, 5, 6, 7,
    9631, 9632, 9633, 9634, 9635, 9636, 9637, 9638, 9641, 9642,
    9658, 9659, 9660, 9661, 9662, 9663, 9665, 9666, 9667, 16897,
]


def muat_env() -> None:
    from dotenv import load_dotenv

    env_poc = ROOT / ".env.poc"
    env_core = BACKEND / ".env"
    if env_poc.exists():
        load_dotenv(env_poc, override=True)
    if env_core.exists():
        load_dotenv(env_core, override=False)


async def ambil_kb_global() -> dict[int, dict]:
    import asyncpg

    if os.getenv('CORE_DB_HOST') not in {'localhost', '127.0.0.1'} or int(os.getenv('CORE_DB_PORT','5433')) != 5433:
        raise RuntimeError('KB generator restricted to local core port 5433')

    conn = await asyncpg.connect(
        host=os.getenv("CORE_DB_HOST"),
        port=int(os.getenv("CORE_DB_PORT", "5433")),
        user=os.getenv("CORE_DB_USER"),
        password=os.getenv("CORE_DB_PASSWORD"),
        database=os.getenv("CORE_DB_NAME"),
    )
    try:
        ids_wajib = set(KB_SKEMA_ID) | set(KB_ATURAN_GLOBAL_ID)
        ids = sorted(ids_wajib | set(KB_CONTOH_ID))
        rows = await conn.fetch(
            "SELECT id, kind, content, question, sql_example, metadata "
            "FROM global_knowledge_base WHERE id = ANY($1::int[]) OR metadata->>'kb_scope'=$2",
            ids,
            'global',
        )
        hasil = {r["id"]: dict(r) for r in rows}
        tenant=await conn.fetchrow('SELECT knowledge_base FROM tenants WHERE branch_code=$1','TST_01')
        raw=(tenant['knowledge_base'] or {}) if tenant else {}
        if isinstance(raw,str):raw=json.loads(raw)
        for item in raw.get('knowledge_items',[]):
            meta=item.get('metadata') or {}
            if meta.get('branch_code')!='TST_01':continue
            source_ids=meta.get('source_global_ids') or [meta.get('source_global_id')]
            for source_id in source_ids:
                if source_id in ids:
                    hasil[source_id]={**item,'id':source_id}
        hilang_wajib = sorted(i for i in ids_wajib if i not in hasil)
        if hilang_wajib:
            raise SystemExit(
                f"[FATAL] id skema/aturan wajib tidak ditemukan: {hilang_wajib}"
            )
        contoh_hilang = sorted(i for i in set(KB_CONTOH_ID) if i not in hasil)
        if contoh_hilang:
            print(
                "[WARN] Contoh SQL opsional yang sudah tidak ada dilewati: "
                f"{contoh_hilang}"
            )
        return hasil
    finally:
        await conn.close()


# ---------------------------------------------------------------------------
# Kurasi manual: glosarium, relasi, larangan. Semua disertai `sumber`.
# ---------------------------------------------------------------------------
def buat_glosarium() -> list[dict]:
    G = [
        ("GL-01", "omzet / penjualan / revenue unit",
         "Omzet penjualan unit = SUM(untt_penjualan.hjakhir) dengan filter NOT COALESCE(batal, false). "
         "Kolom `retur` TIDAK dipakai pada konvensi dashboard unit (menunggu konfirmasi akuntansi). "
         "Kolom mata uang lain yang sering tertukar: hjunit (harga jual unit saja), hjdpp (DPP), "
         "hjppn (PPN), diskon (potongan). 'Total penjualan' pada dashboard unit = hjakhir.",
         ["omzet", "penjualan", "revenue", "total penjualan", "pendapatan", "hjakhir", "sales"],
         ["untt_penjualan"], "global_knowledge_base:9643 + 1596", 3),
        ("GL-02", "jumlah unit terjual",
         "Jumlah unit kendaraan terjual = COUNT(untt_penjualan.nomor) dengan filter NOT COALESCE(batal, false) "
         "pada rentang untt_penjualan.tanggal. 1 baris untt_penjualan = 1 unit (1 nomor rangka).",
         ["unit", "terjual", "jumlah unit", "volume", "berapa unit"],
         ["untt_penjualan"], "automotive_thesaurus:penjualan_unit", 3),
        ("GL-03", "omzet / revenue servis bengkel",
         "Omzet servis bengkel = SUM(srvt_faktur.grandtotal) dengan filter NOT COALESCE(srvt_faktur.batal, false). "
         "JANGAN memakai srvt_wo.totalestimasibiaya: kolom itu bernilai 0 di seluruh baris database ini.",
         ["servis", "omzet servis", "bengkel", "service", "revenue servis", "grandtotal", "aftersales"],
         ["srvt_faktur", "srvt_wo"], "global_knowledge_base:9648", 3),
        ("GL-04", "unit entry / kunjungan servis",
         "Unit entry (jumlah kendaraan masuk servis) = COUNT(srvt_wo.nomor) dengan filter "
         "NOT COALESCE(batal, false). Bila dihitung lewat srvt_wodetail, WAJIB COUNT(DISTINCT srvt_wo.nomor) "
         "supaya pengerjaan multi-tasklist tidak menduplikasi jumlah PKB.",
         ["unit entry", "kunjungan", "masuk servis", "pkb", "jumlah servis"],
         ["srvt_wo", "srvt_wodetail"], "global_knowledge_base:9650 + thesaurus:servis_bengkel", 3),
        ("GL-05", "salesman",
         "Nama salesman ada di untm_salesman.nama (kolom kode = untm_salesman.kode). "
         "Di untt_penjualan kolomnya bernama `kode_salesman` — kolom bernama `salesman` TIDAK ADA. "
         "Untuk peringkat salesman: JOIN untt_penjualan p ON p.kode_salesman = untm_salesman.kode, "
         "GROUP BY untm_salesman.nama, agregat SUM(p.hjakhir).",
         ["salesman", "sales", "wiraniaga", "peringkat salesman", "top sales", "kode_salesman"],
         ["untt_penjualan", "untm_salesman"], "global_knowledge_base:1432 + thesaurus:penjualan_unit", 3),
        ("GL-06", "SPK (Surat Pemesanan Kendaraan)",
         "SPK = tabel untt_pesanankendaraan. Taking SPK = COUNT(untt_pesanankendaraan.nomor). "
         "SPK sah: NOT COALESCE(batal, false). SPK batal: batal = true. "
         "SPK outstanding: NOT COALESCE(batal,false) AND COALESCE(jumlahpenjualan, 0) = 0. "
         "SPK jadi penjualan bila untt_penjualan.nomor_pesanan terisi.",
         ["spk", "surat pesanan", "taking spk", "outstanding", "booking", "pemesanan"],
         ["untt_pesanankendaraan", "untt_penjualan"], "global_knowledge_base:9644/9645 + thesaurus:spk_dan_pemesanan", 3),
        ("GL-07", "PKB / WO (Work Order / Perintah Kerja)",
         "PKB dan WO menunjuk hal yang sama: tabel srvt_wo (header) + srvt_wodetail (baris pekerjaan). "
         "Rincian biaya ada di srvt_wodetail: kolom jasa, part, bahan, nama_tasklist (nama pekerjaan/part).",
         ["pkb", "wo", "work order", "perintah kerja", "bengkel"],
         ["srvt_wo", "srvt_wodetail"], "automotive_thesaurus:servis_bengkel", 2),
        ("GL-08", "VIN / nomor rangka",
         "VIN = nomor rangka = kolom `norangka` (bukan `vin`, bukan `nomor_rangka`). "
         "Ada di untt_penjualan.norangka, untt_datakendaraan.norangka, untt_pembelian.norangka, srvt_wo.norangka.",
         ["vin", "nomor rangka", "norangka", "rangka"],
         ["untt_penjualan", "untt_datakendaraan"], "global_knowledge_base:1596/1480", 2),
        ("GL-09", "SA / Service Advisor",
         "Penanggung jawab WO (Service Advisor) adalah kolom srvt_wo.penerima — "
         "BUKAN namapic, BUKAN nama_foreman, BUKAN kode_mechanic. Produktivitas SA = GROUP BY srvt_wo.penerima.",
         ["sa", "service advisor", "penerima", "advisor"],
         ["srvt_wo"], "global_knowledge_base:9664", 2),
        ("GL-10", "GR (General Repair) vs BP (Body & Paint)",
         "Pemisahan GR vs BP BELUM ada mapping resmi: kolom srvt_wo.jenisservice (1/2/3) DILARANG ditebak artinya "
         "dan kolom srvt_wo.bodypaint tidak dapat diandalkan. Bila ditanya komparasi GR vs BP, "
         "nyatakan keterbatasan ini alih-alih mengarang pemetaan.",
         ["gr", "bp", "general repair", "body paint", "body repair", "komparasi servis"],
         ["srvt_wo"], "global_knowledge_base:9657", 2),
        ("GL-11", "HPP / harga pokok unit",
         "Harga Pokok Penjualan unit kendaraan ada di untt_pembelian.hpunit (bukan di untt_penjualan). "
         "JOIN lewat nomor rangka: untt_penjualan p JOIN untt_pembelian b ON p.norangka = b.norangka. "
         "Laba kotor unit = SUM(p.hjakhir - b.hpunit).",
         ["hpp", "harga pokok", "hpunit", "laba", "margin", "profit", "harga beli"],
         ["untt_penjualan", "untt_pembelian"], "global_knowledge_base:7222 + thesaurus:ar_ap_aging_keuangan", 2),
        ("GL-12", "laba kotor unit (rumus resmi)",
         "Rumus resmi aplikasi (view vw_detailprofit): laba per unit = hjdpp - hjaccessories - hpdpp, "
         "hjdpp & hjaccessories dari untt_penjualan, hpdpp dari untt_datakendaraan (JOIN norangka), "
         "filter batal = false. Di data demo hasilnya bisa negatif (ciri data demo, bukan salah rumus).",
         ["laba", "profit", "margin", "laba kotor"],
         ["untt_penjualan", "untt_datakendaraan"], "global_knowledge_base:9656", 1),
        ("GL-13", "AR / AP (piutang & hutang)",
         "AR (piutang) = tabel untt_piutang (termasuk AR Leasing ke institusi pembiayaan). "
         "AP (hutang) = tabel untt_hutang atau untt_pembelian. "
         "Umur piutang per bucket: kolom belumjt / jtsampai30 / jtsampai60 / jtsampai90 / jtlebih90.",
         ["ar", "piutang", "ap", "hutang", "aging", "leasing", "jatuh tempo"],
         ["untt_piutang", "untt_hutang"], "global_knowledge_base:9662 + thesaurus:ar_ap_aging_keuangan", 1),
        ("GL-14", "cabang / branch",
         "Filter cabang memakai kolom `kode_cabang` di tabel transaksi. Daftar kode valid HANYA dari master "
         "glbm_cabang (kolom kode, nama) — dilarang mengarang kode cabang. "
         "Multi-cabang: kode_cabang = ANY(ARRAY['210','211']).",
         ["cabang", "branch", "kode cabang", "dealer"],
         ["glbm_cabang"], "global_knowledge_base:9654 + 2405", 2),
        ("GL-15", "sisa stok sparepart",
         "Sisa stok fisik sparepart = stockawal + masuk - keluar dari srvt_stockparts "
         "(BUKAN kolom saldoakhir). 'Stok menipis' = ORDER BY sisa ASC. "
         "Nama part: JOIN srvt_stockparts.kode_parts = srvm_parts.kode, nama di srvm_parts.nama.",
         ["stok", "stock", "sparepart", "suku cadang", "part", "inventori", "gudang"],
         ["srvt_stockparts", "srvm_parts"], "global_knowledge_base:9651 + thesaurus:suku_cadang_inventori", 2),
        ("GL-16", "batal & retur (integritas transaksi)",
         "untt_penjualan punya DUA kolom boolean: batal dan retur. Transaksi sah unit = "
         "NOT COALESCE(batal,false) AND NOT COALESCE(retur,false). "
         "srvt_wo / srvt_faktur / untt_pesanankendaraan hanya punya `batal` (tidak ada retur). "
         "Di DB clone ini retur = true hanya pada 3 baris sehingga filternya tidak material, "
         "namun tetap ditulis demi keseragaman dengan mesin custom.",
         ["batal", "retur", "dibatalkan", "sah", "valid"],
         ["untt_penjualan", "srvt_wo", "srvt_faktur"], "automotive_thesaurus (semua kategori) + verifikasi clone", 3),
        ("GL-17", "tunai vs kredit / leasing",
         "Jenis pembayaran SPK = untt_pesanankendaraan.jenispenjualan: 0 = tunai, 1 = kredit. "
         "DILARANG menebak tunai dari kode_bank kosong. Komposisi leasing: GROUP BY NULLIF(kode_bank,'').",
         ["tunai", "cash", "kredit", "leasing", "jenispenjualan"],
         ["untt_pesanankendaraan"], "global_knowledge_base:9646 + 9661", 1),
        ("GL-18", "revenue dealer gabungan (3 lini)",
         "Bila ditanya 'total revenue dealer' tanpa qualifier lini: sajikan SELALU tabel 3 baris per lini "
         "plus total, dan sebutkan scope tiap baris. Unit = SUM(hjakhir) untt_penjualan non-batal; "
         "Servis = SUM(grandtotal) srvt_faktur non-batal; Parts = SUM(part) srvt_wodetail via WO non-batal.",
         ["total revenue", "revenue dealer", "pendapatan dealer", "omzet total"],
         ["untt_penjualan", "srvt_faktur", "srvt_wodetail"], "global_knowledge_base:16895", 1),
        ("GL-19", "rata-rata per faktur servis",
         "Rata-rata per faktur servis non-batal = SUM(kolom)/COUNT(faktur) dari srvt_faktur: "
         "jasa = total_jasa, parts = total_parts, bahan = total_bahan, revenue = grandtotal.",
         ["rata-rata", "average", "per faktur", "per wo"],
         ["srvt_faktur"], "global_knowledge_base:9655", 1),
        ("GL-20", "laba kotor bengkel (proxy)",
         "Laba kotor bengkel (PROXY, bukan laba akuntansi) = SUM(grandtotal) - SUM(discount) "
         "dari srvt_faktur non-batal.",
         ["laba bengkel", "laba kotor servis", "margin bengkel"],
         ["srvt_faktur"], "global_knowledge_base:9649", 1),
    ]
    corrected_sources = {'GL-01': 9643, 'GL-03': 9648, 'GL-06': 9644,
                         'GL-10': 9657, 'GL-11': 9656, 'GL-12': 9656,
                         'GL-15': 9651, 'GL-17': 9646, 'GL-18': 16895,
                         'GL-20': 9649}
    corrected_titles = {'GL-11': 'Harga pembelian dan sumber biaya unit',
                        'GL-12': 'Laba unit menurut sumber laporan',
                        'GL-20': 'Laba bengkel dan kebutuhan sumber biaya'}
    G = [(g[0], corrected_titles.get(g[0], g[1]),
          GLOBAL_TEXT_CORRECTIONS[corrected_sources[g[0]]][1] if g[0] in corrected_sources else g[2],
          g[3], g[4], EVIDENCE_SOURCE if g[0] in corrected_sources else g[5], g[6])
         for g in G]
    G = [(g[0],g[1],
          'Transaksi valid memakai flag yang tersedia pada skema cabang: non-batal dan non-retur bila ada. '
          'Inklusi status lain yang eksplisit tetap diikuti. Kebetulan retur tidak memengaruhi snapshot clone '
          'tidak membuktikan tidak material untuk periode/tenant lain; neto memakai kebijakan ledger yang terkonfirmasi.',
          *g[3:]) if g[0]=='GL-16' else g for g in G]
    return [
        {
            "id": g[0], "jenis": "glosarium", "judul": g[1], "isi": g[2],
            "kata_kunci": g[3], "tabel": g[4], "sumber": g[5].replace('global_knowledge_base:', 'tenant_knowledge_base:TST_01:'), "prioritas": g[6],
            # Hanya aturan lintas-domain yang benar-benar universal dipaksa masuk.
            # Definisi omzet unit/servis tetap diambil saat domainnya cocok.
            "selalu": g[0] == "GL-16",
        }
        for g in G
    ]


def buat_relasi() -> list[dict]:
    R = [
        ("REL-01", "Penjualan -> SPK -> Customer (2-hop)",
         "untt_penjualan.nomor_pesanan = untt_pesanankendaraan.nomor; "
         "untt_pesanankendaraan.nomor_customer = glbm_customer.nomor. "
         "untt_penjualan TIDAK punya kolom kode_customer — wajib 2-hop untuk atribusi customer.",
         ["customer", "pelanggan", "top customer", "2-hop"], ["untt_penjualan", "untt_pesanankendaraan", "glbm_customer"], 3),
        ("REL-02", "Penjualan -> Salesman",
         "untt_penjualan.kode_salesman = untm_salesman.kode (nama di untm_salesman.nama).",
         ["salesman", "sales"], ["untt_penjualan", "untm_salesman"], 3),
        ("REL-03", "Penjualan -> Kendaraan -> Tipe",
         "untt_penjualan.norangka = untt_datakendaraan.norangka; "
         "untt_datakendaraan.kode_tipe = untm_tipe.kode (nama tipe di untm_tipe.nama). "
         "Ini satu-satunya jalur sah untuk 'mobil/tipe terlaris'.",
         ["tipe", "model", "mobil terlaris", "kendaraan"], ["untt_penjualan", "untt_datakendaraan", "untm_tipe"], 3),
        ("REL-04", "Penjualan -> Pembelian (HPP)",
         "untt_penjualan.norangka = untt_pembelian.norangka (harga pokok di untt_pembelian.hpunit).",
         ["hpp", "laba", "margin", "harga pokok"], ["untt_penjualan", "untt_pembelian"], 2),
        ("REL-05", "WO -> Detail pekerjaan",
         "srvt_wo.nomor = srvt_wodetail.nomor_wo (jasa, part, bahan, nama_tasklist, kode_mekanik).",
         ["servis", "wo", "pkb", "sparepart"], ["srvt_wo", "srvt_wodetail"], 3),
        ("REL-06", "WO -> Customer",
         "srvt_wo.nomor_customer = glbm_customer.nomor.",
         ["customer", "servis", "pelanggan"], ["srvt_wo", "glbm_customer"], 2),
        ("REL-07", "WO -> Faktur servis",
         "srvt_faktur.nomor_wo = srvt_wo.nomor; srvt_faktur.nomor_customer = glbm_customer.nomor. "
         "srvt_faktur memuat grandtotal (revenue servis resmi).",
         ["servis", "omzet servis", "faktur servis", "revenue servis"], ["srvt_faktur", "srvt_wo"], 3),
        ("REL-08", "Stok part -> Master part",
         "srvt_stockparts.kode_parts = srvm_parts.kode (nama di srvm_parts.nama; harga jual di hargajual).",
         ["stok", "sparepart", "part"], ["srvt_stockparts", "srvm_parts"], 2),
        ("REL-09", "SPK -> Tipe kendaraan",
         "untt_pesanankendaraan.kode_tipe = untm_tipe.kode (kode_warna = untm_tipe_warnah3s.kode_warna).",
         ["spk", "tipe", "warna"], ["untt_pesanankendaraan", "untm_tipe"], 1),
    ]
    return [
        {
            "id": r[0], "jenis": "relasi", "judul": r[1], "isi": r[2],
            "kata_kunci": r[3], "tabel": r[4], "sumber": "automotive_thesaurus + global_knowledge_base",
            "prioritas": r[5], "selalu": False,
            "catatan_kardinalitas": "Equality kolom bukan bukti target unik. Periksa PK komposit/cabang, pasangan yang hilang dan beberapa pasangan sebelum JOIN nominal.",
        }
        for r in R
    ]


def buat_terlarang() -> list[dict]:
    T = [
        ("TER-01", "DILARANG memakai view `cari_*`",
         "Database ini punya 76 view berprefix `cari_` (cari_acc, cari_daftarumurpiutangsemuajenis, "
         "cari_untt_penjualan, cari_untt_datakendaraan, ...). View-view ini adalah view pencarian aplikasi "
         "yang sangat lambat dan tidak stabil untuk analitik. SELALU pakai tabel fisik (untt_*, srvt_*, glbm_*, srvm_*).",
         ["view", "cari", "tabel"], [], 3, True),
        ("TER-02", "DILARANG view `vw_inventorystockunit`",
         "Untuk stok unit ready di gudang JANGAN pakai view vw_inventorystockunit (sangat lambat, "
         "melanggar budget perencana query PostgreSQL). Pakai tabel fisik untt_datakendaraan.",
         ["stok unit", "ready stock", "inventori", "gudang"], ["untt_datakendaraan"], 3, False),
        ("TER-03", "DILARANG mengarang kolom yang tidak ada",
         "Kolom berikut TIDAK ADA dan sering dikarang: untt_penjualan.salesman (yang benar kode_salesman), "
         "untt_penjualan.kode_barang / nama_barang (pakai jalur 3 tabel ke untm_tipe), "
         "untt_penjualan.kode_customer (pakai 2-hop SPK), untt_penjualan.hpp / harga_beli (pakai untt_pembelian.hpunit), "
         "srvt_stockparts.saldoakhir (pakai stockawal+masuk-keluar), srvm_parts.namapart (yang benar nama).",
         ["kolom", "salah kolom", "tidak ada"], ["untt_penjualan"], 3, False),
        ("TER-04", "Kolom `srvt_wo.totalestimasibiaya` selalu 0",
         "Di database ini seluruh 138.738 baris srvt_wo punya totalestimasibiaya = 0. "
         "Query yang memakai kolom ini akan mengembalikan 0 dan salah. "
         "Gunakan srvt_faktur.grandtotal untuk omzet servis.",
         ["totalestimasibiaya", "omzet servis", "estimasi biaya"], ["srvt_wo", "srvt_faktur"], 3, False),
        ("TER-05", "DILARANG tabel `srvt_wopartsdetail`",
         "Tabel srvt_wopartsdetail kosong di database operasional dan tidak punya kolom nama_tasklist. "
         "Pemakaian part saat servis ada di srvt_wodetail (kolom part > 0, nama di nama_tasklist).",
         ["sparepart", "part", "servis"], ["srvt_wodetail"], 2, False),
        ("TER-06", "Dukungan klausa `HAVING`",
         "HAVING didukung oleh verifier v2 untuk memfilter hasil agregasi setelah GROUP BY. "
         "Contoh: GROUP BY customer HAVING COUNT(*) > 1. Tabel dan kolom tetap mengikuti whitelist skema.",
         ["having", "agregat", "filter"], [], 2, False),
        ("TER-07", "Hindari view tipis `vw_*` dan `srv_vw_find_*`",
         "Banyak view tipis (vw_untt_penjualan, vw_srvt_faktur, srv_vw_find_srvm_parts, ...) hanya memuat "
         "sebagian kolom dan menyembunyikan skema asli. Pakai tabel fisik agar filter batal/retur dan "
         "kolom metrik tetap tersedia.",
         ["view", "vw_"], [], 2, False),
        ("TER-08", "Jangan menjawab lewat `information_schema` / `pg_catalog`",
         "Pertanyaan bisnis harus dijawab dari tabel domain, bukan dari katalog sistem. "
         "Query 1-2 kali ke information_schema untuk menemukan nama tabel masih wajar, tetapi SQL final "
         "untuk user WAJIB menyentuh tabel domain (untt_*, srvt_*, glbm_*, srvm_*).",
         ["information_schema", "pg_catalog", "skema", "struktur"], [], 2, False),
    ]
    guidance = {
        'TER-01': ('Pemilihan tabel atau view berdasarkan bukti', 'Nama/prefix view tidak membuktikan lambat atau tidak sah. Pilih sumber yang sesuai definisi dan skema efektif; verifier, EXPLAIN dan timeout tetap berlaku.'),
        'TER-02': ('Stok fisik dan ketersediaan ready berbeda', 'Gunakan snapshot stok dengan periode/lokasi untuk stok fisik. Tidak adanya referensi penjualan pada kendaraan bukan bukti ready availability. Jika diminta ready, sumber/status ketersediaan harus terkonfirmasi.'),
        'TER-03': ('Kolom harus tersedia pada skema cabang', 'Jangan mengarang kolom. Ikuti skema efektif; nilai pembelian hpunit bukan otomatis HPP akuntansi. Model memakai untm_model, varian memakai untm_tipe bila relasinya tersedia.'),
        'TER-04': ('Estimasi WO dan nilai faktur berbeda', 'totalestimasibiaya adalah estimasi, bukan grandtotal faktur atau pendapatan jasa. Snapshot nol historis tidak membuktikan nilai selalu nol atau permintaan estimasi tidak sah.'),
        'TER-05': ('Identitas parts dan pekerjaan berbeda', 'nama_tasklist bukan identitas pasti produk parts. Periksa sumber kode parts dan master; jangan menukar produk dengan pekerjaan, atau menganggap tabel kosong pada setiap tenant tanpa bukti.'),
        'TER-07': ('Sumber laporan dan tabel fisik', 'Tabel maupun view dapat sah jika skema, sumber metrik, periode dan kardinalitasnya sesuai. Jangan menolak hanya karena prefix view, jangan menganggap view resmi bebas duplikasi.'),
        'TER-08': ('Metadata lewat tool yang diizinkan', 'Tool KB menyediakan skema efektif. Query katalog tidak otomatis diizinkan hanya karena PostgreSQL mendukungnya. Jawaban bisnis memerlukan fakta domain, bukan jumlah metadata.'),
    }
    T = [(t[0], guidance[t[0]][0], guidance[t[0]][1], *t[3:]) if t[0] in guidance else t for t in T]
    return [
        {
            "id": t[0], "jenis": "aturan_domain",
            "judul": t[1], "isi": t[2],
            "kata_kunci": t[3], "tabel": t[4], "sumber": "automotive_thesaurus + schema_mapper.py + verifikasi clone",
            "prioritas": t[5], "selalu": False,
        }
        for t in T
    ]


# Fakta yang sudah diverifikasi langsung ke DB clone (`poc_vanna_tenant`).
def buat_fakta() -> list[dict]:
    F = [
        ("FK-01", "Jawaban ground truth 4 pertanyaan uji (clone, 2025)",
         "Terverifikasi di DB clone: (1) total penjualan 2025 = Rp 69.825.000.000 "
         "(SUM(hjakhir), batal=false, 350 transaksi); (2) jumlah unit terjual 2025 = 350 unit; "
         "(3) 5 salesman omzet tertinggi 2025 = ELYANI BELLA, NOLA NUR PRATIWI, DHERA RAHMADIANTI, "
         "WELI SUSANTI, DAVID TIRTA; (4) total omzet servis bengkel 2025 = Rp 14.650.498.858 "
         "(SUM(srvt_faktur.grandtotal), batal=false, 13.298 faktur).",
         ["2025", "total penjualan", "unit terjual", "salesman", "omzet servis"],
         ["untt_penjualan", "srvt_faktur", "untm_salesman"], 3, False),
        ("FK-02", "Bukti `totalestimasibiaya` = 0",
         "COUNT(*) srvt_wo WHERE COALESCE(totalestimasibiaya,0) <> 0 = 0 dari 138.738 baris. "
         "Setiap jawaban yang memakai kolom ini pasti mengembalikan 0.",
         ["totalestimasibiaya", "omzet servis"], ["srvt_wo"], 3, False),
        ("FK-03", "Filter `retur` tidak material di data clone",
         "untt_penjualan dengan retur = true hanya 3 baris; SUM(hjakhir) 2025 identik "
         "dengan atau tanpa filter retur (Rp 69.825.000.000).",
         ["retur", "batal"], ["untt_penjualan"], 2, False),
        ("FK-04", "Skala database (clone = salinan tenant TST_01)",
         "total 2.387 objek di schema public: vw_ 706, srv/srvt/srvm 1.080, untt/untm 274, "
         "stpm 88, cari_ 67, glbm 33, acctt/acctm 31, lainnya 108. "
         "Prefix adalah konvensi ERP Otobitz, bukan penamaan bebas.",
         ["kategori tabel", "berapa tabel", "peta database"], [], 2, False),
        ("FK-05", "Tabel kunci yang wajib dipakai per domain",
         "Unit: untt_penjualan, untt_datakendaraan, untt_pesanankendaraan, untt_pembelian, untm_tipe, untm_salesman. "
         "Servis: srvt_wo, srvt_wodetail, srvt_faktur. Sparepart: srvm_parts, srvt_stockparts. "
         "Master: glbm_customer, glbm_cabang.",
         ["tabel", "domain", "unit", "servis", "sparepart"], [], 2, False),
    ]
    return [
        {
            "id": f[0], "jenis": "fakta", "judul": f[1],
            "isi": 'Observasi clone POC historis, bukan bukti cabang/permintaan saat ini: '+f[2],
            "kb_review": {'category':'archived','reason':'Historical clone snapshot; recompute facts from actual tenant'},
            "kata_kunci": f[3], "tabel": f[4], "sumber": "verifikasi langsung ke DB clone poc_vanna_tenant",
            "prioritas": f[5], "selalu": f[6],
        }
        for f in F
    ]


def buat_aturan_domain() -> list[dict]:
    """Satu item KB per guideline thesaurus -> SEMUA aturan masuk, retrieval presisi."""
    items: list[dict] = []
    for rule in AUTOMOTIVE_DOMAIN_RULES:
        for n, g in enumerate(rule["guidelines"], 1):
            guideline_lower = g.lower()
            tabel_guideline = [
                table for table in rule["primary_tables"]
                if table.lower() in guideline_lower
            ]
            items.append({
                "id": f"AD-{rule['category']}-{n:02d}",
                "jenis": "aturan_domain",
                "judul": f"{rule['title']} (§{n})",
                "isi": g,
                "kata_kunci": list(rule["keywords"]),
                "tabel": tabel_guideline,
                "sumber": f"automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[{rule['category']}]",
                "prioritas": 3 if n == 1 else 2,
                "selalu": False,
            })
    return items


def buat_skema(kb: dict[int, dict]) -> list[dict]:
    items = []
    for i, (kid, nama) in enumerate(sorted(KB_SKEMA_ID.items()), 1):
        rec = kb[kid]
        items.append({
            "id": f"SK-{i:02d}",
            "jenis": "skema",
            "judul": f"Skema tabel {nama}",
            "isi": GLOBAL_TEXT_CORRECTIONS[kid][1] if kid in GLOBAL_TEXT_CORRECTIONS else rec["content"],
            "kata_kunci": KB_SKEMA_KATA_KUNCI.get(nama.split(" ")[0], []),
            "tabel": [nama.split(" ")[0]],
            "sumber": f"tenant_knowledge_base:TST_01:{kid}",
            "prioritas": 3 if nama.split(" ")[0] in {
                "untt_penjualan", "srvt_wo", "srvt_faktur", "untm_salesman", "untt_datakendaraan",
                "untm_tipe", "glbm_customer", "untt_pesanankendaraan", "srvt_wodetail",
                "srvt_fakturdetail", "srvm_mechanic",
                "srvt_stockparts", "srvm_parts", "glbm_cabang", "untt_pembelian",
            } else 2,
            "selalu": False,
        })
    return items


def buat_aturan_global(kb: dict[int, dict]) -> list[dict]:
    items = []
    # Entri global #9657 bertentangan dengan thesaurus pada pemetaan GR/BP.
    # Sampai owner mengesahkan mapping bisnisnya, Vanna harus bersikap konservatif.
    overrides = {
        9657: (
            "Pemetaan GR vs BP belum terverifikasi. Jangan menyimpulkan kategori "
            "dari srvt_wo.jenisservice maupun srvt_wo.bodypaint sampai mapping "
            "disahkan. Jika diminta komparasi, jelaskan keterbatasan ini."
        ),
    }
    for i, kid in enumerate(KB_ATURAN_GLOBAL_ID, 1):
        rec = kb[kid]
        if isinstance(rec.get('metadata'),str):rec={**rec,'metadata':json.loads(rec['metadata'])}
        if rec.get('metadata',{}).get('kb_scope')=='global':continue
        items.append({
            "id": f"GB-{i:02d}",
            "jenis": "aturan_global" if rec.get('metadata',{}).get('kb_scope')=='global' else "aturan_domain",
            "judul": f"Aturan KB global #{kid}",
            "isi": GLOBAL_TEXT_CORRECTIONS[kid][1] if kid in GLOBAL_TEXT_CORRECTIONS else overrides.get(kid, rec["content"]),
            "kata_kunci": [],
            "tabel": [],
            "sumber": (f"global_knowledge_base:{kid}" if rec.get('metadata',{}).get('kb_scope')=='global' else f"tenant_knowledge_base:TST_01:{kid}"),
            "prioritas": 2,
            "selalu": False,
        })
    general=[]
    for kid,rec in kb.items():
        meta=rec.get('metadata') or {}
        if isinstance(meta,str):meta=json.loads(meta)
        if meta.get('kb_scope')=='global':general.append((kid,rec['content']))
    if general:
        items.append({'id':'GP-scope','jenis':'aturan_global','judul':'Aturan umum lintas tenant',
                      'isi':'\n'.join(text for _,text in general),'kata_kunci':[],'tabel':[],
                      'sumber':','.join(f'global_knowledge_base:{kid}' for kid,_ in general),
                      'prioritas':2,'selalu':True})
    return items


def buat_contoh(kb: dict[int, dict]) -> list[dict]:
    items = []
    # Keep generated IDs tied to the source list. Missing optional examples
    # must not renumber every later KB item on each regeneration.
    for i, kid in enumerate(KB_CONTOH_ID, 1):
        if kid not in kb:
            continue
        rec = kb[kid]
        sql = (rec["sql_example"] or "").strip()
        metadata = rec.get('metadata') or {}
        if isinstance(metadata,str): metadata = json.loads(metadata)
        review = metadata.get('kb_review',{})
        if review.get('category') == 'archived': continue
        if not sql:
            items.append({'id':f'CS-{i:02d}','jenis':'glosarium',
                          'judul':f'Klarifikasi: {rec["question"]}', 'isi':rec['content'],
                          'kata_kunci':[], 'tabel':[], 'sumber':f'tenant_knowledge_base:TST_01:{kid}',
                          'kb_review':review,'prioritas':2,'selalu':False})
            continue
        tabel = sorted({
            nama.lower()
            for nama in re.findall(
                r"\b(?:FROM|JOIN)\s+([a-z_][a-z0-9_]*)",
                sql,
                flags=re.IGNORECASE,
            )
        })
        items.append({
            "id": f"CS-{i:02d}",
            "jenis": "contoh_sql",
            "judul": f"Contoh SQL dengan sumber dan scope: {rec['question']}",
            "isi": f"Pertanyaan: {rec['question']}\nSQL:\n{sql}",
            "kata_kunci": [],
            "tabel": tabel,
            "sumber": f"tenant_knowledge_base:TST_01:{kid}", "kb_review":review,
            "prioritas": 3 if kid in {9658, 9659, 9641, 9632, 9633, 16897} else 2,
            "selalu": False,
        })
    return items


def buat_contoh_golden() -> list[dict]:
    """8 golden query yang sudah dijalankan ulang & lolos di DB clone (M6)."""
    G = [
        ("GS-01", "Omzet & unit terjual per tahun",
         "SELECT EXTRACT(YEAR FROM tanggal)::INT AS tahun, SUM(hjakhir) AS omzet_unit, "
         "COUNT(nomor) AS unit_terjual FROM untt_penjualan "
         "WHERE NOT COALESCE(batal,false) AND NOT COALESCE(retur,false) GROUP BY 1 ORDER BY 1 DESC",
         ["omzet", "penjualan", "unit", "terjual", "tahun"], ["untt_penjualan"]),
        ("GS-02", "Tren penjualan unit & omzet per bulan",
         "SELECT TO_CHAR(DATE_TRUNC('month', tanggal), 'YYYY-MM') AS bulan, COUNT(nomor) AS volume_unit, "
         "COALESCE(SUM(hjakhir),0) AS total_omzet FROM untt_penjualan "
         "WHERE NOT COALESCE(batal,false) AND NOT COALESCE(retur,false) "
         "GROUP BY DATE_TRUNC('month', tanggal) ORDER BY 1 DESC",
         ["tren", "bulanan", "penjualan", "omzet"], ["untt_penjualan"]),
        ("GS-03", "Jumlah faktur dan omzet faktur servis per bulan",
         "SELECT TO_CHAR(DATE_TRUNC('month', f.tanggal), 'YYYY-MM') AS bulan, COUNT(DISTINCT f.nomor) AS faktur, "
         "COALESCE(SUM(f.grandtotal),0) AS omzet_servis FROM srvt_faktur f "
         "WHERE NOT COALESCE(f.batal,false) GROUP BY DATE_TRUNC('month', f.tanggal) ORDER BY 1 DESC",
         ["omzet faktur servis", "omzet servis", "faktur servis", "bengkel", "bulanan"], ["srvt_faktur"]),
        ("GS-04", "Top sparepart bengkel",
         "SELECT d.nama_tasklist AS nama_sparepart, COUNT(d.nomor_wo) AS frekuensi, "
         "COALESCE(SUM(d.part),0) AS total FROM srvt_wodetail d JOIN srvt_wo w ON d.nomor_wo = w.nomor "
         "WHERE NOT COALESCE(w.batal,false) AND d.part > 0 GROUP BY d.nama_tasklist ORDER BY total DESC LIMIT 5",
         ["sparepart", "top part", "servis"], ["srvt_wodetail", "srvt_wo"]),
        ("GS-05", "Top customer (2-hop SPK)",
         "SELECT c.nama, COUNT(p.nomor) AS unit, COALESCE(SUM(p.hjakhir),0) AS total FROM untt_penjualan p "
         "JOIN untt_pesanankendaraan spk ON p.nomor_pesanan = spk.nomor "
         "JOIN glbm_customer c ON spk.nomor_customer = c.nomor "
         "WHERE NOT COALESCE(p.batal,false) AND NOT COALESCE(p.retur,false) "
         "GROUP BY c.nama ORDER BY total DESC LIMIT 5",
         ["customer", "pelanggan", "top customer"], ["untt_penjualan", "untt_pesanankendaraan", "glbm_customer"]),
        ("GS-06", "Stok unit ready per tipe",
         "SELECT t.nama, COUNT(k.norangka) AS ready FROM untt_datakendaraan k "
         "JOIN untm_tipe t ON k.kode_tipe = t.kode GROUP BY t.nama ORDER BY ready DESC LIMIT 5",
         ["stok", "ready stock", "tipe"], ["untt_datakendaraan", "untm_tipe"]),
        ("GS-07", "Sisa stok sparepart menipis",
         "SELECT kode_parts, (stockawal + masuk - keluar) AS sisa FROM srvt_stockparts "
         "WHERE (stockawal + masuk - keluar) <= 5 AND (stockawal + masuk - keluar) >= 0 ORDER BY sisa ASC LIMIT 5",
         ["stok", "sparepart", "menipis"], ["srvt_stockparts"]),
        ("GS-08", "Peringkat salesman (contoh Q3)",
         "SELECT s.nama AS salesman, SUM(p.hjakhir) AS omzet FROM untt_penjualan p "
         "JOIN untm_salesman s ON p.kode_salesman = s.kode "
         "WHERE NOT COALESCE(p.batal,false) AND p.tanggal >= DATE '2025-01-01' AND p.tanggal < DATE '2026-01-01' "
         "GROUP BY s.nama ORDER BY omzet DESC LIMIT 5",
         ["salesman", "top sales", "peringkat"], ["untt_penjualan", "untm_salesman"]),
    ]
    from app.services.kb_query_examples import EXAMPLE_CORRECTIONS
    ids={'GS-02':9632,'GS-04':9634,'GS-05':9635,'GS-06':9637,'GS-07':9638}
    G=[(g[0],EXAMPLE_CORRECTIONS[ids[g[0]]].get('question',g[1]),
        EXAMPLE_CORRECTIONS[ids[g[0]]]['sql'],g[3],g[4]) if g[0] in ids else g for g in G]
    G=[(g[0],'Top customer berdasarkan jumlah unit',*g[2:]) if g[0]=='GS-05' else g for g in G]
    G=[(g[0],g[1],g[2].replace('GROUP BY s.nama','GROUP BY s.kode,s.nama').replace(
        'WHERE NOT COALESCE(p.batal,false) AND p.tanggal','WHERE NOT COALESCE(p.batal,false) AND NOT COALESCE(p.retur,false) AND p.tanggal'),g[3],g[4]) if g[0]=='GS-08' else g for g in G]
    import sqlglot
    from sqlglot import exp
    def physical_tables(sql):
        parsed=sqlglot.parse_one(sql,read='postgres')
        aliases={c.alias_or_name for c in parsed.find_all(exp.CTE)}
        return sorted({t.name for t in parsed.find_all(exp.Table) if t.name not in aliases})
    return [
        {
            "id": g[0], "jenis": "contoh_sql", "judul": f"Contoh query, ikuti scope permintaan: {g[1]}",
            "isi": f"Pertanyaan: {g[1]}\nSQL:\n{g[2]}",
            "kata_kunci": g[3], "tabel": physical_tables(g[2]),
            "sumber": "Reviewed query definitions; local proofs in output/kb-query-example-validation.json",
            "prioritas": 3, "selalu": False,
        }
        for g in G
    ]


# ---------------------------------------------------------------------------
# Penulisan modul
# ---------------------------------------------------------------------------
KEPALA = '''"""KB context POC Vanna - M6: ekstraksi KB lengkap dari mesin custom.

FILE INI DIHASILKAN OTOMATIS oleh `_gen_kb_context.py`. Jangan diedit manual;
jalankan ulang generator bila mesin custom / KB global berubah.

Sumber (semua read-only, mesin custom tidak diubah):
  1. `app/services/automotive_thesaurus.py`  -> seluruh aturan domain (semua kategori)
  2. `global_knowledge_base` (core DB)       -> skema tabel kunci, aturan, contoh SQL approved
  3. `app/services/schema_mapper.py`         -> kategori prefix tabel ERP Otobitz
  4. `inspect_kb.py` golden set              -> 8 query, dijalankan ulang di DB clone
  5. Verifikasi langsung ke DB clone `poc_vanna_tenant` (ground truth angka)

Modul ini SENGAJA mandiri (hanya stdlib); lokasinya app/services/agen/ sejak fase 2.

Pemakaian:
    from app.services.agen.kb_context import ambil_kb_relevan, susun_teks_kb
    teks = susun_teks_kb(ambil_kb_relevan("berapa total penjualan 2025"))
"""

from __future__ import annotations

import re
from typing import Any, Iterable

MAKS_ITEM_DEFAULT = 40

'''


def tulis_modul(daftar: dict[str, list[dict]]) -> None:
    judul_bagian = {
        "KB_ATURAN_DOMAIN": "1. ATURAN DOMAIN - seluruh guideline automotive_thesaurus.py (satu item per aturan)",
        "KB_GLOSARIUM": "2. GLOSARIUM - definisi menurut sumber, scope dan status bukti",
        "KB_RELASI": "3. RELASI - periksa kunci komposit dan kardinalitas",
        "KB_TERLARANG": "4. PANDUAN PEMILIHAN SUMBER - verifier tetap aktif",
        "KB_SKEMA": "5. SKEMA TABEL KUNCI - daftar kolom dari KB global",
        "KB_ATURAN_GLOBAL": "6. ATURAN BISNIS KB GLOBAL",
        "KB_CONTOH_SQL": "7. CONTOH SQL DAN KLARIFIKASI - baca scope dan bukti masing-masing",
        "KB_FAKTA": "8. ARSIP OBSERVASI CLONE - bukan hasil current tenant",
    }
    b: list[str] = [KEPALA]
    for nama, items in daftar.items():
        b.append("# " + "=" * 74)
        b.append(f"# {judul_bagian.get(nama, nama)}")
        b.append("# " + "=" * 74)
        b.append(f"{nama}: list[dict[str, Any]] = [")
        for it in items:
            b.append("    {")
            b.append(f'        "id": {json.dumps(it["id"])},')
            b.append(f'        "jenis": {json.dumps(it["jenis"])},')
            b.append(f'        "judul": {json.dumps(it["judul"], ensure_ascii=False)},')
            b.append(f'        "isi": {json.dumps(it["isi"], ensure_ascii=False)},')
            b.append(f'        "kata_kunci": {json.dumps(it["kata_kunci"], ensure_ascii=False)},')
            b.append(f'        "tabel": {json.dumps(it["tabel"], ensure_ascii=False)},')
            b.append(f'        "sumber": {json.dumps(it["sumber"], ensure_ascii=False)},')
            b.append(f'        "prioritas": {it["prioritas"]},')
            b.append(f'        "selalu": {it["selalu"]},')
            for extra in ['kb_review','catatan_kardinalitas']:
                if extra in it:
                    b.append(f'        "{extra}": {repr(it[extra])},')
            b.append("    },")
        b.append("]")
        b.append("")
    return "\n".join(b)


EKOR = '''

# ---------------------------------------------------------------------------
# Gabungan seluruh korpus KB
# ---------------------------------------------------------------------------
KB_SEMUA: list[dict[str, Any]] = [
    *KB_ATURAN_DOMAIN,
    *KB_GLOSARIUM,
    *KB_RELASI,
    *KB_TERLARANG,
    *KB_SKEMA,
    *KB_ATURAN_GLOBAL,
    *KB_CONTOH_SQL,
]

# CATATAN INTEGRITAS PENGUJIAN
# ---------------------------
# KB_FAKTA SENGAJA TIDAK dimasukkan ke KB_SEMUA. Isinya adalah angka ground truth
# (mis. "total penjualan 2025 = Rp 69.825.000.000") yang dipakai untuk MENILAI
# jawaban. Kalau ikut di-inject ke prompt, LLM bisa menyalin angkanya dan
# pengukuran akurasi generate-SQL menjadi tidak sah.
KB_FAKTA_GROUND_TRUTH: list[dict[str, Any]] = KB_FAKTA

# Nama tabel yang punya item skema penuh (dipakai untuk boost retrieval)
TABEL_PUNYA_SKEMA = sorted({t for it in KB_SKEMA for t in it["tabel"]})

# Jenis item yang merupakan few-shot (contoh SQL). Dipakai untuk ablation study:
# menguji apakah KB RULES saja (tanpa contoh) sudah cukup, atau keuntungannya
# hanya karena contoh yang mirip persis dengan pertanyaan uji.
JENIS_FEWSHOT = {"contoh_sql"}


def _normalisasi(teks: str) -> str:
    teks = (teks or "").lower()
    teks = re.sub(r"[^a-z0-9_.]+", " ", teks)
    return re.sub(r"\\s+", " ", teks).strip()


def skor_item(item: dict[str, Any], q_norm: str, q_tokens: set[str]) -> int:
    """Skor relevansi item KB terhadap pertanyaan (deterministik, tanpa LLM)."""
    if item.get("selalu"):
        return 10_000

    skor = 0
    for kw in item.get("kata_kunci") or []:
        kw_norm = _normalisasi(kw)
        if not kw_norm:
            continue
        # frasa multi-kata: cocokkan sebagai substring; kata tunggal: cocokkan token
        if " " in kw_norm:
            if kw_norm in q_norm:
                skor += 6
        elif kw_norm in q_tokens:
            skor += 4

    for t in item.get("tabel") or []:
        if _normalisasi(t) in q_norm:
            skor += 8

    for tok in q_tokens:
        if len(tok) >= 4 and tok in _normalisasi(item.get("judul", "")):
            skor += 2

    if skor:
        skor += int(item.get("prioritas", 0))
    return skor


def ambil_kb_relevan(
    pertanyaan: str,
    maks: int = MAKS_ITEM_DEFAULT,
    min_item: int = 20,
    kecuali_jenis: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    """Pilih item KB relevan untuk sebuah pertanyaan.

    - Item `selalu` lintas-domain ikut kecuali tabelnya tidak sesuai scope eksplisit.
    - Sisanya diurutkan skor relevansi, lalu prioritas, lalu id (deterministik).
    - Query yang menyebut tabel eksplisit tidak diisi filler dari domain lain.
    - `kecuali_jenis` untuk ablation study, mis. {"contoh_sql"} = KB tanpa few-shot.
    """
    q_norm = _normalisasi(pertanyaan)
    q_tokens = {t for t in q_norm.split() if t}
    interval_servis = {
        int(match.group(1))
        for match in re.finditer(
            r"\\b(\\d{1,3})\\s*(?:\\.?\\s*000|k|ribu)\\s*(?:km|kilometer)?\\b",
            q_norm,
        )
    }

    korpus = [it for it in KB_SEMUA if it.get('kb_review',{}).get('category') != 'archived']
    if kecuali_jenis:
        buang = set(kecuali_jenis)
        korpus = [it for it in korpus if it["jenis"] not in buang]

    tabel_disebut = {
        _normalisasi(t)
        for item in korpus
        for t in item.get("tabel") or []
        if t and _normalisasi(t) in q_norm
    }

    def di_scope(item: dict[str, Any]) -> bool:
        item_id = str(item.get("id") or "")
        if item.get('kb_review',{}).get('category') == 'clarification':
            title = _normalisasi(item.get('judul',''))
            for topic in ['leasing','customer','pembelian']:
                if topic in title and not re.search(r'\\b'+topic+r'\\b',q_norm):
                    return False
            if 'performa transaksi' in title and re.search(r'\\b(servis|service|penjualan|pembelian|bengkel)\\b',q_norm):
                return False
        # Aturan khusus tidak ikut hanya karena berbagi tabel servis yang sama.
        if item_id.startswith("AD-komparasi_performa_tahunan-") and not re.search(
            r"\\b(komparasi|bandingkan|perbandingan|performa|tren)\\b", q_norm
        ):
            return False
        if item_id.startswith("AD-bengkel_gr_bp_dan_sa-") and not re.search(
            r"\\b(gr|bp|general repair|body paint|service advisor|penerima)\\b", q_norm
        ):
            return False
        servis_spesifik = bool(re.search(
            r"\\b(servis|service|bengkel|faktur servis|kunjungan wo)\\b", q_norm
        ))
        sparepart_spesifik = bool(re.search(
            r"\\b(sparepart|suku cadang|inventori|stok parts?)\\b", q_norm
        ))
        if servis_spesifik and not sparepart_spesifik:
            if item_id.startswith(("AD-suku_cadang_inventori-", "AD-stok_")):
                return False
            if item_id in {"GL-18", "GL-20"}:
                return False
            gr_bp_sa = bool(re.search(
                r"\\b(gr|bp|general repair|body paint|service advisor|penerima)\\b",
                q_norm,
            ))
            rata_rata = bool(re.search(r"\\b(rata rata|rata-rata|average)\\b", q_norm))
            detail_spesifik = bool(re.search(
                r"\\b(detail|tasklist|komponen|sparepart|suku cadang)\\b", q_norm
            ))
            km_spesifik = bool(re.search(
                r"\\b(?:20\\s*\\.?\\s*000|20k|10\\s*\\.?\\s*000|10k)\\s*(?:km)?\\b",
                q_norm,
            ))
            if item_id in {"GL-09", "GL-10"} and not gr_bp_sa:
                return False
            if item_id == "GL-19" and not rata_rata:
                return False
            if item_id in {"REL-05"} and not detail_spesifik:
                return False
            if item_id == "REL-06" and not re.search(
                r"\\b(customer|pelanggan|konsumen)\\b", q_norm
            ):
                return False
            if item_id in {"AD-servis_bengkel-03", "AD-servis_bengkel-07"} and not detail_spesifik:
                return False
            if item_id == "AD-servis_bengkel-08" and not re.search(
                r"\\b(customer|pelanggan|konsumen)\\b", q_norm
            ):
                return False
            if item_id == "AD-servis_bengkel-06" and not km_spesifik:
                return False
            if item_id.startswith("AD-periode_waktu-") and not re.search(
                r"\\b(bulan|triwulan|kuartal|musim|libur|lebaran|ramadan|ramadhan|nataru)\\b",
                q_norm,
            ):
                return False
            if item.get("jenis") == "contoh_sql":
                judul = _normalisasi(item.get("judul", ""))
                if re.search(r"\\b(sparepart|parts|suku cadang)\\b",judul) and not sparepart_spesifik:
                    return False
                if not re.search(r"(faktur servis|omzet servis|kunjungan servis|rata-rata jasa)", judul):
                    return False
                if "rata rata" in judul and not rata_rata:
                    return False
        if not tabel_disebut:
            return True
        item_tabel = {_normalisasi(t) for t in item.get("tabel") or [] if t}
        if item_tabel and not (item_tabel & tabel_disebut):
            return False
        return True

    korpus = [item for item in korpus if di_scope(item)]

    bernilai = [(skor_item(it, q_norm, q_tokens), it) for it in korpus]
    positif = [(s, it) for s, it in bernilai if s > 0]
    nol = [(s, it) for s, it in bernilai if s == 0]

    kunci = lambda pair: (-pair[0], -int(pair[1].get("prioritas", 0)), pair[1]["id"])  # noqa: E731
    dipilih = [it for _, it in sorted(positif, key=kunci)]
    if len(dipilih) < min_item and not tabel_disebut:
        dipilih += [it for _, it in sorted(nol, key=kunci)][: min_item - len(dipilih)]
    if len(interval_servis) > 1:
        label_interval = ", ".join(f"{nilai}.000 KM" for nilai in sorted(interval_servis))
        pola_interval = []
        for nilai in sorted(interval_servis):
            pola = (
                f"d.nama_tasklist ILIKE '% {nilai}.000%' OR "
                f"d.nama_tasklist ILIKE '{nilai}.000%' OR "
                f"d.nama_tasklist ILIKE '% {nilai}K%' OR "
                f"d.nama_tasklist ILIKE '{nilai}K%' OR "
                f"d.nama_tasklist ILIKE '%({nilai}K)%'"
            )
            pola_interval.append(f"{nilai}.000 KM: ({pola})")
        for indeks, item in enumerate(dipilih):
            if item.get("id") == "AD-servis_bengkel-06":
                item_multi = dict(item)
                item_multi["judul"] = "Aturan filter beberapa paket servis berkala"
                item_multi["isi"] = (
                    f"Pengguna meminta perbandingan interval {label_interval}. "
                    "Klasifikasikan tiap interval dengan kondisi terpisah berikut: "
                    + "; ".join(pola_interval)
                    + ". Gunakan srvt_wodetail dan pertahankan semua interval yang "
                    "diminta. Pola awal teks/spasi membedakan 20K dari 120K/220K. "
                    "Jangan menerapkan aturan pengecualian paket lain dari query "
                    "20K tunggal pada interval yang memang diminta."
                )
                dipilih[indeks] = item_multi
    return dipilih[:maks]


JUDUL_JENIS = {
    "aturan_domain": "ATURAN DOMAIN (dari mesin custom)",
    "glosarium": "GLOSARIUM & DEFINISI METRIK",
    "relasi": "RELASI / JOIN ANTAR TABEL",
    "terlarang": "LARANGAN KERAS",
    "skema": "SKEMA TABEL KUNCI",
    "aturan_global": "ATURAN BISNIS KB GLOBAL",
    "contoh_sql": "CONTOH SQL TERVALIDASI (few-shot)",
    "fakta": "FAKTA TERVERIFIKASI DI DATABASE INI",
}

URUTAN_JENIS = list(JUDUL_JENIS.keys())


def susun_teks_kb(items: Iterable[dict[str, Any]], maks_char: int | None = None) -> str:
    """Susun item KB menjadi satu blok teks siap-inject ke system prompt."""
    items = list(items)
    per_jenis: dict[str, list[dict[str, Any]]] = {j: [] for j in URUTAN_JENIS}
    for it in items:
        per_jenis.setdefault(it["jenis"], []).append(it)

    baris: list[str] = [
        "=== KNOWLEDGE BASE DOMAIN (DMS OTOMOTIF - DATABASE OPERASIONAL) ===",
        "Konteks berisi skema, definisi dan kebijakan dengan sumber/status pembuktiannya.",
        "Gunakan skema efektif. Mapping/ukuran yang belum terverifikasi memerlukan bukti atau klarifikasi, bukan tebakan. Observasi historis bukan hasil query saat ini.",
    ]
    for jenis in URUTAN_JENIS:
        grup = per_jenis.get(jenis) or []
        if not grup:
            continue
        baris.append("")
        baris.append(f"## {JUDUL_JENIS[jenis]} ({len(grup)} item)")
        for it in grup:
            baris.append(f"- [{it['id']}] {it['judul']}")
            if it.get('sumber'):
                baris.append(f"    Sumber: {it['sumber']}")
            if it.get('kb_review'):
                baris.append('    Status dan cakupan bukti: '+repr(it['kb_review']))
            if it.get('catatan_kardinalitas'):
                baris.append('    Kardinalitas: '+it['catatan_kardinalitas'])
            for ln in str(it["isi"]).splitlines():
                baris.append(f"    {ln}")
    teks = "\\n".join(baris)

    if maks_char and len(teks) > maks_char:
        teks = teks[:maks_char].rsplit("\\n", 1)[0] + "\\n    ... (KB dipotong karena batas panjang)"
    return teks


def ringkas_statistik() -> dict[str, Any]:
    """Ringkasan korpus + jumlah item yang terpilih untuk 4 pertanyaan uji."""
    dari_jenis: dict[str, int] = {}
    for it in KB_SEMUA:
        dari_jenis[it["jenis"]] = dari_jenis.get(it["jenis"], 0) + 1

    uji = [
        "berapa total penjualan 2025",
        "berapa jumlah unit terjual tahun 2025",
        "siapa 5 salesman dengan penjualan tertinggi 2025",
        "total omzet servis bengkel tahun 2025",
    ]
    per_pertanyaan = []
    for q in uji:
        dipilih = ambil_kb_relevan(q)
        teks = susun_teks_kb(dipilih)
        per_pertanyaan.append({
            "pertanyaan": q,
            "jumlah_item": len(dipilih),
            "panjang_teks": len(teks),
            "ids": [it["id"] for it in dipilih],
        })
    return {
        "korpus_total": len(KB_SEMUA),
        "korpus_per_jenis": dari_jenis,
        "maks_item_default": MAKS_ITEM_DEFAULT,
        "per_pertanyaan_uji": per_pertanyaan,
    }


if __name__ == "__main__":
    import json as _json

    print(_json.dumps(ringkas_statistik(), ensure_ascii=False, indent=2))
'''


async def main() -> int:
    muat_env()
    kb = await ambil_kb_global()

    daftar = {
        "KB_ATURAN_DOMAIN": buat_aturan_domain(),
        "KB_GLOSARIUM": buat_glosarium(),
        "KB_RELASI": buat_relasi(),
        "KB_TERLARANG": buat_terlarang(),
        "KB_SKEMA": buat_skema(kb),
        "KB_ATURAN_GLOBAL": buat_aturan_global(kb),
        "KB_CONTOH_SQL": buat_contoh(kb) + buat_contoh_golden(),
        "KB_FAKTA": buat_fakta(),
    }

    teks = tulis_modul(daftar) + EKOR
    KELUARAN.write_text(teks, encoding="utf-8")

    total = sum(len(v) for v in daftar.values())
    print("=" * 74)
    print("M6 - Generator kb_context.py")
    print("=" * 74)
    print(f"korpus total : {total} item")
    for nama, items in daftar.items():
        print(f"  {nama:20s} {len(items):3d}")
    print(f"ditulis      : {KELUARAN} ({len(teks):,} char)")
    print("=" * 74)
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(asyncio.run(main()))
