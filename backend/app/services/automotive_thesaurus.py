"""Smart Automotive Domain Thesaurus & Business Rules Engine.

Menyediakan kamus istilah percakapan industri otomotif Indonesia (dealer & bengkel),
pemetaan sinonim ke skema tabel fisik database Otobitz (2.387 tabel), serta penegakan
aturan bisnis baku (misal: filter batal = 0 AND retur = 0).
"""
import re
from typing import Optional


# Kamus aturan domain otomotif terstruktur
AUTOMOTIVE_DOMAIN_RULES = [
    {
        "category": "penjualan_unit",
        "title": "Aturan Transaksi Penjualan Unit Kendaraan / Mobil",
        "keywords": [
            "omzet", "penjualan", "sales", "unit", "mobil", "terjual", "laku",
            "pendapatan", "revenue", "spk", "pesanan", "faktur", "do", "delivery order",
            "untt", "unit_jual", "deal", "leasing", "cash", "terlaris", "terpopuler",
            "ranking mobil", "model mobil", "tipe mobil", "mobil terlaris"
        ],
        "primary_tables": ["untt_penjualan", "untt_datakendaraan", "untm_tipe", "untt_pesanankendaraan", "glbm_kendaraan", "glbm_customer"],
        "guidelines": [
            "Tabel utama transaksi penjualan unit adalah 'untt_penjualan'.",
            "Wajib memfilter transaksi sah (bukan retur atau batal): untt_penjualan.batal = false AND untt_penjualan.retur = false (kolom batal dan retur bertipe BOOLEAN di PostgreSQL).",
            "Untuk total omzet/nilai uang penjualan gunakan SUM(untt_penjualan.hjakhir) atau SUM(untt_penjualan.hargajual).",
            "Untuk jumlah unit kendaraan terjual gunakan COUNT(DISTINCT untt_penjualan.nomor) atau COUNT(untt_penjualan.nomor).",
            "Kolom tanggal transaksi adalah untt_penjualan.tanggal.",
            "PENTING untuk kueri nama/tipe mobil atau mobil terlaris (misal '5 mobil terlaris'): tabel 'untt_penjualan' TIDAK memiliki kolom 'kode_barang' atau 'nama_barang'. Gunakan relasi 3 tabel: untt_penjualan p JOIN untt_datakendaraan dk ON p.norangka = dk.norangka JOIN untm_tipe t ON dk.kode_tipe = t.kode (kolom nama tipe mobil adalah t.nama). Rumus: SELECT t.nama AS tipe_mobil, COUNT(p.nomor) AS unit_terjual, SUM(p.hjakhir) AS total_omzet FROM untt_penjualan p JOIN untt_datakendaraan dk ON p.norangka = dk.norangka JOIN untm_tipe t ON dk.kode_tipe = t.kode WHERE p.batal = false AND p.retur = false GROUP BY t.nama ORDER BY unit_terjual DESC LIMIT 5.",
            "Relasi ke Surat Pesanan Kendaraan (SPK): untt_penjualan.nomor_pesanan = untt_pesanankendaraan.nomor.",
            "Relasi ke Customer: untt_pesanankendaraan.nomor_customer = glbm_customer.nomor.",
            "PENTING untuk data salesman penjualan: kolom di 'untt_penjualan' adalah 'kode_salesman' (BUKAN 'salesman'). Untuk menampilkan nama salesman, selalu JOIN ke tabel 'untm_salesman': untt_penjualan p JOIN untm_salesman s ON p.kode_salesman = s.kode (kolom nama salesman adalah s.nama). DILARANG menggunakan kolom 'salesman' di untt_penjualan.",
            "Untuk stok unit kendaraan (ready stock di gudang / belum terjual): gunakan tabel fisik 'untt_datakendaraan' dengan filter: (untt_datakendaraan.nopenjualan IS NULL OR untt_datakendaraan.nopenjualan = ''). JANGAN PERNAH gunakan view 'vw_inventorystockunit' karena sangat lambat dan melanggar batas budget perencana query PostgreSQL."
        ]
    },
    {
        "category": "servis_bengkel",
        "title": "Aturan Transaksi Servis, Perawatan, & Bengkel (Aftersales)",
        "keywords": [
            "servis", "service", "bengkel", "perawatan", "perbaikan", "reparasi",
            "wo", "work order", "pk", "perintah kerja", "sa", "service advisor",
            "mekanik", "teknisi", "jasa", "srvt", "general repair", "body paint",
            "unit entry", "bulanan", "tren bulanan", "tren servis"
        ],
        "primary_tables": ["srvt_wo", "srvt_faktur", "srvt_wodetail", "glbm_customer"],
        "guidelines": [
            "Tabel utama transaksi servis/work order bengkel adalah 'srvt_wo' (kolom: nomor, tanggal, nomor_customer, nopolisi, norangka, penerima, nama_foreman, batal, bodypaint, booking).",
            "PENTING omzet/pendapatan servis bengkel: WAJIB memakai tabel faktur servis 'srvt_faktur' dengan rumus SUM(srvt_faktur.grandtotal) dan filter NOT COALESCE(srvt_faktur.batal, false). Relasi work order ke faktur: srvt_faktur.nomor_wo = srvt_wo.nomor. DILARANG memakai kolom estimasi biaya pada 'srvt_wo' sebagai omzet: kolom estimasi itu mati (seluruh baris bernilai 0) sehingga hasilnya selalu 0.",
            "PENTING TANGGAL OMZET SERVIS (standar akuntansi / revenue recognition): periode omzet/pendapatan servis ditentukan oleh TANGGAL FAKTUR servis 'srvt_faktur.tanggal' (bukan 'srvt_wo.tanggal' tanggal buka WO). Filter periode yang benar: srvt_faktur.tanggal >= '2025-01-01' AND srvt_faktur.tanggal < '2026-01-01' (atau EXTRACT(YEAR FROM srvt_faktur.tanggal) = 2025). Meski kueri ikut menampilkan nomor WO/customer/nopolisi dari 'srvt_wo', kolom tanggal yang memfilter omzet TETAP 'srvt_faktur.tanggal'. DILARANG memfilter omzet/pendapatan servis dengan 'srvt_wo.tanggal'; tanggal WO hanya boleh untuk metrik kunjungan/unit entry (COUNT(DISTINCT srvt_wo.nomor)) dan daftar WO, karena terdapat faktur yang tanggalnya jatuh di tahun berbeda dari tanggal WO-nya sehingga angkanya bisa berbeda.",
            "Tabel rincian pekerjaan dan ongkos jasa servis adalah 'srvt_wodetail' (kolom: nomor_wo, nama_tasklist, jasa, part, bahan, kode_mekanik).",
            "Wajib menyaring transaksi work order yang valid (srvt_wo.batal = false).",
            "Untuk menghitung total unit entry / jumlah kunjungan servis gunakan COUNT(DISTINCT srvt_wo.nomor) atau COUNT(DISTINCT srvt_wo.nomor_pkb) agar pengerjaan multi-tasklist pada srvt_wodetail tidak menduplikasi jumlah PKB.",
            "PENTING filter servis berkala kilometer (misal '20.000 KM', '20K', '10.000 KM'): gunakan JOIN srvt_wo w ON w.nomor = d.nomor_wo dengan srvt_wodetail d. Untuk servis 20.000 KM / 20K, WAJIB mengecualikan '120K' dan '220K': ((d.nama_tasklist ILIKE '% 20.000%' OR d.nama_tasklist ILIKE '20.000%' OR d.nama_tasklist ILIKE '% 20K%' OR d.nama_tasklist ILIKE '20K%' OR d.nama_tasklist ILIKE '%(20K)%') AND d.nama_tasklist NOT ILIKE '%120K%' AND d.nama_tasklist NOT ILIKE '%220K%' AND d.nama_tasklist NOT ILIKE '%120.000%' AND d.nama_tasklist NOT ILIKE '%220.000%'). JANGAN gunakan '%20K%' polos tanpa pengecualian.",
            "Relasi WO ke detail: srvt_wo.nomor = srvt_wodetail.nomor_wo.",
            "Relasi WO ke customer: srvt_wo.nomor_customer = glbm_customer.nomor."
        ]
    },
    {
        "category": "komparasi_performa_tahunan",
        "title": "Aturan Komparasi Performa & Tren Operasional Tahunan",
        "keywords": [
            "peforma", "performa", "komparasi", "tahunan", "kinerja", "tren tahunan",
            "performa tahunan", "rekap tahunan", "divisi", "tiap divisi", "antar divisi"
        ],
        "primary_tables": ["untt_penjualan", "srvt_wo", "srvt_faktur", "srvt_wodetail", "srvt_stockparts"],
        "guidelines": [
            "Untuk pertanyaan yang meminta perbandingan performa tahunan atau komparasi antar fungsi/divisi:",
            "  - Sajikan data dalam satu kueri terpadu yang menggabungkan metrik utama per tahun (EXTRACT(YEAR FROM tanggal)).",
            "  - Metrik penjualan unit: dari 'untt_penjualan' (omzet: SUM(hjakhir), unit: COUNT(nomor), filter batal = false AND retur = false).",
            "  - Metrik servis bengkel: omzet servis WAJIB dari 'srvt_faktur' (omzet: SUM(srvt_faktur.grandtotal), unit faktur: COUNT(DISTINCT srvt_faktur.nomor), filter NOT COALESCE(srvt_faktur.batal, false)); kunjungan/unit entry dari 'srvt_wo' (COUNT(srvt_wo.nomor), filter batal = false). JANGAN memakai kolom estimasi biaya pada 'srvt_wo' sebagai omzet (kolom mati, seluruh baris bernilai 0).",
            "  - PENTING periode omzet servis pada rekap/komparasi tahunan: tahun omzet ditentukan TANGGAL FAKTUR 'srvt_faktur.tanggal' (standar akuntansi), BUKAN tanggal WO 'srvt_wo.tanggal'. Jadi pada kueri yang menggabungkan omzet servis dengan kunjungan WO, GROUP BY / filter tahun omzet memakai srvt_faktur.tanggal; COUNT(DISTINCT srvt_wo.nomor) tetap dihitung dari srvt_wo.",
            "  - Metrik suku cadang: dari 'srvt_wodetail' (penjualan part: SUM(part) WHERE part > 0).",
            "Hasil disajikan langsung sebagai satu tabel komparasi tahunan yang rapi dan mudah dibaca."
        ]
    },
    {
        "category": "suku_cadang_inventori",
        "title": "Aturan Sparepart, Suku Cadang, & Inventori Gudang",
        "keywords": [
            "sparepart", "spare part", "suku cadang", "part", "onderdil", "oli",
            "pelumas", "item", "stok", "stock", "inventori", "gudang", "pembelian",
            "invt", "prtt", "partcounter", "pembebananpart"
        ],
        "primary_tables": ["srvm_parts", "srvt_stockparts", "srvt_partcounterfakturdetail", "srvt_wodetail"],
        "guidelines": [
            "Tabel master katalog suku cadang / sparepart adalah 'srvm_parts' (kolom: kode, nama, hargajual, hargabeli, cogs, lokasi, minstock, maxstock, status). Kolom nama suku cadang adalah 'nama' (BUKAN namapart atau nama_part).",
            "Tabel transaksi penjualan sparepart counter adalah 'srvt_partcounterfakturdetail' (kolom: nomor_faktur, kode_parts, qty, harga, subtotal).",
            "Tabel pemakaian suku cadang pada pekerjaan bengkel (Work Order) adalah 'srvt_wodetail' (kolom: part untuk nilai nominal uang sparepart, filter part > 0, dan nama_tasklist untuk nama suku cadang/pekerjaan).",
            "PENTING: Seluruh transaksi penggantian suku cadang saat servis tercatat di 'srvt_wodetail' d JOIN srvt_wo w ON w.nomor = d.nomor_wo (filter w.batal = false AND d.part > 0). Nama suku cadang/item yang diganti adalah 'd.nama_tasklist'. Hitung frekuensi penggantian dengan COUNT(*) GROUP BY d.nama_tasklist. JANGAN gunakan 'srvt_wopartsdetail' karena tabel tersebut kosong di database operasional dan tidak memiliki kolom nama_tasklist.",
            "Tabel stok fisik suku cadang gudang bengkel adalah 'srvt_stockparts' (kolom: kode_parts, stockawal, masuk, keluar, booking, cogs). Rumus menghitung sisa stok fisik sparepart di gudang adalah: stockawal + masuk - keluar (BUKAN kolom saldoakhir).",
            "Untuk menyajikan nama sparepart saat menganalisis stok fisik gudang, hubungkan tabel: srvt_stockparts.kode_parts = srvm_parts.kode."
        ]
    },
    {
        "category": "pelanggan_customer",
        "title": "Aturan Master Data Pelanggan & Customer",
        "keywords": [
            "customer", "pelanggan", "konsumen", "pembeli", "klien",
            "pemilik", "top customer", "loyalitas", "glbm_customer"
        ],
        "primary_tables": ["glbm_customer", "untt_pesanankendaraan", "untt_penjualan"],
        "guidelines": [
            "Tabel master customer adalah 'glbm_customer' (kolom: nomor, nama, kota, telepon, alamat).",
            "PENTING: Tabel 'untt_penjualan' TIDAK memiliki kolom kode_customer langsung.",
            "Untuk menghubungkan penjualan ke customer gunakan alur 2-hop:",
            "  untt_penjualan.nomor_pesanan = untt_pesanankendaraan.nomor",
            "  JOIN untt_pesanankendaraan.nomor_customer = glbm_customer.nomor.",
            "PENTING filter loyalitas / repeat order customer (misal beli lebih dari 1x): DILARANG menggunakan klausa HAVING (ditolak verifier). Gunakan subkueri: SELECT * FROM (SELECT c.nama, COUNT(p.nomor) AS unit_terbeli FROM untt_penjualan p JOIN untt_pesanankendaraan spk ON p.nomor_pesanan = spk.nomor JOIN glbm_customer c ON spk.nomor_customer = c.nomor WHERE p.batal = false AND p.retur = false GROUP BY c.nama) sub WHERE unit_terbeli > 1 ORDER BY unit_terbeli DESC."
        ]
    },
    {
        "category": "periode_waktu",
        "title": "Aturan Periode Musiman & Kalender Akuntansi",
        "keywords": [
            "semester", "kuartal", "quarter", "q1", "q2", "q3", "q4",
            "tahunan", "bulanan", "ytd", "pertumbuhan", "perbandingan"
        ],
        "primary_tables": [],
        "guidelines": [
            "Semester 1 mencakup bulan 1 s/d 6 (EXTRACT(MONTH FROM tanggal) BETWEEN 1 AND 6).",
            "Semester 2 mencakup bulan 7 s/d 12 (EXTRACT(MONTH FROM tanggal) BETWEEN 7 AND 12).",
            "PENTING untuk perbandingan Semester (misal 'Semester 1 vs Semester 2 tahun 2024'): WAJIB kelompokkan berdasarkan semester menggunakan ekspresi CASE: (CASE WHEN EXTRACT(MONTH FROM tanggal) <= 6 THEN 'Semester 1' ELSE 'Semester 2' END) AS periode_semester dalam tahun yang sama. DILARANG membandingkan antar-tahun saat diminta perbandingan semester.",
            "Kuartal 1 (Q1) = bulan 1-3, Kuartal 2 (Q2) = bulan 4-6, Kuartal 3 (Q3) = bulan 7-9, Kuartal 4 (Q4) = bulan 10-12.",
            "Untuk perbandingan tahun gunakan EXTRACT(YEAR FROM tanggal) atau DATE_TRUNC('year', tanggal)."
        ]
    },
    {
        "category": "spk_dan_pemesanan",
        "title": "Aturan Surat Pemesanan Kendaraan (SPK) & Batal SPK",
        "keywords": [
            "spk", "surat pesanan", "taking spk", "batal spk", "outstanding spk",
            "pesanan kendaraan", "booking fee", "untt_pesanankendaraan"
        ],
        "primary_tables": ["untt_pesanankendaraan", "untt_penjualan", "glbm_customer"],
        "guidelines": [
            "Tabel utama SPK / pemesanan kendaraan adalah 'untt_pesanankendaraan'.",
            "Untuk mengambil volume SPK masuk (Taking SPK) gunakan COUNT(untt_pesanankendaraan.nomor).",
            "Untuk SPK Batal filter untt_pesanankendaraan.batal = true.",
            "Untuk SPK Sah / Valid filter untt_pesanankendaraan.batal = false.",
            "Untuk Outstanding SPK (SPK belum terbit faktur jual) gunakan NOT EXISTS atau LEFT JOIN ke untt_penjualan di mana untt_penjualan.nomor IS NULL."
        ]
    },
    {
        "category": "bengkel_gr_bp_dan_sa",
        "title": "Aturan Bengkel GR vs BP & Produktivitas Service Advisor (SA)",
        "keywords": [
            "gr", "general repair", "bp", "body repair", "body paint", "unit entry",
            "sa", "service advisor", "batal wo", "faktur servis", "srvt_wo"
        ],
        "primary_tables": ["srvt_wo", "srvt_wodetail"],
        "guidelines": [
            "Unit entry mengukur jumlah unit kendaraan masuk servis: COUNT(srvt_wo.nomor).",
            "Tipe servis dipilah melalui jenis/kategori WO (kolom srvt_wo.bodypaint = false untuk General Repair / GR, srvt_wo.bodypaint = true untuk Body & Paint / BP). Untuk komparasi BP vs GR, gunakan: (CASE WHEN w.bodypaint = true THEN 'Body & Paint (BP)' ELSE 'General Repair (GR)' END) AS jenis_servis, dengan pendapatan riil dihitung dari srvt_wodetail d: COALESCE(SUM(d.jasa + d.part + d.bahan), 0) dan unit entry: COUNT(DISTINCT w.nomor) dari srvt_wo w JOIN srvt_wodetail d ON w.nomor = d.nomor_wo WHERE w.batal = false. DILARANG membandingkan antar-tahun saat diminta komparasi BP vs GR.",
            "Produktivitas Service Advisor (SA) dikelompokkan berdasarkan kolom srvt_wo.penerima.",
            "Batal Work Order (WO) diidentifikasi dengan srvt_wo.batal = true (atau srvt_wo.batal = false untuk WO sah).",
            "Rata-rata revenue per faktur servis dihitung dari tabel 'srvt_faktur': SUM(srvt_faktur.grandtotal) / COUNT(srvt_faktur.nomor) dengan filter NOT COALESCE(srvt_faktur.batal, false). Periode (tahun/bulan) rata-rata revenue ini memakai TANGGAL FAKTUR 'srvt_faktur.tanggal', bukan tanggal WO 'srvt_wo.tanggal'."
        ]
    },
    {
        "category": "ar_ap_aging_keuangan",
        "title": "Aturan Piutang (AR), Hutang (AP), dan Margin Profit Dealer",
        "keywords": [
            "ar", "piutang", "aging", "leasing", "ar leasing", "ar tunai",
            "ap", "hutang", "supplier", "hpp", "profit", "diskon", "discount", "margin", "laba"
        ],
        "primary_tables": ["untt_penjualan", "untt_pembelian", "untt_piutang", "untt_hutang"],
        "guidelines": [
            "PENTING Perhitungan Profit / Margin / Laba Kotor Penjualan Unit: tabel 'untt_penjualan' TIDAK memiliki kolom 'hpp' atau 'harga_beli'. Harga Pokok Penjualan (HPP) kendaraan tersimpan di tabel 'untt_pembelian b' pada kolom 'b.hpunit', dihubungkan via nomor rangka: untt_penjualan p JOIN untt_pembelian b ON p.norangka = b.norangka. Laba kotor dihitung dengan: SUM(p.hjakhir - b.hpunit).",
            "Dampak Diskon Penjualan Unit dihitung dari kolom untt_penjualan.diskon.",
            "AR Leasing mengukur piutang ke institusi pembiayaan rekanan (Leasing A, B, C) via tabel 'untt_piutang'.",
            "AP (Account Payable) mengukur hutang dealer via tabel 'untt_hutang' atau 'untt_pembelian'."
        ]
    }
]


def deteksi_konteks_domain(question: str) -> list[dict]:
    """Deteksi kategori dan aturan domain otomotif yang cocok dengan pertanyaan pengguna."""
    q_lower = question.lower()
    matched = []

    for rule in AUTOMOTIVE_DOMAIN_RULES:
        is_match = False
        for kw in rule["keywords"]:
            pattern = r'\b' + re.escape(kw) + r'\b'
            if re.search(pattern, q_lower):
                is_match = True
                break

        if is_match:
            matched.append(rule)

    if not matched:
        matched.append(AUTOMOTIVE_DOMAIN_RULES[0])

    return matched


def susun_instruksi_domain(matched_rules: list[dict]) -> str:
    """Susun teks panduan domain otomotif untuk diinjeksikan ke prompt Vanna AI."""
    lines = ["=== DOMAIN BUSINESS RULES & SCHEMA CONVENTIONS (AUTOMOTIVE DMS) ==="]
    
    for rule in matched_rules:
        lines.append(f"[{rule['title']}]")
        for g in rule["guidelines"]:
            lines.append(f"- {g}")
        lines.append("")

    return "\n".join(lines).strip()


def ambil_semua_aturan_thesaurus() -> list[dict]:
    """Ambil seluruh aturan domain untuk disimpan ke database vektor tenant_vector_kb."""
    entries = []
    for rule in AUTOMOTIVE_DOMAIN_RULES:
        content = f"Domain: Automotive DMS\nTitle: {rule['title']}\n"
        content += "Keywords: " + ", ".join(rule["keywords"]) + "\n"
        content += "Rules:\n" + "\n".join(f"- {g}" for g in rule["guidelines"])
        
        entries.append({
            "category": rule["category"],
            "title": rule["title"],
            "content": content.strip(),
            "tables": rule["primary_tables"]
        })
    return entries
