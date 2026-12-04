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
        "weak_keywords": ["omzet", "unit", "mobil", "pendapatan", "revenue", "pesanan", "faktur", "do",
                          "delivery order", "deal", "leasing", "cash"],
        "primary_tables": ["untt_penjualan", "untt_datakendaraan", "untm_tipe", "untt_pesanankendaraan", "glbm_kendaraan", "glbm_customer"],
        "guidelines": [
            "Tabel utama transaksi penjualan unit adalah 'untt_penjualan'.",
            "Wajib memfilter transaksi sah (bukan retur atau batal): untt_penjualan.batal = false AND untt_penjualan.retur = false (kolom batal dan retur bertipe BOOLEAN di PostgreSQL).",
            "Untuk nilai akhir faktur penjualan gunakan SUM(untt_penjualan.hjakhir). Harga unit, DPP, PPN dan diskon adalah ukuran berbeda, ikuti ukuran yang diminta tanpa menganggap kolom alternatif tersedia.",
            "Untuk jumlah unit kendaraan terjual gunakan COUNT(DISTINCT untt_penjualan.nomor) atau COUNT(untt_penjualan.nomor).",
            "Kolom tanggal transaksi adalah untt_penjualan.tanggal.",
            "Periksa kardinalitas JOIN nomor rangka dan nomor transaksi. PK transaksi/kendaraan dapat komposit, bukan norangka saja. Pertahankan transaksi tanpa pemetaan dengan LEFT JOIN, jangan menggandakan nominal bila target memiliki beberapa pasangan. Kunci harus mengikuti skema, sumber laporan dan scope cabang.",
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
        "weak_keywords": ["bulanan", "tren bulanan", "jasa"],
        "primary_tables": ["srvt_wo", "srvt_faktur", "srvt_fakturdetail", "srvt_wodetail", "glbm_customer"],
        "guidelines": [
            "Tabel utama transaksi servis/work order bengkel adalah 'srvt_wo' (kolom: nomor, tanggal, nomor_customer, nopolisi, norangka, penerima, nama_foreman, batal, bodypaint, booking).",
            "Nilai total faktur servis memakai SUM(srvt_faktur.grandtotal), filter NOT COALESCE(srvt_faktur.batal, false). Relasi work order ke faktur: srvt_faktur.nomor_wo = srvt_wo.nomor. Komponen pendapatan jasa memakai total_jasa, bukan grandtotal. Estimasi biaya WO adalah ukuran estimasi, bukan faktur atau pendapatan terealisasi. Nilai nol pada snapshot lokal tidak membuktikan selalu nol pada semua tenant/waktu.",
            "Tabel rincian pekerjaan dan ongkos jasa servis adalah 'srvt_wodetail' (kolom: nomor_wo, nama_tasklist, jasa, part, bahan, kode_mekanik).",
            "Wajib menyaring transaksi work order yang valid (srvt_wo.batal = false).",
            "Untuk menghitung unit entry / kunjungan gunakan COUNT(DISTINCT srvt_wo.nomor) pada scope nomor WO yang unik agar banyak tasklist tidak menduplikasi PKB. Jika nomor tidak unik antar-cabang, gunakan identitas WO yang terbukti pada skema, bukan kolom rekaan.",
            "PENTING filter servis berkala kilometer (misal '20.000 KM', '20K', '10.000 KM'): gunakan JOIN srvt_wo w ON w.nomor = d.nomor_wo dengan srvt_wodetail d. Untuk servis 20.000 KM / 20K, WAJIB mengecualikan '120K' dan '220K': ((d.nama_tasklist ILIKE '% 20.000%' OR d.nama_tasklist ILIKE '20.000%' OR d.nama_tasklist ILIKE '% 20K%' OR d.nama_tasklist ILIKE '20K%' OR d.nama_tasklist ILIKE '%(20K)%') AND d.nama_tasklist NOT ILIKE '%120K%' AND d.nama_tasklist NOT ILIKE '%220K%' AND d.nama_tasklist NOT ILIKE '%120.000%' AND d.nama_tasklist NOT ILIKE '%220.000%'). JANGAN gunakan '%20K%' polos tanpa pengecualian.",
            "Relasi WO ke detail: srvt_wo.nomor = srvt_wodetail.nomor_wo.",
            "Relasi WO ke customer: srvt_wo.nomor_customer = glbm_customer.nomor.",
            "Untuk rincian servis per mekanik, bila skema menyediakan kolomnya gunakan srvt_fakturdetail.kode_mechanic / nama_mechanic dan relasikan srvt_fakturdetail.nomor_faktur = srvt_faktur.nomor. Jika tabel master mekanik tersedia dan kodenya cocok, keluarkan serta GROUP BY kode dan nama master bersama-sama agar mekanik bernama sama tidak tergabung. Jangan GROUP BY nama_mechanic/nama_mekanik dari tabel detail transaksi saat master tersedia: variasi ejaan transaksi dapat memecah satu mekanik menjadi beberapa baris. Saring faktur batal dan tahun melalui srvt_faktur, lalu hitung kunjungan dengan COUNT(DISTINCT srvt_faktur.nomor_wo) agar banyak baris pekerjaan tidak menggandakan jumlah servis.",
            "JANGAN menganggap srvt_wo.nama_foreman, srvt_faktur.nama_foreman, kode_foreman, atau nama penerima sebagai mekanik. Foreman dan Service Advisor adalah dimensi berbeda. Jika kode/nama mekanik transaksi tidak terisi atau tidak terpetakan, nyatakan rincian mekanik tidak tersedia; jangan ganti dengan foreman atau total keseluruhan."
        ]
    },
    {
        "category": "komparasi_performa_tahunan",
        "title": "Aturan Komparasi Performa & Tren Operasional Tahunan",
        "keywords": [
            "peforma", "performa", "komparasi", "tahunan", "kinerja", "tren tahunan",
            "performa tahunan", "rekap tahunan", "divisi", "tiap divisi", "antar divisi"
        ],
        "weak_keywords": ["tahunan", "kinerja", "tren tahunan", "rekap tahunan"],
        "primary_tables": ["untt_penjualan", "srvt_wo", "srvt_faktur", "srvt_wodetail", "srvt_stockparts"],
        "guidelines": [
            "Untuk pertanyaan yang meminta perbandingan performa tahunan atau komparasi antar fungsi/divisi:",
            "  - Sajikan data dalam satu kueri terpadu yang menggabungkan metrik utama per tahun (EXTRACT(YEAR FROM tanggal)).",
            "  - Metrik penjualan unit: dari 'untt_penjualan' (omzet: SUM(hjakhir), unit: COUNT(nomor), filter batal = false AND retur = false).",
            "  - Metrik servis: nilai faktur dari 'srvt_faktur' (SUM(srvt_faktur.grandtotal), jumlah faktur: COUNT(srvt_faktur.nomor), filter NOT COALESCE(srvt_faktur.batal, false)); kunjungan dari 'srvt_wo' dengan tanggal WO. Estimasi WO bukan nilai faktur. Agregasikan metrik terpisah menurut tanggal sumber sebelum JOIN.",
            "  - Detail suku cadang pada faktur memakai srvt_fakturdetail jenis=1 dan master srvm_parts bila tersedia. Part detail WO adalah komponen pekerjaan, bukan lini yang otomatis terpisah dari faktur. Jangan menghitung parts dua kali dengan menambahkan komponen pada total faktur yang sudah mencakupnya. Untuk total dealer pastikan sumber tidak tumpang tindih atau minta definisi total yang spesifik.",
            "Hasil disajikan langsung sebagai satu tabel komparasi tahunan yang rapi dan mudah dibaca."
        ]
    },
    {
        "category": "pembelian_unit",
        "title": "Aturan Transaksi Pembelian Unit Kendaraan",
        "keywords": ["pembelian", "beli", "dibeli", "membeli", "purchase", "pembelian unit", "untt_pembelian"],
        "weak_keywords": ["beli", "dibeli", "membeli"],
        "primary_tables": ["untt_pembelian", "untt_datakendaraan", "untm_tipe"],
        "guidelines": [
            "Tabel transaksi pembelian unit kendaraan adalah 'untt_pembelian'. Kolom tanggal, nilai, dan status "
            "batal/retur mengikuti skema efektif dan definisi KB cabang.",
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
        "weak_keywords": ["pembelian", "item", "stok", "stock", "inventori", "gudang"],
        "primary_tables": ["srvm_parts", "srvt_stockparts", "srvt_faktur", "srvt_fakturdetail", "srvt_partcounterfakturdetail", "srvt_wodetail"],
        "guidelines": [
            "Tabel master katalog suku cadang / sparepart adalah 'srvm_parts' (kolom: kode, nama, hargajual, hargabeli, cogs, lokasi, minstock, maxstock, status). Kolom nama suku cadang adalah 'nama' (BUKAN namapart atau nama_part).",
            "Tabel transaksi penjualan sparepart counter adalah 'srvt_partcounterfakturdetail' (kolom: nomor_faktur, kode_parts, qty, harga, subtotal).",
            "Part pada srvt_wodetail adalah nilai moneter komponen pekerjaan. nama_tasklist menjelaskan pekerjaan/keluhan, bukan identitas pasti suku cadang; jangan melabeli pekerjaan sebagai produk.",
            "Untuk rincian/ranking parts faktur servis, view laporan lokal memakai srvt_fakturdetail jenis=1, kode_referensi sebagai kode parts, nomor_faktur ke srvt_faktur.nomor dan master srvm_parts kode/nama. Ukur qty atau subtotal sesuai permintaan, tanggal/status dari faktur. Cocokkan sumber, kunci cabang/komposit dan kardinalitas pada skema tenant. Jika relasi parts belum tersedia, jelaskan kekurangan bukti tanpa mengganti dengan pekerjaan.",
            "Tabel stok fisik suku cadang gudang bengkel adalah 'srvt_stockparts' (kolom: kode_parts, stockawal, masuk, keluar, booking, cogs). Rumus menghitung sisa stok fisik sparepart di gudang adalah: stockawal + masuk - keluar (BUKAN kolom saldoakhir).",
            "Stok adalah snapshot per periode dan lokasi/cabang, jangan dijumlah lintas periode. Pertahankan periode yang diminta; untuk stok terkini gunakan snapshot terakhir yang tersedia pada scope lokasi/cabang dan ungkapkan periode data tersebut.",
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
        "weak_keywords": ["pembeli", "pemilik"],
        "primary_tables": ["glbm_customer", "untt_pesanankendaraan", "untt_penjualan"],
        "guidelines": [
            "Tabel master customer adalah 'glbm_customer' (kolom: nomor, nama, kota, alamat). Kolom kontak hanya dipilih dari skema efektif bila dibutuhkan pengguna.",
            "PENTING: Tabel 'untt_penjualan' TIDAK memiliki kolom kode_customer langsung.",
            "Untuk menghubungkan penjualan ke customer gunakan alur 2-hop:",
            "  untt_penjualan.nomor_pesanan = untt_pesanankendaraan.nomor",
            "  JOIN untt_pesanankendaraan.nomor_customer = glbm_customer.nomor.",
            "Untuk repeat order gunakan HAVING COUNT(p.nomor) > 1 setelah GROUP BY c.nomor, c.nama. Jangan gabungkan pelanggan berbeda karena nama sama. Ranking unit memakai jumlah unit, ranking nominal memakai uang; top customer tanpa ukuran membutuhkan klarifikasi. HAVING/EXISTS didukung verifier dengan tabel/kolom pada skema efektif."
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
            "Outstanding SPK standar lokal: SPK non-batal dengan COALESCE(jumlahpenjualan,0)=0. Untuk belum memiliki faktur valid periksa penjualan non-batal dan non-retur melalui nomor_pesanan. Tidak ada faktur apa pun berbeda dari tidak ada faktur valid. SPK terpenuhi sebagian membutuhkan ukuran sisa jumlah, bukan boolean ada faktur; ikuti definisi yang diminta."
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
            "Pemetaan kategori GR vs BP BELUM terverifikasi. Jangan menafsirkan srvt_wo.jenisservice atau bodypaint sebagai label GR/BP sampai mapping disahkan. Jika pemetaan sudah dikonfirmasi, nilai dari srvt_wodetail (SUM(jasa + part + bahan)) hanya boleh disebut nilai komponen detail pekerjaan, bukan omzet faktur. Omzet resmi servis tetap SUM(srvt_faktur.grandtotal) dengan tanggal faktur dan filter faktur non-batal; agregasikan terpisah dari detail agar tidak terjadi penggandaan. Unit entry dihitung terpisah dengan COUNT(DISTINCT srvt_wo.nomor) dan tanggal WO. Jangan membandingkan antar-tahun saat yang diminta hanya komparasi kategori GR vs BP.",
            "Produktivitas Service Advisor (SA) dikelompokkan berdasarkan kolom srvt_wo.penerima.",
            "Batal Work Order (WO) diidentifikasi dengan srvt_wo.batal = true (atau srvt_wo.batal = false untuk WO sah).",
            "Rata-rata revenue per faktur servis dihitung dari tabel 'srvt_faktur': SUM(srvt_faktur.grandtotal) / COUNT(srvt_faktur.nomor) dengan filter NOT COALESCE(srvt_faktur.batal, false)."
        ]
    },
    {
        "category": "ar_ap_aging_keuangan",
        "title": "Aturan Piutang (AR), Hutang (AP), dan Margin Profit Dealer",
        "keywords": [
            "ar", "piutang", "aging", "leasing", "ar leasing", "ar tunai",
            "ap", "hutang", "supplier", "hpp", "profit", "diskon", "discount", "margin", "laba"
        ],
        "weak_keywords": ["diskon", "discount", "leasing"],
        "primary_tables": ["untt_penjualan", "untt_pembelian", "untt_piutang", "untt_hutang"],
        "guidelines": [
            "Definisi laba unit harus menyebut sumber/dasar nilai: komponen labaunit vw_detailprofit memakai hjdpp-hjaccessories-hpdpp, dashboard memakai hjdpp-hpdpp. hpunit pembelian adalah nilai bruto, bukan otomatis HPP akuntansi. Jangan memilih rumus tanpa bukti atau menyebut selisih bruto jual/beli sebagai laba resmi. Gunakan sumber laporan yang dipilih atau minta klarifikasi spesifik bila kebijakan pajak/retur belum tersedia. Periksa kardinalitas dan kelengkapan pasangan biaya sebelum JOIN norangka.",
            "Dampak Diskon Penjualan Unit dihitung dari kolom untt_penjualan.diskon.",
            "AR Leasing memakai identitas pembiayaan nyata dari skema/master cabang. Bank kosong tidak membuktikan tunai; jangan memakai nama leasing dummy. Arti kode harus berasal dari mapping terkonfirmasi.",
            "AP (Account Payable) mengukur hutang dealer via tabel 'untt_hutang' atau 'untt_pembelian'."
        ]
    }
]


def deteksi_konteks_domain(question: str) -> list[dict]:
    """Deteksi kategori dan aturan domain otomotif yang cocok dengan pertanyaan pengguna."""
    q_lower = question.lower()
    kuat, lemah = [], []
    for rule in AUTOMOTIVE_DOMAIN_RULES:
        lemah_rule = rule.get("weak_keywords", [])
        cocok = [kw for kw in rule["keywords"] + lemah_rule if _cocok(kw, q_lower)]
        if not cocok:
            continue
        # Kata umum (weak_keywords, mis. "faktur", "unit", "pembelian" bagi suku cadang) muncul di banyak domain.
        # Domain yang cocok hanya lewat kata lemah dibuang bila ada domain lain yang cocok lewat kata kuat:
        # "faktur servis" adalah servis, bukan juga penjualan unit; "pembelian unit" bukan penjualan dan suku
        # cadang. Bila semua kecocokan lemah, semuanya dipertahankan seperti sebelumnya.
        (kuat if any(kw not in lemah_rule for kw in cocok) else lemah).append(rule)
    matched = kuat or lemah
    if not matched:
        matched = [AUTOMOTIVE_DOMAIN_RULES[0]]
    return matched


def _cocok(kata: str, teks: str) -> bool:
    return bool(re.search(r'\b' + re.escape(kata) + r'\b', teks))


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
