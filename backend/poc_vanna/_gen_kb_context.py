"""M6 - Generator `kb_context.py`: ekstraksi KB lengkap dari mesin custom.

Mengapa generator, bukan file tulis-tangan
------------------------------------------
Aturan domain diambil LANGSUNG dari `app/services/automotive_thesaurus.py`
(diimpor, bukan disalin) supaya tidak ada aturan yang hilang atau salah ketik.
Skema tabel & contoh SQL diambil dari tabel core `global_knowledge_base`
(2.447 item) dengan ID eksplisit. Fakta angka diverifikasi ke DB clone.

Hasilnya ditulis sebagai `kb_context.py` yang **mandiri** (tanpa dependensi
`app` maupun `asyncpg`) supaya bisa diimpor dari venv-vanna.

Jalankan (dari folder backend/):
    .venv\\Scripts\\python.exe poc_vanna\\_gen_kb_context.py

Batasan: script hanya MEMBACA mesin custom + core DB. Tidak mengubah apa pun.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = Path(__file__).resolve().parents[1]
KELUARAN = Path(__file__).resolve().parent / "kb_context.py"

sys.path.insert(0, str(BACKEND))

from app.services.automotive_thesaurus import (  # noqa: E402
    AUTOMOTIVE_DOMAIN_RULES,
)

# ---------------------------------------------------------------------------
# ID item `global_knowledge_base` yang dipakai (dipilih manual: relevan untuk
# domain operasional dealer 3S: unit, servis, sparepart, customer).
# ---------------------------------------------------------------------------
KB_SKEMA_ID = {
    1596: "untt_penjualan",
    1291: "srvt_wo",
    1040: "srvt_faktur",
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

    conn = await asyncpg.connect(
        host=os.getenv("CORE_DB_HOST"),
        port=int(os.getenv("CORE_DB_PORT", "5433")),
        user=os.getenv("CORE_DB_USER"),
        password=os.getenv("CORE_DB_PASSWORD"),
        database=os.getenv("CORE_DB_NAME"),
    )
    try:
        ids = sorted(set(KB_SKEMA_ID) | set(KB_ATURAN_GLOBAL_ID) | set(KB_CONTOH_ID))
        rows = await conn.fetch(
            "SELECT id, kind, content, question, sql_example "
            "FROM global_knowledge_base WHERE id = ANY($1::int[])",
            ids,
        )
        hasil = {r["id"]: dict(r) for r in rows}
        hilang = [i for i in ids if i not in hasil]
        if hilang:
            raise SystemExit(f"[FATAL] id global_knowledge_base tidak ditemukan: {hilang}")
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
    return [
        {
            "id": g[0], "jenis": "glosarium", "judul": g[1], "isi": g[2],
            "kata_kunci": g[3], "tabel": g[4], "sumber": g[5], "prioritas": g[6],
            "selalu": g[0] in {"GL-01", "GL-03", "GL-16"},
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
         ["stok unit", "ready stock", "inventori", "gudang"], ["untt_datakendaraan"], 3, True),
        ("TER-03", "DILARANG mengarang kolom yang tidak ada",
         "Kolom berikut TIDAK ADA dan sering dikarang: untt_penjualan.salesman (yang benar kode_salesman), "
         "untt_penjualan.kode_barang / nama_barang (pakai jalur 3 tabel ke untm_tipe), "
         "untt_penjualan.kode_customer (pakai 2-hop SPK), untt_penjualan.hpp / harga_beli (pakai untt_pembelian.hpunit), "
         "srvt_stockparts.saldoakhir (pakai stockawal+masuk-keluar), srvm_parts.namapart (yang benar nama).",
         ["kolom", "salah kolom", "tidak ada"], ["untt_penjualan"], 3, True),
        ("TER-04", "Kolom `srvt_wo.totalestimasibiaya` selalu 0",
         "Di database ini seluruh 138.738 baris srvt_wo punya totalestimasibiaya = 0. "
         "Query yang memakai kolom ini akan mengembalikan 0 dan salah. "
         "Gunakan srvt_faktur.grandtotal untuk omzet servis.",
         ["totalestimasibiaya", "omzet servis", "estimasi biaya"], ["srvt_wo", "srvt_faktur"], 3, True),
        ("TER-05", "DILARANG tabel `srvt_wopartsdetail`",
         "Tabel srvt_wopartsdetail kosong di database operasional dan tidak punya kolom nama_tasklist. "
         "Pemakaian part saat servis ada di srvt_wodetail (kolom part > 0, nama di nama_tasklist).",
         ["sparepart", "part", "servis"], ["srvt_wodetail"], 2, False),
        ("TER-06", "DILARANG klausa `HAVING`",
         "Klausa HAVING ditolak oleh verifier mesin custom. Untuk filter agregat (mis. customer repeat order) "
         "pakai subkueri: SELECT * FROM (SELECT ... GROUP BY ...) sub WHERE kolom > 1.",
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
    return [
        {
            "id": t[0], "jenis": "terlarang", "judul": t[1], "isi": t[2],
            "kata_kunci": t[3], "tabel": t[4], "sumber": "automotive_thesaurus + schema_mapper.py + verifikasi clone",
            "prioritas": t[5], "selalu": t[6],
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
            "id": f[0], "jenis": "fakta", "judul": f[1], "isi": f[2],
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
            items.append({
                "id": f"AD-{rule['category']}-{n:02d}",
                "jenis": "aturan_domain",
                "judul": f"{rule['title']} (§{n})",
                "isi": g,
                "kata_kunci": list(rule["keywords"]),
                "tabel": list(rule["primary_tables"]),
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
            "isi": rec["content"],
            "kata_kunci": [],
            "tabel": [nama.split(" ")[0]],
            "sumber": f"global_knowledge_base:{kid}",
            "prioritas": 3 if nama.split(" ")[0] in {
                "untt_penjualan", "srvt_wo", "srvt_faktur", "untm_salesman", "untt_datakendaraan",
                "untm_tipe", "glbm_customer", "untt_pesanankendaraan", "srvt_wodetail",
                "srvt_stockparts", "srvm_parts", "glbm_cabang", "untt_pembelian",
            } else 2,
            "selalu": False,
        })
    return items


def buat_aturan_global(kb: dict[int, dict]) -> list[dict]:
    items = []
    for i, kid in enumerate(KB_ATURAN_GLOBAL_ID, 1):
        rec = kb[kid]
        items.append({
            "id": f"GB-{i:02d}",
            "jenis": "aturan_global",
            "judul": f"Aturan KB global #{kid}",
            "isi": rec["content"],
            "kata_kunci": [],
            "tabel": [],
            "sumber": f"global_knowledge_base:{kid}",
            "prioritas": 2,
            "selalu": False,
        })
    return items


def buat_contoh(kb: dict[int, dict]) -> list[dict]:
    items = []
    for i, kid in enumerate(KB_CONTOH_ID, 1):
        rec = kb[kid]
        sql = (rec["sql_example"] or "").strip()
        items.append({
            "id": f"CS-{i:02d}",
            "jenis": "contoh_sql",
            "judul": f"Contoh SQL tervalidasi: {rec['question']}",
            "isi": f"Pertanyaan: {rec['question']}\nSQL:\n{sql}",
            "kata_kunci": [],
            "tabel": [],
            "sumber": f"global_knowledge_base:{kid} (kind=example, sudah pernah disetujui)",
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
        ("GS-03", "Unit entry & pendapatan servis per bulan (pakai srvt_faktur, BUKAN totalestimasibiaya)",
         "SELECT TO_CHAR(DATE_TRUNC('month', f.tanggal), 'YYYY-MM') AS bulan, COUNT(DISTINCT f.nomor) AS faktur, "
         "COALESCE(SUM(f.grandtotal),0) AS omzet_servis FROM srvt_faktur f "
         "WHERE NOT COALESCE(f.batal,false) GROUP BY DATE_TRUNC('month', f.tanggal) ORDER BY 1 DESC",
         ["servis", "omzet servis", "bengkel", "bulanan", "unit entry"], ["srvt_faktur"]),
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
    return [
        {
            "id": g[0], "jenis": "contoh_sql", "judul": f"Golden query terverifikasi: {g[1]}",
            "isi": f"Pertanyaan: {g[1]}\nSQL (sudah dijalankan & lolos di DB clone):\n{g[2]}",
            "kata_kunci": g[3], "tabel": g[4],
            "sumber": "inspect_kb.py golden set, dijalankan ulang & diverifikasi di poc_vanna_tenant",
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

Modul ini SENGAJA mandiri (hanya stdlib) supaya bisa diimpor dari venv-vanna
tanpa menarik dependensi `app` / asyncpg.

Pemakaian:
    from kb_context import ambil_kb_relevan, susun_teks_kb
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
        "KB_GLOSARIUM": "2. GLOSARIUM - definisi istilah bisnis & metrik resmi",
        "KB_RELASI": "3. RELASI - jalur JOIN yang sah antar tabel",
        "KB_TERLARANG": "4. LARANGAN KERAS - view/tabel/kolom/klausa yang dilarang",
        "KB_SKEMA": "5. SKEMA TABEL KUNCI - daftar kolom dari KB global",
        "KB_ATURAN_GLOBAL": "6. ATURAN BISNIS KB GLOBAL",
        "KB_CONTOH_SQL": "7. CONTOH SQL TERVALIDASI - approved examples + golden query terverifikasi",
        "KB_FAKTA": "8. FAKTA TERVERIFIKASI - hasil cek langsung ke DB clone",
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

    - Item bertanda `selalu` (aturan integritas & larangan) SELALU ikut.
    - Sisanya diurutkan skor relevansi, lalu prioritas, lalu id (deterministik).
    - Diisi sampai `min_item` agar prompt tidak kekurangan konteks dasar.
    - `kecuali_jenis` untuk ablation study, mis. {"contoh_sql"} = KB tanpa few-shot.
    """
    q_norm = _normalisasi(pertanyaan)
    q_tokens = {t for t in q_norm.split() if t}

    korpus = KB_SEMUA
    if kecuali_jenis:
        buang = set(kecuali_jenis)
        korpus = [it for it in KB_SEMUA if it["jenis"] not in buang]

    bernilai = [(skor_item(it, q_norm, q_tokens), it) for it in korpus]
    positif = [(s, it) for s, it in bernilai if s > 0]
    nol = [(s, it) for s, it in bernilai if s == 0]

    kunci = lambda pair: (-pair[0], -int(pair[1].get("prioritas", 0)), pair[1]["id"])  # noqa: E731
    dipilih = [it for _, it in sorted(positif, key=kunci)]
    if len(dipilih) < min_item:
        dipilih += [it for _, it in sorted(nol, key=kunci)][: min_item - len(dipilih)]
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
        "Konteks di bawah diambil dari knowledge base resmi platform. PATUHI aturan di sini",
        "di atas dugaanmu sendiri. Bila aturan berbenturan dengan tebakan umum, aturan KB menang.",
    ]
    for jenis in URUTAN_JENIS:
        grup = per_jenis.get(jenis) or []
        if not grup:
            continue
        baris.append("")
        baris.append(f"## {JUDUL_JENIS[jenis]} ({len(grup)} item)")
        for it in grup:
            baris.append(f"- [{it['id']}] {it['judul']}")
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
