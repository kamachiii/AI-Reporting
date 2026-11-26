"""KB context POC Vanna - M6: ekstraksi KB lengkap dari mesin custom.

FILE INI DIHASILKAN OTOMATIS oleh `_gen_kb_context.py`. Jangan diedit manual;
jalankan ulang generator bila mesin custom / KB global berubah.

Sumber (semua read-only, mesin custom tidak diubah):
  1. `app/services/automotive_thesaurus.py`  -> seluruh aturan domain (semua kategori)
  2. `global_knowledge_base` (core DB)       -> skema tabel kunci, aturan, contoh SQL approved
  3. `app/services/schema_mapper.py`         -> kategori prefix tabel ERP Otobitz
  4. `inspect_kb.py` golden set              -> 8 query, dijalankan ulang di DB clone
  5. Verifikasi langsung ke DB clone `poc_vanna_tenant` (ground truth angka)

Modul ini SENGAJA mandiri (hanya stdlib) supaya bisa diimpor dari skrip POC mandiri
tanpa menarik dependensi `app` / asyncpg.

Pemakaian:
    from kb_context import ambil_kb_relevan, susun_teks_kb
    teks = susun_teks_kb(ambil_kb_relevan("berapa total penjualan 2025"))
"""

from __future__ import annotations

import re
from typing import Any, Iterable

MAKS_ITEM_DEFAULT = 40


# ==========================================================================
# 1. ATURAN DOMAIN - seluruh guideline automotive_thesaurus.py (satu item per aturan)
# ==========================================================================
KB_ATURAN_DOMAIN: list[dict[str, Any]] = [
    {
        "id": "AD-penjualan_unit-01",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Penjualan Unit Kendaraan / Mobil (§1)",
        "isi": "Tabel utama transaksi penjualan unit adalah 'untt_penjualan'.",
        "kata_kunci": ["omzet", "penjualan", "sales", "unit", "mobil", "terjual", "laku", "pendapatan", "revenue", "spk", "pesanan", "faktur", "do", "delivery order", "untt", "unit_jual", "deal", "leasing", "cash", "terlaris", "terpopuler", "ranking mobil", "model mobil", "tipe mobil", "mobil terlaris"],
        "tabel": ["untt_penjualan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[penjualan_unit]",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "AD-penjualan_unit-02",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Penjualan Unit Kendaraan / Mobil (§2)",
        "isi": "Wajib memfilter transaksi sah (bukan retur atau batal): untt_penjualan.batal = false AND untt_penjualan.retur = false (kolom batal dan retur bertipe BOOLEAN di PostgreSQL).",
        "kata_kunci": ["omzet", "penjualan", "sales", "unit", "mobil", "terjual", "laku", "pendapatan", "revenue", "spk", "pesanan", "faktur", "do", "delivery order", "untt", "unit_jual", "deal", "leasing", "cash", "terlaris", "terpopuler", "ranking mobil", "model mobil", "tipe mobil", "mobil terlaris"],
        "tabel": ["untt_penjualan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[penjualan_unit]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-penjualan_unit-03",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Penjualan Unit Kendaraan / Mobil (§3)",
        "isi": "Untuk nilai akhir faktur penjualan gunakan SUM(untt_penjualan.hjakhir). Harga unit, DPP, PPN dan diskon adalah ukuran berbeda, ikuti ukuran yang diminta tanpa menganggap kolom alternatif tersedia.",
        "kata_kunci": ["omzet", "penjualan", "sales", "unit", "mobil", "terjual", "laku", "pendapatan", "revenue", "spk", "pesanan", "faktur", "do", "delivery order", "untt", "unit_jual", "deal", "leasing", "cash", "terlaris", "terpopuler", "ranking mobil", "model mobil", "tipe mobil", "mobil terlaris"],
        "tabel": ["untt_penjualan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[penjualan_unit]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-penjualan_unit-04",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Penjualan Unit Kendaraan / Mobil (§4)",
        "isi": "Untuk jumlah unit kendaraan terjual gunakan COUNT(DISTINCT untt_penjualan.nomor) atau COUNT(untt_penjualan.nomor).",
        "kata_kunci": ["omzet", "penjualan", "sales", "unit", "mobil", "terjual", "laku", "pendapatan", "revenue", "spk", "pesanan", "faktur", "do", "delivery order", "untt", "unit_jual", "deal", "leasing", "cash", "terlaris", "terpopuler", "ranking mobil", "model mobil", "tipe mobil", "mobil terlaris"],
        "tabel": ["untt_penjualan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[penjualan_unit]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-penjualan_unit-05",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Penjualan Unit Kendaraan / Mobil (§5)",
        "isi": "Kolom tanggal transaksi adalah untt_penjualan.tanggal.",
        "kata_kunci": ["omzet", "penjualan", "sales", "unit", "mobil", "terjual", "laku", "pendapatan", "revenue", "spk", "pesanan", "faktur", "do", "delivery order", "untt", "unit_jual", "deal", "leasing", "cash", "terlaris", "terpopuler", "ranking mobil", "model mobil", "tipe mobil", "mobil terlaris"],
        "tabel": ["untt_penjualan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[penjualan_unit]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-penjualan_unit-06",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Penjualan Unit Kendaraan / Mobil (§6)",
        "isi": "Periksa kardinalitas JOIN nomor rangka dan nomor transaksi. PK transaksi/kendaraan dapat komposit, bukan norangka saja. Pertahankan transaksi tanpa pemetaan dengan LEFT JOIN, jangan menggandakan nominal bila target memiliki beberapa pasangan. Kunci harus mengikuti skema, sumber laporan dan scope cabang.",
        "kata_kunci": ["omzet", "penjualan", "sales", "unit", "mobil", "terjual", "laku", "pendapatan", "revenue", "spk", "pesanan", "faktur", "do", "delivery order", "untt", "unit_jual", "deal", "leasing", "cash", "terlaris", "terpopuler", "ranking mobil", "model mobil", "tipe mobil", "mobil terlaris"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[penjualan_unit]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-penjualan_unit-07",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Penjualan Unit Kendaraan / Mobil (§7)",
        "isi": "PENTING untuk kueri nama/tipe mobil atau mobil terlaris (misal '5 mobil terlaris'): tabel 'untt_penjualan' TIDAK memiliki kolom 'kode_barang' atau 'nama_barang'. Gunakan relasi 3 tabel: untt_penjualan p JOIN untt_datakendaraan dk ON p.norangka = dk.norangka JOIN untm_tipe t ON dk.kode_tipe = t.kode (kolom nama tipe mobil adalah t.nama). Rumus: SELECT t.nama AS tipe_mobil, COUNT(p.nomor) AS unit_terjual, SUM(p.hjakhir) AS total_omzet FROM untt_penjualan p JOIN untt_datakendaraan dk ON p.norangka = dk.norangka JOIN untm_tipe t ON dk.kode_tipe = t.kode WHERE p.batal = false AND p.retur = false GROUP BY t.nama ORDER BY unit_terjual DESC LIMIT 5.",
        "kata_kunci": ["omzet", "penjualan", "sales", "unit", "mobil", "terjual", "laku", "pendapatan", "revenue", "spk", "pesanan", "faktur", "do", "delivery order", "untt", "unit_jual", "deal", "leasing", "cash", "terlaris", "terpopuler", "ranking mobil", "model mobil", "tipe mobil", "mobil terlaris"],
        "tabel": ["untt_penjualan", "untt_datakendaraan", "untm_tipe"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[penjualan_unit]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-penjualan_unit-08",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Penjualan Unit Kendaraan / Mobil (§8)",
        "isi": "Relasi ke Surat Pesanan Kendaraan (SPK): untt_penjualan.nomor_pesanan = untt_pesanankendaraan.nomor.",
        "kata_kunci": ["omzet", "penjualan", "sales", "unit", "mobil", "terjual", "laku", "pendapatan", "revenue", "spk", "pesanan", "faktur", "do", "delivery order", "untt", "unit_jual", "deal", "leasing", "cash", "terlaris", "terpopuler", "ranking mobil", "model mobil", "tipe mobil", "mobil terlaris"],
        "tabel": ["untt_penjualan", "untt_pesanankendaraan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[penjualan_unit]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-penjualan_unit-09",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Penjualan Unit Kendaraan / Mobil (§9)",
        "isi": "Relasi ke Customer: untt_pesanankendaraan.nomor_customer = glbm_customer.nomor.",
        "kata_kunci": ["omzet", "penjualan", "sales", "unit", "mobil", "terjual", "laku", "pendapatan", "revenue", "spk", "pesanan", "faktur", "do", "delivery order", "untt", "unit_jual", "deal", "leasing", "cash", "terlaris", "terpopuler", "ranking mobil", "model mobil", "tipe mobil", "mobil terlaris"],
        "tabel": ["untt_pesanankendaraan", "glbm_customer"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[penjualan_unit]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-penjualan_unit-10",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Penjualan Unit Kendaraan / Mobil (§10)",
        "isi": "PENTING untuk data salesman penjualan: kolom di 'untt_penjualan' adalah 'kode_salesman' (BUKAN 'salesman'). Untuk menampilkan nama salesman, selalu JOIN ke tabel 'untm_salesman': untt_penjualan p JOIN untm_salesman s ON p.kode_salesman = s.kode (kolom nama salesman adalah s.nama). DILARANG menggunakan kolom 'salesman' di untt_penjualan.",
        "kata_kunci": ["omzet", "penjualan", "sales", "unit", "mobil", "terjual", "laku", "pendapatan", "revenue", "spk", "pesanan", "faktur", "do", "delivery order", "untt", "unit_jual", "deal", "leasing", "cash", "terlaris", "terpopuler", "ranking mobil", "model mobil", "tipe mobil", "mobil terlaris"],
        "tabel": ["untt_penjualan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[penjualan_unit]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-penjualan_unit-11",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Penjualan Unit Kendaraan / Mobil (§11)",
        "isi": "Untuk stok unit kendaraan (ready stock di gudang / belum terjual): gunakan tabel fisik 'untt_datakendaraan' dengan filter: (untt_datakendaraan.nopenjualan IS NULL OR untt_datakendaraan.nopenjualan = ''). JANGAN PERNAH gunakan view 'vw_inventorystockunit' karena sangat lambat dan melanggar batas budget perencana query PostgreSQL.",
        "kata_kunci": ["omzet", "penjualan", "sales", "unit", "mobil", "terjual", "laku", "pendapatan", "revenue", "spk", "pesanan", "faktur", "do", "delivery order", "untt", "unit_jual", "deal", "leasing", "cash", "terlaris", "terpopuler", "ranking mobil", "model mobil", "tipe mobil", "mobil terlaris"],
        "tabel": ["untt_datakendaraan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[penjualan_unit]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-servis_bengkel-01",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Servis, Perawatan, & Bengkel (Aftersales) (§1)",
        "isi": "Tabel utama transaksi servis/work order bengkel adalah 'srvt_wo' (kolom: nomor, tanggal, nomor_customer, nopolisi, norangka, penerima, nama_foreman, batal, bodypaint, booking).",
        "kata_kunci": ["servis", "service", "bengkel", "perawatan", "perbaikan", "reparasi", "wo", "work order", "pk", "perintah kerja", "sa", "service advisor", "mekanik", "teknisi", "jasa", "srvt", "general repair", "body paint", "unit entry", "bulanan", "tren bulanan", "tren servis"],
        "tabel": ["srvt_wo"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[servis_bengkel]",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "AD-servis_bengkel-02",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Servis, Perawatan, & Bengkel (Aftersales) (§2)",
        "isi": "Nilai total faktur servis memakai SUM(srvt_faktur.grandtotal), filter NOT COALESCE(srvt_faktur.batal, false). Relasi work order ke faktur: srvt_faktur.nomor_wo = srvt_wo.nomor. Komponen pendapatan jasa memakai total_jasa, bukan grandtotal. Estimasi biaya WO adalah ukuran estimasi, bukan faktur atau pendapatan terealisasi. Nilai nol pada snapshot lokal tidak membuktikan selalu nol pada semua tenant/waktu.",
        "kata_kunci": ["servis", "service", "bengkel", "perawatan", "perbaikan", "reparasi", "wo", "work order", "pk", "perintah kerja", "sa", "service advisor", "mekanik", "teknisi", "jasa", "srvt", "general repair", "body paint", "unit entry", "bulanan", "tren bulanan", "tren servis"],
        "tabel": ["srvt_wo", "srvt_faktur"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[servis_bengkel]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-servis_bengkel-03",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Servis, Perawatan, & Bengkel (Aftersales) (§3)",
        "isi": "Tabel rincian pekerjaan dan ongkos jasa servis adalah 'srvt_wodetail' (kolom: nomor_wo, nama_tasklist, jasa, part, bahan, kode_mekanik).",
        "kata_kunci": ["servis", "service", "bengkel", "perawatan", "perbaikan", "reparasi", "wo", "work order", "pk", "perintah kerja", "sa", "service advisor", "mekanik", "teknisi", "jasa", "srvt", "general repair", "body paint", "unit entry", "bulanan", "tren bulanan", "tren servis"],
        "tabel": ["srvt_wo", "srvt_wodetail"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[servis_bengkel]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-servis_bengkel-04",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Servis, Perawatan, & Bengkel (Aftersales) (§4)",
        "isi": "Wajib menyaring transaksi work order yang valid (srvt_wo.batal = false).",
        "kata_kunci": ["servis", "service", "bengkel", "perawatan", "perbaikan", "reparasi", "wo", "work order", "pk", "perintah kerja", "sa", "service advisor", "mekanik", "teknisi", "jasa", "srvt", "general repair", "body paint", "unit entry", "bulanan", "tren bulanan", "tren servis"],
        "tabel": ["srvt_wo"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[servis_bengkel]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-servis_bengkel-05",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Servis, Perawatan, & Bengkel (Aftersales) (§5)",
        "isi": "Untuk menghitung unit entry / kunjungan gunakan COUNT(DISTINCT srvt_wo.nomor) pada scope nomor WO yang unik agar banyak tasklist tidak menduplikasi PKB. Jika nomor tidak unik antar-cabang, gunakan identitas WO yang terbukti pada skema, bukan kolom rekaan.",
        "kata_kunci": ["servis", "service", "bengkel", "perawatan", "perbaikan", "reparasi", "wo", "work order", "pk", "perintah kerja", "sa", "service advisor", "mekanik", "teknisi", "jasa", "srvt", "general repair", "body paint", "unit entry", "bulanan", "tren bulanan", "tren servis"],
        "tabel": ["srvt_wo"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[servis_bengkel]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-servis_bengkel-06",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Servis, Perawatan, & Bengkel (Aftersales) (§6)",
        "isi": "PENTING filter servis berkala kilometer (misal '20.000 KM', '20K', '10.000 KM'): gunakan JOIN srvt_wo w ON w.nomor = d.nomor_wo dengan srvt_wodetail d. Untuk servis 20.000 KM / 20K, WAJIB mengecualikan '120K' dan '220K': ((d.nama_tasklist ILIKE '% 20.000%' OR d.nama_tasklist ILIKE '20.000%' OR d.nama_tasklist ILIKE '% 20K%' OR d.nama_tasklist ILIKE '20K%' OR d.nama_tasklist ILIKE '%(20K)%') AND d.nama_tasklist NOT ILIKE '%120K%' AND d.nama_tasklist NOT ILIKE '%220K%' AND d.nama_tasklist NOT ILIKE '%120.000%' AND d.nama_tasklist NOT ILIKE '%220.000%'). JANGAN gunakan '%20K%' polos tanpa pengecualian.",
        "kata_kunci": ["servis", "service", "bengkel", "perawatan", "perbaikan", "reparasi", "wo", "work order", "pk", "perintah kerja", "sa", "service advisor", "mekanik", "teknisi", "jasa", "srvt", "general repair", "body paint", "unit entry", "bulanan", "tren bulanan", "tren servis"],
        "tabel": ["srvt_wo", "srvt_wodetail"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[servis_bengkel]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-servis_bengkel-07",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Servis, Perawatan, & Bengkel (Aftersales) (§7)",
        "isi": "Relasi WO ke detail: srvt_wo.nomor = srvt_wodetail.nomor_wo.",
        "kata_kunci": ["servis", "service", "bengkel", "perawatan", "perbaikan", "reparasi", "wo", "work order", "pk", "perintah kerja", "sa", "service advisor", "mekanik", "teknisi", "jasa", "srvt", "general repair", "body paint", "unit entry", "bulanan", "tren bulanan", "tren servis"],
        "tabel": ["srvt_wo", "srvt_wodetail"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[servis_bengkel]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-servis_bengkel-08",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Servis, Perawatan, & Bengkel (Aftersales) (§8)",
        "isi": "Relasi WO ke customer: srvt_wo.nomor_customer = glbm_customer.nomor.",
        "kata_kunci": ["servis", "service", "bengkel", "perawatan", "perbaikan", "reparasi", "wo", "work order", "pk", "perintah kerja", "sa", "service advisor", "mekanik", "teknisi", "jasa", "srvt", "general repair", "body paint", "unit entry", "bulanan", "tren bulanan", "tren servis"],
        "tabel": ["srvt_wo", "glbm_customer"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[servis_bengkel]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-servis_bengkel-09",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Servis, Perawatan, & Bengkel (Aftersales) (§9)",
        "isi": "Untuk rincian servis per mekanik, bila skema menyediakan kolomnya gunakan srvt_fakturdetail.kode_mechanic / nama_mechanic dan relasikan srvt_fakturdetail.nomor_faktur = srvt_faktur.nomor. Jika tabel master mekanik tersedia dan kodenya cocok, keluarkan serta GROUP BY kode dan nama master bersama-sama agar mekanik bernama sama tidak tergabung. Jangan GROUP BY nama_mechanic/nama_mekanik dari tabel detail transaksi saat master tersedia: variasi ejaan transaksi dapat memecah satu mekanik menjadi beberapa baris. Saring faktur batal dan tahun melalui srvt_faktur, lalu hitung kunjungan dengan COUNT(DISTINCT srvt_faktur.nomor_wo) agar banyak baris pekerjaan tidak menggandakan jumlah servis.",
        "kata_kunci": ["servis", "service", "bengkel", "perawatan", "perbaikan", "reparasi", "wo", "work order", "pk", "perintah kerja", "sa", "service advisor", "mekanik", "teknisi", "jasa", "srvt", "general repair", "body paint", "unit entry", "bulanan", "tren bulanan", "tren servis"],
        "tabel": ["srvt_faktur", "srvt_fakturdetail"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[servis_bengkel]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-servis_bengkel-10",
        "jenis": "aturan_domain",
        "judul": "Aturan Transaksi Servis, Perawatan, & Bengkel (Aftersales) (§10)",
        "isi": "JANGAN menganggap srvt_wo.nama_foreman, srvt_faktur.nama_foreman, kode_foreman, atau nama penerima sebagai mekanik. Foreman dan Service Advisor adalah dimensi berbeda. Jika kode/nama mekanik transaksi tidak terisi atau tidak terpetakan, nyatakan rincian mekanik tidak tersedia; jangan ganti dengan foreman atau total keseluruhan.",
        "kata_kunci": ["servis", "service", "bengkel", "perawatan", "perbaikan", "reparasi", "wo", "work order", "pk", "perintah kerja", "sa", "service advisor", "mekanik", "teknisi", "jasa", "srvt", "general repair", "body paint", "unit entry", "bulanan", "tren bulanan", "tren servis"],
        "tabel": ["srvt_wo", "srvt_faktur"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[servis_bengkel]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-komparasi_performa_tahunan-01",
        "jenis": "aturan_domain",
        "judul": "Aturan Komparasi Performa & Tren Operasional Tahunan (§1)",
        "isi": "Untuk pertanyaan yang meminta perbandingan performa tahunan atau komparasi antar fungsi/divisi:",
        "kata_kunci": ["peforma", "performa", "komparasi", "tahunan", "kinerja", "tren tahunan", "performa tahunan", "rekap tahunan", "divisi", "tiap divisi", "antar divisi"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[komparasi_performa_tahunan]",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "AD-komparasi_performa_tahunan-02",
        "jenis": "aturan_domain",
        "judul": "Aturan Komparasi Performa & Tren Operasional Tahunan (§2)",
        "isi": "  - Sajikan data dalam satu kueri terpadu yang menggabungkan metrik utama per tahun (EXTRACT(YEAR FROM tanggal)).",
        "kata_kunci": ["peforma", "performa", "komparasi", "tahunan", "kinerja", "tren tahunan", "performa tahunan", "rekap tahunan", "divisi", "tiap divisi", "antar divisi"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[komparasi_performa_tahunan]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-komparasi_performa_tahunan-03",
        "jenis": "aturan_domain",
        "judul": "Aturan Komparasi Performa & Tren Operasional Tahunan (§3)",
        "isi": "  - Metrik penjualan unit: dari 'untt_penjualan' (omzet: SUM(hjakhir), unit: COUNT(nomor), filter batal = false AND retur = false).",
        "kata_kunci": ["peforma", "performa", "komparasi", "tahunan", "kinerja", "tren tahunan", "performa tahunan", "rekap tahunan", "divisi", "tiap divisi", "antar divisi"],
        "tabel": ["untt_penjualan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[komparasi_performa_tahunan]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-komparasi_performa_tahunan-04",
        "jenis": "aturan_domain",
        "judul": "Aturan Komparasi Performa & Tren Operasional Tahunan (§4)",
        "isi": "  - Metrik servis: nilai faktur dari 'srvt_faktur' (SUM(srvt_faktur.grandtotal), jumlah faktur: COUNT(srvt_faktur.nomor), filter NOT COALESCE(srvt_faktur.batal, false)); kunjungan dari 'srvt_wo' dengan tanggal WO. Estimasi WO bukan nilai faktur. Agregasikan metrik terpisah menurut tanggal sumber sebelum JOIN.",
        "kata_kunci": ["peforma", "performa", "komparasi", "tahunan", "kinerja", "tren tahunan", "performa tahunan", "rekap tahunan", "divisi", "tiap divisi", "antar divisi"],
        "tabel": ["srvt_wo", "srvt_faktur"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[komparasi_performa_tahunan]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-komparasi_performa_tahunan-05",
        "jenis": "aturan_domain",
        "judul": "Aturan Komparasi Performa & Tren Operasional Tahunan (§5)",
        "isi": "  - Detail suku cadang pada faktur memakai srvt_fakturdetail jenis=1 dan master srvm_parts bila tersedia. Part detail WO adalah komponen pekerjaan, bukan lini yang otomatis terpisah dari faktur. Jangan menghitung parts dua kali dengan menambahkan komponen pada total faktur yang sudah mencakupnya. Untuk total dealer pastikan sumber tidak tumpang tindih atau minta definisi total yang spesifik.",
        "kata_kunci": ["peforma", "performa", "komparasi", "tahunan", "kinerja", "tren tahunan", "performa tahunan", "rekap tahunan", "divisi", "tiap divisi", "antar divisi"],
        "tabel": ["srvt_faktur"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[komparasi_performa_tahunan]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-komparasi_performa_tahunan-06",
        "jenis": "aturan_domain",
        "judul": "Aturan Komparasi Performa & Tren Operasional Tahunan (§6)",
        "isi": "Hasil disajikan langsung sebagai satu tabel komparasi tahunan yang rapi dan mudah dibaca.",
        "kata_kunci": ["peforma", "performa", "komparasi", "tahunan", "kinerja", "tren tahunan", "performa tahunan", "rekap tahunan", "divisi", "tiap divisi", "antar divisi"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[komparasi_performa_tahunan]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-suku_cadang_inventori-01",
        "jenis": "aturan_domain",
        "judul": "Aturan Sparepart, Suku Cadang, & Inventori Gudang (§1)",
        "isi": "Tabel master katalog suku cadang / sparepart adalah 'srvm_parts' (kolom: kode, nama, hargajual, hargabeli, cogs, lokasi, minstock, maxstock, status). Kolom nama suku cadang adalah 'nama' (BUKAN namapart atau nama_part).",
        "kata_kunci": ["sparepart", "spare part", "suku cadang", "part", "onderdil", "oli", "pelumas", "item", "stok", "stock", "inventori", "gudang", "pembelian", "invt", "prtt", "partcounter", "pembebananpart"],
        "tabel": ["srvm_parts"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[suku_cadang_inventori]",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "AD-suku_cadang_inventori-02",
        "jenis": "aturan_domain",
        "judul": "Aturan Sparepart, Suku Cadang, & Inventori Gudang (§2)",
        "isi": "Tabel transaksi penjualan sparepart counter adalah 'srvt_partcounterfakturdetail' (kolom: nomor_faktur, kode_parts, qty, harga, subtotal).",
        "kata_kunci": ["sparepart", "spare part", "suku cadang", "part", "onderdil", "oli", "pelumas", "item", "stok", "stock", "inventori", "gudang", "pembelian", "invt", "prtt", "partcounter", "pembebananpart"],
        "tabel": ["srvt_partcounterfakturdetail"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[suku_cadang_inventori]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-suku_cadang_inventori-03",
        "jenis": "aturan_domain",
        "judul": "Aturan Sparepart, Suku Cadang, & Inventori Gudang (§3)",
        "isi": "Part pada srvt_wodetail adalah nilai moneter komponen pekerjaan. nama_tasklist menjelaskan pekerjaan/keluhan, bukan identitas pasti suku cadang; jangan melabeli pekerjaan sebagai produk.",
        "kata_kunci": ["sparepart", "spare part", "suku cadang", "part", "onderdil", "oli", "pelumas", "item", "stok", "stock", "inventori", "gudang", "pembelian", "invt", "prtt", "partcounter", "pembebananpart"],
        "tabel": ["srvt_wodetail"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[suku_cadang_inventori]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-suku_cadang_inventori-04",
        "jenis": "aturan_domain",
        "judul": "Aturan Sparepart, Suku Cadang, & Inventori Gudang (§4)",
        "isi": "Untuk rincian/ranking parts faktur servis, view laporan lokal memakai srvt_fakturdetail jenis=1, kode_referensi sebagai kode parts, nomor_faktur ke srvt_faktur.nomor dan master srvm_parts kode/nama. Ukur qty atau subtotal sesuai permintaan, tanggal/status dari faktur. Cocokkan sumber, kunci cabang/komposit dan kardinalitas pada skema tenant. Jika relasi parts belum tersedia, jelaskan kekurangan bukti tanpa mengganti dengan pekerjaan.",
        "kata_kunci": ["sparepart", "spare part", "suku cadang", "part", "onderdil", "oli", "pelumas", "item", "stok", "stock", "inventori", "gudang", "pembelian", "invt", "prtt", "partcounter", "pembebananpart"],
        "tabel": ["srvm_parts", "srvt_faktur", "srvt_fakturdetail"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[suku_cadang_inventori]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-suku_cadang_inventori-05",
        "jenis": "aturan_domain",
        "judul": "Aturan Sparepart, Suku Cadang, & Inventori Gudang (§5)",
        "isi": "Tabel stok fisik suku cadang gudang bengkel adalah 'srvt_stockparts' (kolom: kode_parts, stockawal, masuk, keluar, booking, cogs). Rumus menghitung sisa stok fisik sparepart di gudang adalah: stockawal + masuk - keluar (BUKAN kolom saldoakhir).",
        "kata_kunci": ["sparepart", "spare part", "suku cadang", "part", "onderdil", "oli", "pelumas", "item", "stok", "stock", "inventori", "gudang", "pembelian", "invt", "prtt", "partcounter", "pembebananpart"],
        "tabel": ["srvt_stockparts"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[suku_cadang_inventori]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-suku_cadang_inventori-06",
        "jenis": "aturan_domain",
        "judul": "Aturan Sparepart, Suku Cadang, & Inventori Gudang (§6)",
        "isi": "Stok adalah snapshot per periode dan lokasi/cabang, jangan dijumlah lintas periode. Pertahankan periode yang diminta; untuk stok terkini gunakan snapshot terakhir yang tersedia pada scope lokasi/cabang dan ungkapkan periode data tersebut.",
        "kata_kunci": ["sparepart", "spare part", "suku cadang", "part", "onderdil", "oli", "pelumas", "item", "stok", "stock", "inventori", "gudang", "pembelian", "invt", "prtt", "partcounter", "pembebananpart"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[suku_cadang_inventori]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-suku_cadang_inventori-07",
        "jenis": "aturan_domain",
        "judul": "Aturan Sparepart, Suku Cadang, & Inventori Gudang (§7)",
        "isi": "Untuk menyajikan nama sparepart saat menganalisis stok fisik gudang, hubungkan tabel: srvt_stockparts.kode_parts = srvm_parts.kode.",
        "kata_kunci": ["sparepart", "spare part", "suku cadang", "part", "onderdil", "oli", "pelumas", "item", "stok", "stock", "inventori", "gudang", "pembelian", "invt", "prtt", "partcounter", "pembebananpart"],
        "tabel": ["srvm_parts", "srvt_stockparts"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[suku_cadang_inventori]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-pelanggan_customer-01",
        "jenis": "aturan_domain",
        "judul": "Aturan Master Data Pelanggan & Customer (§1)",
        "isi": "Tabel master customer adalah 'glbm_customer' (kolom: nomor, nama, kota, alamat). Kolom kontak hanya dipilih dari skema efektif bila dibutuhkan pengguna.",
        "kata_kunci": ["customer", "pelanggan", "konsumen", "pembeli", "klien", "pemilik", "top customer", "loyalitas", "glbm_customer"],
        "tabel": ["glbm_customer"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[pelanggan_customer]",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "AD-pelanggan_customer-02",
        "jenis": "aturan_domain",
        "judul": "Aturan Master Data Pelanggan & Customer (§2)",
        "isi": "PENTING: Tabel 'untt_penjualan' TIDAK memiliki kolom kode_customer langsung.",
        "kata_kunci": ["customer", "pelanggan", "konsumen", "pembeli", "klien", "pemilik", "top customer", "loyalitas", "glbm_customer"],
        "tabel": ["untt_penjualan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[pelanggan_customer]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-pelanggan_customer-03",
        "jenis": "aturan_domain",
        "judul": "Aturan Master Data Pelanggan & Customer (§3)",
        "isi": "Untuk menghubungkan penjualan ke customer gunakan alur 2-hop:",
        "kata_kunci": ["customer", "pelanggan", "konsumen", "pembeli", "klien", "pemilik", "top customer", "loyalitas", "glbm_customer"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[pelanggan_customer]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-pelanggan_customer-04",
        "jenis": "aturan_domain",
        "judul": "Aturan Master Data Pelanggan & Customer (§4)",
        "isi": "  untt_penjualan.nomor_pesanan = untt_pesanankendaraan.nomor",
        "kata_kunci": ["customer", "pelanggan", "konsumen", "pembeli", "klien", "pemilik", "top customer", "loyalitas", "glbm_customer"],
        "tabel": ["untt_pesanankendaraan", "untt_penjualan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[pelanggan_customer]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-pelanggan_customer-05",
        "jenis": "aturan_domain",
        "judul": "Aturan Master Data Pelanggan & Customer (§5)",
        "isi": "  JOIN untt_pesanankendaraan.nomor_customer = glbm_customer.nomor.",
        "kata_kunci": ["customer", "pelanggan", "konsumen", "pembeli", "klien", "pemilik", "top customer", "loyalitas", "glbm_customer"],
        "tabel": ["glbm_customer", "untt_pesanankendaraan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[pelanggan_customer]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-pelanggan_customer-06",
        "jenis": "aturan_domain",
        "judul": "Aturan Master Data Pelanggan & Customer (§6)",
        "isi": "Untuk repeat order gunakan HAVING COUNT(p.nomor) > 1 setelah GROUP BY c.nomor, c.nama. Jangan gabungkan pelanggan berbeda karena nama sama. Ranking unit memakai jumlah unit, ranking nominal memakai uang; top customer tanpa ukuran membutuhkan klarifikasi. HAVING/EXISTS didukung verifier dengan tabel/kolom pada skema efektif.",
        "kata_kunci": ["customer", "pelanggan", "konsumen", "pembeli", "klien", "pemilik", "top customer", "loyalitas", "glbm_customer"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[pelanggan_customer]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-periode_waktu-01",
        "jenis": "aturan_domain",
        "judul": "Aturan Periode Musiman & Kalender Akuntansi (§1)",
        "isi": "Semester 1 mencakup bulan 1 s/d 6 (EXTRACT(MONTH FROM tanggal) BETWEEN 1 AND 6).",
        "kata_kunci": ["semester", "kuartal", "quarter", "q1", "q2", "q3", "q4", "tahunan", "bulanan", "ytd", "pertumbuhan", "perbandingan"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[periode_waktu]",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "AD-periode_waktu-02",
        "jenis": "aturan_domain",
        "judul": "Aturan Periode Musiman & Kalender Akuntansi (§2)",
        "isi": "Semester 2 mencakup bulan 7 s/d 12 (EXTRACT(MONTH FROM tanggal) BETWEEN 7 AND 12).",
        "kata_kunci": ["semester", "kuartal", "quarter", "q1", "q2", "q3", "q4", "tahunan", "bulanan", "ytd", "pertumbuhan", "perbandingan"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[periode_waktu]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-periode_waktu-03",
        "jenis": "aturan_domain",
        "judul": "Aturan Periode Musiman & Kalender Akuntansi (§3)",
        "isi": "PENTING untuk perbandingan Semester (misal 'Semester 1 vs Semester 2 tahun 2024'): WAJIB kelompokkan berdasarkan semester menggunakan ekspresi CASE: (CASE WHEN EXTRACT(MONTH FROM tanggal) <= 6 THEN 'Semester 1' ELSE 'Semester 2' END) AS periode_semester dalam tahun yang sama. DILARANG membandingkan antar-tahun saat diminta perbandingan semester.",
        "kata_kunci": ["semester", "kuartal", "quarter", "q1", "q2", "q3", "q4", "tahunan", "bulanan", "ytd", "pertumbuhan", "perbandingan"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[periode_waktu]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-periode_waktu-04",
        "jenis": "aturan_domain",
        "judul": "Aturan Periode Musiman & Kalender Akuntansi (§4)",
        "isi": "Kuartal 1 (Q1) = bulan 1-3, Kuartal 2 (Q2) = bulan 4-6, Kuartal 3 (Q3) = bulan 7-9, Kuartal 4 (Q4) = bulan 10-12.",
        "kata_kunci": ["semester", "kuartal", "quarter", "q1", "q2", "q3", "q4", "tahunan", "bulanan", "ytd", "pertumbuhan", "perbandingan"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[periode_waktu]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-periode_waktu-05",
        "jenis": "aturan_domain",
        "judul": "Aturan Periode Musiman & Kalender Akuntansi (§5)",
        "isi": "Untuk perbandingan tahun gunakan EXTRACT(YEAR FROM tanggal) atau DATE_TRUNC('year', tanggal).",
        "kata_kunci": ["semester", "kuartal", "quarter", "q1", "q2", "q3", "q4", "tahunan", "bulanan", "ytd", "pertumbuhan", "perbandingan"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[periode_waktu]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-spk_dan_pemesanan-01",
        "jenis": "aturan_domain",
        "judul": "Aturan Surat Pemesanan Kendaraan (SPK) & Batal SPK (§1)",
        "isi": "Tabel utama SPK / pemesanan kendaraan adalah 'untt_pesanankendaraan'.",
        "kata_kunci": ["spk", "surat pesanan", "taking spk", "batal spk", "outstanding spk", "pesanan kendaraan", "booking fee", "untt_pesanankendaraan"],
        "tabel": ["untt_pesanankendaraan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[spk_dan_pemesanan]",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "AD-spk_dan_pemesanan-02",
        "jenis": "aturan_domain",
        "judul": "Aturan Surat Pemesanan Kendaraan (SPK) & Batal SPK (§2)",
        "isi": "Untuk mengambil volume SPK masuk (Taking SPK) gunakan COUNT(untt_pesanankendaraan.nomor).",
        "kata_kunci": ["spk", "surat pesanan", "taking spk", "batal spk", "outstanding spk", "pesanan kendaraan", "booking fee", "untt_pesanankendaraan"],
        "tabel": ["untt_pesanankendaraan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[spk_dan_pemesanan]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-spk_dan_pemesanan-03",
        "jenis": "aturan_domain",
        "judul": "Aturan Surat Pemesanan Kendaraan (SPK) & Batal SPK (§3)",
        "isi": "Untuk SPK Batal filter untt_pesanankendaraan.batal = true.",
        "kata_kunci": ["spk", "surat pesanan", "taking spk", "batal spk", "outstanding spk", "pesanan kendaraan", "booking fee", "untt_pesanankendaraan"],
        "tabel": ["untt_pesanankendaraan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[spk_dan_pemesanan]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-spk_dan_pemesanan-04",
        "jenis": "aturan_domain",
        "judul": "Aturan Surat Pemesanan Kendaraan (SPK) & Batal SPK (§4)",
        "isi": "Untuk SPK Sah / Valid filter untt_pesanankendaraan.batal = false.",
        "kata_kunci": ["spk", "surat pesanan", "taking spk", "batal spk", "outstanding spk", "pesanan kendaraan", "booking fee", "untt_pesanankendaraan"],
        "tabel": ["untt_pesanankendaraan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[spk_dan_pemesanan]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-spk_dan_pemesanan-05",
        "jenis": "aturan_domain",
        "judul": "Aturan Surat Pemesanan Kendaraan (SPK) & Batal SPK (§5)",
        "isi": "Outstanding SPK standar lokal: SPK non-batal dengan COALESCE(jumlahpenjualan,0)=0. Untuk belum memiliki faktur valid periksa penjualan non-batal dan non-retur melalui nomor_pesanan. Tidak ada faktur apa pun berbeda dari tidak ada faktur valid. SPK terpenuhi sebagian membutuhkan ukuran sisa jumlah, bukan boolean ada faktur; ikuti definisi yang diminta.",
        "kata_kunci": ["spk", "surat pesanan", "taking spk", "batal spk", "outstanding spk", "pesanan kendaraan", "booking fee", "untt_pesanankendaraan"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[spk_dan_pemesanan]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-bengkel_gr_bp_dan_sa-01",
        "jenis": "aturan_domain",
        "judul": "Aturan Bengkel GR vs BP & Produktivitas Service Advisor (SA) (§1)",
        "isi": "Unit entry mengukur jumlah unit kendaraan masuk servis: COUNT(srvt_wo.nomor).",
        "kata_kunci": ["gr", "general repair", "bp", "body repair", "body paint", "unit entry", "sa", "service advisor", "batal wo", "faktur servis", "srvt_wo"],
        "tabel": ["srvt_wo"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[bengkel_gr_bp_dan_sa]",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "AD-bengkel_gr_bp_dan_sa-02",
        "jenis": "aturan_domain",
        "judul": "Aturan Bengkel GR vs BP & Produktivitas Service Advisor (SA) (§2)",
        "isi": "Pemetaan kategori GR vs BP BELUM terverifikasi. Jangan menafsirkan srvt_wo.jenisservice atau bodypaint sebagai label GR/BP sampai mapping disahkan. Jika pemetaan sudah dikonfirmasi, nilai dari srvt_wodetail (SUM(jasa + part + bahan)) hanya boleh disebut nilai komponen detail pekerjaan, bukan omzet faktur. Omzet resmi servis tetap SUM(srvt_faktur.grandtotal) dengan tanggal faktur dan filter faktur non-batal; agregasikan terpisah dari detail agar tidak terjadi penggandaan. Unit entry dihitung terpisah dengan COUNT(DISTINCT srvt_wo.nomor) dan tanggal WO. Jangan membandingkan antar-tahun saat yang diminta hanya komparasi kategori GR vs BP.",
        "kata_kunci": ["gr", "general repair", "bp", "body repair", "body paint", "unit entry", "sa", "service advisor", "batal wo", "faktur servis", "srvt_wo"],
        "tabel": ["srvt_wo", "srvt_wodetail"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[bengkel_gr_bp_dan_sa]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-bengkel_gr_bp_dan_sa-03",
        "jenis": "aturan_domain",
        "judul": "Aturan Bengkel GR vs BP & Produktivitas Service Advisor (SA) (§3)",
        "isi": "Produktivitas Service Advisor (SA) dikelompokkan berdasarkan kolom srvt_wo.penerima.",
        "kata_kunci": ["gr", "general repair", "bp", "body repair", "body paint", "unit entry", "sa", "service advisor", "batal wo", "faktur servis", "srvt_wo"],
        "tabel": ["srvt_wo"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[bengkel_gr_bp_dan_sa]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-bengkel_gr_bp_dan_sa-04",
        "jenis": "aturan_domain",
        "judul": "Aturan Bengkel GR vs BP & Produktivitas Service Advisor (SA) (§4)",
        "isi": "Batal Work Order (WO) diidentifikasi dengan srvt_wo.batal = true (atau srvt_wo.batal = false untuk WO sah).",
        "kata_kunci": ["gr", "general repair", "bp", "body repair", "body paint", "unit entry", "sa", "service advisor", "batal wo", "faktur servis", "srvt_wo"],
        "tabel": ["srvt_wo"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[bengkel_gr_bp_dan_sa]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-bengkel_gr_bp_dan_sa-05",
        "jenis": "aturan_domain",
        "judul": "Aturan Bengkel GR vs BP & Produktivitas Service Advisor (SA) (§5)",
        "isi": "Rata-rata revenue per faktur servis dihitung dari tabel 'srvt_faktur': SUM(srvt_faktur.grandtotal) / COUNT(srvt_faktur.nomor) dengan filter NOT COALESCE(srvt_faktur.batal, false).",
        "kata_kunci": ["gr", "general repair", "bp", "body repair", "body paint", "unit entry", "sa", "service advisor", "batal wo", "faktur servis", "srvt_wo"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[bengkel_gr_bp_dan_sa]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-ar_ap_aging_keuangan-01",
        "jenis": "aturan_domain",
        "judul": "Aturan Piutang (AR), Hutang (AP), dan Margin Profit Dealer (§1)",
        "isi": "Definisi laba unit harus menyebut sumber/dasar nilai: komponen labaunit vw_detailprofit memakai hjdpp-hjaccessories-hpdpp, dashboard memakai hjdpp-hpdpp. hpunit pembelian adalah nilai bruto, bukan otomatis HPP akuntansi. Jangan memilih rumus tanpa bukti atau menyebut selisih bruto jual/beli sebagai laba resmi. Gunakan sumber laporan yang dipilih atau minta klarifikasi spesifik bila kebijakan pajak/retur belum tersedia. Periksa kardinalitas dan kelengkapan pasangan biaya sebelum JOIN norangka.",
        "kata_kunci": ["ar", "piutang", "aging", "leasing", "ar leasing", "ar tunai", "ap", "hutang", "supplier", "hpp", "profit", "diskon", "discount", "margin", "laba"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[ar_ap_aging_keuangan]",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "AD-ar_ap_aging_keuangan-02",
        "jenis": "aturan_domain",
        "judul": "Aturan Piutang (AR), Hutang (AP), dan Margin Profit Dealer (§2)",
        "isi": "Dampak Diskon Penjualan Unit dihitung dari kolom untt_penjualan.diskon.",
        "kata_kunci": ["ar", "piutang", "aging", "leasing", "ar leasing", "ar tunai", "ap", "hutang", "supplier", "hpp", "profit", "diskon", "discount", "margin", "laba"],
        "tabel": ["untt_penjualan"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[ar_ap_aging_keuangan]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-ar_ap_aging_keuangan-03",
        "jenis": "aturan_domain",
        "judul": "Aturan Piutang (AR), Hutang (AP), dan Margin Profit Dealer (§3)",
        "isi": "AR Leasing memakai identitas pembiayaan nyata dari skema/master cabang. Bank kosong tidak membuktikan tunai; jangan memakai nama leasing dummy. Arti kode harus berasal dari mapping terkonfirmasi.",
        "kata_kunci": ["ar", "piutang", "aging", "leasing", "ar leasing", "ar tunai", "ap", "hutang", "supplier", "hpp", "profit", "diskon", "discount", "margin", "laba"],
        "tabel": [],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[ar_ap_aging_keuangan]",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "AD-ar_ap_aging_keuangan-04",
        "jenis": "aturan_domain",
        "judul": "Aturan Piutang (AR), Hutang (AP), dan Margin Profit Dealer (§4)",
        "isi": "AP (Account Payable) mengukur hutang dealer via tabel 'untt_hutang' atau 'untt_pembelian'.",
        "kata_kunci": ["ar", "piutang", "aging", "leasing", "ar leasing", "ar tunai", "ap", "hutang", "supplier", "hpp", "profit", "diskon", "discount", "margin", "laba"],
        "tabel": ["untt_pembelian", "untt_hutang"],
        "sumber": "automotive_thesaurus.py:AUTOMOTIVE_DOMAIN_RULES[ar_ap_aging_keuangan]",
        "prioritas": 2,
        "selalu": False,
    },
]

# ==========================================================================
# 2. GLOSARIUM - definisi menurut sumber, scope dan status bukti
# ==========================================================================
KB_GLOSARIUM: list[dict[str, Any]] = [
    {
        "id": "GL-01",
        "jenis": "glosarium",
        "judul": "omzet / penjualan / revenue unit",
        "isi": "revenue penjualan unit maps to nilai akhir faktur penjualan SUM(untt_penjualan.hjakhir), periode tanggal penjualan. Default transaksi valid non-batal dan non-retur. Bruto/neto serta dashboard tanpa retur adalah definisi berbeda yang memerlukan kebijakan sumber, jangan dianggap sama dengan nilai valid.",
        "kata_kunci": ["omzet", "penjualan", "revenue", "total penjualan", "pendapatan", "hjakhir", "sales"],
        "tabel": ["untt_penjualan"],
        "sumber": "docs/PROGRES-IMPLEMENTASI.md#3bx",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "GL-02",
        "jenis": "glosarium",
        "judul": "jumlah unit terjual",
        "isi": "Jumlah unit kendaraan terjual = COUNT(untt_penjualan.nomor) dengan filter NOT COALESCE(batal, false) pada rentang untt_penjualan.tanggal. 1 baris untt_penjualan = 1 unit (1 nomor rangka).",
        "kata_kunci": ["unit", "terjual", "jumlah unit", "volume", "berapa unit"],
        "tabel": ["untt_penjualan"],
        "sumber": "automotive_thesaurus:penjualan_unit",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "GL-03",
        "jenis": "glosarium",
        "judul": "omzet / revenue servis bengkel",
        "isi": "revenue servis maps to nilai total faktur servis SUM(srvt_faktur.grandtotal), tanggal faktur dan faktur non-batal. Komponen pendapatan jasa memakai total_jasa dan berbeda dari total faktur. Pengakuan pendapatan akuntansi memerlukan kebijakan resmi yang sesuai.",
        "kata_kunci": ["servis", "omzet servis", "bengkel", "service", "revenue servis", "grandtotal", "aftersales"],
        "tabel": ["srvt_faktur", "srvt_wo"],
        "sumber": "docs/PROGRES-IMPLEMENTASI.md#3bx",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "GL-04",
        "jenis": "glosarium",
        "judul": "unit entry / kunjungan servis",
        "isi": "Unit entry (jumlah kendaraan masuk servis) = COUNT(srvt_wo.nomor) dengan filter NOT COALESCE(batal, false). Bila dihitung lewat srvt_wodetail, WAJIB COUNT(DISTINCT srvt_wo.nomor) supaya pengerjaan multi-tasklist tidak menduplikasi jumlah PKB.",
        "kata_kunci": ["unit entry", "kunjungan", "masuk servis", "pkb", "jumlah servis"],
        "tabel": ["srvt_wo", "srvt_wodetail"],
        "sumber": "tenant_knowledge_base:TST_01:9650 + thesaurus:servis_bengkel",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "GL-05",
        "jenis": "glosarium",
        "judul": "salesman",
        "isi": "Nama salesman ada di untm_salesman.nama (kolom kode = untm_salesman.kode). Di untt_penjualan kolomnya bernama `kode_salesman` — kolom bernama `salesman` TIDAK ADA. Untuk peringkat salesman: JOIN untt_penjualan p ON p.kode_salesman = untm_salesman.kode, GROUP BY untm_salesman.nama, agregat SUM(p.hjakhir).",
        "kata_kunci": ["salesman", "sales", "wiraniaga", "peringkat salesman", "top sales", "kode_salesman"],
        "tabel": ["untt_penjualan", "untm_salesman"],
        "sumber": "tenant_knowledge_base:TST_01:1432 + thesaurus:penjualan_unit",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "GL-06",
        "jenis": "glosarium",
        "judul": "SPK (Surat Pemesanan Kendaraan)",
        "isi": "spk outstanding maps to SPK non-batal dengan COALESCE(jumlahpenjualan,0)=0 untuk definisi standar lokal. Bila diminta belum ada faktur valid, periksa penjualan non-batal/non-retur; ini berbeda dari belum ada faktur apa pun. Pemenuhan sebagian membutuhkan sisa jumlah sesuai definisi permintaan.",
        "kata_kunci": ["spk", "surat pesanan", "taking spk", "outstanding", "booking", "pemesanan"],
        "tabel": ["untt_pesanankendaraan", "untt_penjualan"],
        "sumber": "docs/PROGRES-IMPLEMENTASI.md#3bx",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "GL-07",
        "jenis": "glosarium",
        "judul": "PKB / WO (Work Order / Perintah Kerja)",
        "isi": "PKB dan WO menunjuk hal yang sama: tabel srvt_wo (header) + srvt_wodetail (baris pekerjaan). Rincian biaya ada di srvt_wodetail: kolom jasa, part, bahan, nama_tasklist (nama pekerjaan/part).",
        "kata_kunci": ["pkb", "wo", "work order", "perintah kerja", "bengkel"],
        "tabel": ["srvt_wo", "srvt_wodetail"],
        "sumber": "automotive_thesaurus:servis_bengkel",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GL-08",
        "jenis": "glosarium",
        "judul": "VIN / nomor rangka",
        "isi": "VIN = nomor rangka = kolom `norangka` (bukan `vin`, bukan `nomor_rangka`). Ada di untt_penjualan.norangka, untt_datakendaraan.norangka, untt_pembelian.norangka, srvt_wo.norangka.",
        "kata_kunci": ["vin", "nomor rangka", "norangka", "rangka"],
        "tabel": ["untt_penjualan", "untt_datakendaraan"],
        "sumber": "tenant_knowledge_base:TST_01:1596/1480",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GL-09",
        "jenis": "glosarium",
        "judul": "SA / Service Advisor",
        "isi": "Penanggung jawab WO (Service Advisor) adalah kolom srvt_wo.penerima — BUKAN namapic, BUKAN nama_foreman, BUKAN kode_mechanic. Produktivitas SA = GROUP BY srvt_wo.penerima.",
        "kata_kunci": ["sa", "service advisor", "penerima", "advisor"],
        "tabel": ["srvt_wo"],
        "sumber": "tenant_knowledge_base:TST_01:9664",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GL-10",
        "jenis": "glosarium",
        "judul": "GR (General Repair) vs BP (Body & Paint)",
        "isi": "Pemisahan GR/BP belum terverifikasi dan belum punya mapping bisnis yang disahkan. Jangan menyimpulkan kategori dari bodypaint atau jenisservice. Periksa sumber mapping cabang atau tanyakan pemetaan yang diperlukan, tanpa mengganti kategori dengan metrik lain.",
        "kata_kunci": ["gr", "bp", "general repair", "body paint", "body repair", "komparasi servis"],
        "tabel": ["srvt_wo"],
        "sumber": "docs/PROGRES-IMPLEMENTASI.md#3bx",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GL-11",
        "jenis": "glosarium",
        "judul": "Harga pembelian dan sumber biaya unit",
        "isi": "laba unit resmi maps to definisi laporan yang dipilih. Komponen labaunit vw_detailprofit lokal memakai hjdpp-hjaccessories-hpdpp, tetapi view juga memproses retur dan komponen lain. Dashboard profit memakai hjdpp-hpdpp. Jangan menyamakan kedua laporan atau menyebut selisih bruto hjakhir-hpunit sebagai laba resmi. Jika sumber/kebijakan belum jelas, ajukan klarifikasi spesifik.",
        "kata_kunci": ["hpp", "harga pokok", "hpunit", "laba", "margin", "profit", "harga beli"],
        "tabel": ["untt_penjualan", "untt_pembelian"],
        "sumber": "docs/PROGRES-IMPLEMENTASI.md#3bx",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GL-12",
        "jenis": "glosarium",
        "judul": "Laba unit menurut sumber laporan",
        "isi": "laba unit resmi maps to definisi laporan yang dipilih. Komponen labaunit vw_detailprofit lokal memakai hjdpp-hjaccessories-hpdpp, tetapi view juga memproses retur dan komponen lain. Dashboard profit memakai hjdpp-hpdpp. Jangan menyamakan kedua laporan atau menyebut selisih bruto hjakhir-hpunit sebagai laba resmi. Jika sumber/kebijakan belum jelas, ajukan klarifikasi spesifik.",
        "kata_kunci": ["laba", "profit", "margin", "laba kotor"],
        "tabel": ["untt_penjualan", "untt_datakendaraan"],
        "sumber": "docs/PROGRES-IMPLEMENTASI.md#3bx",
        "prioritas": 1,
        "selalu": False,
    },
    {
        "id": "GL-13",
        "jenis": "glosarium",
        "judul": "AR / AP (piutang & hutang)",
        "isi": "AR (piutang) = tabel untt_piutang (termasuk AR Leasing ke institusi pembiayaan). AP (hutang) = tabel untt_hutang atau untt_pembelian. Umur piutang per bucket: kolom belumjt / jtsampai30 / jtsampai60 / jtsampai90 / jtlebih90.",
        "kata_kunci": ["ar", "piutang", "ap", "hutang", "aging", "leasing", "jatuh tempo"],
        "tabel": ["untt_piutang", "untt_hutang"],
        "sumber": "tenant_knowledge_base:TST_01:9662 + thesaurus:ar_ap_aging_keuangan",
        "prioritas": 1,
        "selalu": False,
    },
    {
        "id": "GL-14",
        "jenis": "glosarium",
        "judul": "cabang / branch",
        "isi": "Filter cabang memakai kolom `kode_cabang` di tabel transaksi. Daftar kode valid HANYA dari master glbm_cabang (kolom kode, nama) — dilarang mengarang kode cabang. Multi-cabang: kode_cabang = ANY(ARRAY['210','211']).",
        "kata_kunci": ["cabang", "branch", "kode cabang", "dealer"],
        "tabel": ["glbm_cabang"],
        "sumber": "tenant_knowledge_base:TST_01:9654 + 2405",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GL-15",
        "jenis": "glosarium",
        "judul": "sisa stok sparepart",
        "isi": "sisa stok part maps to stockawal+masuk-keluar dari srvt_stockparts per periode dan lokasi/cabang. Jangan jumlahkan snapshot lintas periode. Stok terkini memakai snapshot terakhir yang tersedia dalam scope dan menyebut periode data, bukan menganggapnya tanggal hari ini.",
        "kata_kunci": ["stok", "stock", "sparepart", "suku cadang", "part", "inventori", "gudang"],
        "tabel": ["srvt_stockparts", "srvm_parts"],
        "sumber": "docs/PROGRES-IMPLEMENTASI.md#3bx",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GL-16",
        "jenis": "glosarium",
        "judul": "batal & retur (integritas transaksi)",
        "isi": "Transaksi valid memakai flag yang tersedia pada skema cabang: non-batal dan non-retur bila ada. Inklusi status lain yang eksplisit tetap diikuti. Kebetulan retur tidak memengaruhi snapshot clone tidak membuktikan tidak material untuk periode/tenant lain; neto memakai kebijakan ledger yang terkonfirmasi.",
        "kata_kunci": ["batal", "retur", "dibatalkan", "sah", "valid"],
        "tabel": ["untt_penjualan", "srvt_wo", "srvt_faktur"],
        "sumber": "automotive_thesaurus (semua kategori) + verifikasi clone",
        "prioritas": 3,
        "selalu": True,
    },
    {
        "id": "GL-17",
        "jenis": "glosarium",
        "judul": "tunai vs kredit / leasing",
        "isi": "penjualan tunai maps to jenis pembiayaan yang harus mengikuti mapping kode resmi cabang. Kode bank kosong tidak membuktikan tunai. Data lokal menunjukkan jenispenjualan 0/1, tetapi arti kode untuk tenant lain belum disahkan; gunakan sumber aplikasi/master atau minta klarifikasi spesifik, jangan menebak dari korelasi.",
        "kata_kunci": ["tunai", "cash", "kredit", "leasing", "jenispenjualan"],
        "tabel": ["untt_pesanankendaraan"],
        "sumber": "docs/PROGRES-IMPLEMENTASI.md#3bx",
        "prioritas": 1,
        "selalu": False,
    },
    {
        "id": "GL-18",
        "jenis": "glosarium",
        "judul": "revenue dealer gabungan (3 lini)",
        "isi": "revenue dealer gabungan maps to total dari komponen yang terbukti tidak tumpang tindih dan memakai basis/status/periode yang sesuai. Parts merupakan komponen faktur servis; jangan menjumlahkan lagi nilai parts WO di atas grandtotal faktur servis. Accessories unit nol tidak membuktikan servis dan parts terpisah. Sajikan rincian sumber atau ajukan klarifikasi definisi total bila pemisahannya belum tersedia.",
        "kata_kunci": ["total revenue", "revenue dealer", "pendapatan dealer", "omzet total"],
        "tabel": ["untt_penjualan", "srvt_faktur", "srvt_wodetail"],
        "sumber": "docs/PROGRES-IMPLEMENTASI.md#3bx",
        "prioritas": 1,
        "selalu": False,
    },
    {
        "id": "GL-19",
        "jenis": "glosarium",
        "judul": "rata-rata per faktur servis",
        "isi": "Rata-rata per faktur servis non-batal = SUM(kolom)/COUNT(faktur) dari srvt_faktur: jasa = total_jasa, parts = total_parts, bahan = total_bahan, revenue = grandtotal.",
        "kata_kunci": ["rata-rata", "average", "per faktur", "per wo"],
        "tabel": ["srvt_faktur"],
        "sumber": "tenant_knowledge_base:TST_01:9655",
        "prioritas": 1,
        "selalu": False,
    },
    {
        "id": "GL-20",
        "jenis": "glosarium",
        "judul": "Laba bengkel dan kebutuhan sumber biaya",
        "isi": "laba kotor bengkel maps to pendapatan dikurangi biaya yang terkonfirmasi dalam scope sama. grandtotal-discount tidak membuktikan laba kotor karena tidak mengurangi biaya pokok. Jika sumber biaya belum tersedia minta definisi/sumber biaya spesifik, jangan mengganti laba dengan omzet. Nilai nol estimasi WO adalah observasi snapshot lokal, bukan sifat permanen kolom.",
        "kata_kunci": ["laba bengkel", "laba kotor servis", "margin bengkel"],
        "tabel": ["srvt_faktur"],
        "sumber": "docs/PROGRES-IMPLEMENTASI.md#3bx",
        "prioritas": 1,
        "selalu": False,
    },
]

# ==========================================================================
# 3. RELASI - periksa kunci komposit dan kardinalitas
# ==========================================================================
KB_RELASI: list[dict[str, Any]] = [
    {
        "id": "REL-01",
        "jenis": "relasi",
        "judul": "Penjualan -> SPK -> Customer (2-hop)",
        "isi": "untt_penjualan.nomor_pesanan = untt_pesanankendaraan.nomor; untt_pesanankendaraan.nomor_customer = glbm_customer.nomor. untt_penjualan TIDAK punya kolom kode_customer — wajib 2-hop untuk atribusi customer.",
        "kata_kunci": ["customer", "pelanggan", "top customer", "2-hop"],
        "tabel": ["untt_penjualan", "untt_pesanankendaraan", "glbm_customer"],
        "sumber": "automotive_thesaurus + global_knowledge_base",
        "prioritas": 3,
        "selalu": False,
        "catatan_kardinalitas": 'Equality kolom bukan bukti target unik. Periksa PK komposit/cabang, pasangan yang hilang dan beberapa pasangan sebelum JOIN nominal.',
    },
    {
        "id": "REL-02",
        "jenis": "relasi",
        "judul": "Penjualan -> Salesman",
        "isi": "untt_penjualan.kode_salesman = untm_salesman.kode (nama di untm_salesman.nama).",
        "kata_kunci": ["salesman", "sales"],
        "tabel": ["untt_penjualan", "untm_salesman"],
        "sumber": "automotive_thesaurus + global_knowledge_base",
        "prioritas": 3,
        "selalu": False,
        "catatan_kardinalitas": 'Equality kolom bukan bukti target unik. Periksa PK komposit/cabang, pasangan yang hilang dan beberapa pasangan sebelum JOIN nominal.',
    },
    {
        "id": "REL-03",
        "jenis": "relasi",
        "judul": "Penjualan -> Kendaraan -> Tipe",
        "isi": "untt_penjualan.norangka = untt_datakendaraan.norangka; untt_datakendaraan.kode_tipe = untm_tipe.kode (nama tipe di untm_tipe.nama). Ini satu-satunya jalur sah untuk 'mobil/tipe terlaris'.",
        "kata_kunci": ["tipe", "model", "mobil terlaris", "kendaraan"],
        "tabel": ["untt_penjualan", "untt_datakendaraan", "untm_tipe"],
        "sumber": "automotive_thesaurus + global_knowledge_base",
        "prioritas": 3,
        "selalu": False,
        "catatan_kardinalitas": 'Equality kolom bukan bukti target unik. Periksa PK komposit/cabang, pasangan yang hilang dan beberapa pasangan sebelum JOIN nominal.',
    },
    {
        "id": "REL-04",
        "jenis": "relasi",
        "judul": "Penjualan -> Pembelian (HPP)",
        "isi": "untt_penjualan.norangka = untt_pembelian.norangka (harga pokok di untt_pembelian.hpunit).",
        "kata_kunci": ["hpp", "laba", "margin", "harga pokok"],
        "tabel": ["untt_penjualan", "untt_pembelian"],
        "sumber": "automotive_thesaurus + global_knowledge_base",
        "prioritas": 2,
        "selalu": False,
        "catatan_kardinalitas": 'Equality kolom bukan bukti target unik. Periksa PK komposit/cabang, pasangan yang hilang dan beberapa pasangan sebelum JOIN nominal.',
    },
    {
        "id": "REL-05",
        "jenis": "relasi",
        "judul": "WO -> Detail pekerjaan",
        "isi": "srvt_wo.nomor = srvt_wodetail.nomor_wo (jasa, part, bahan, nama_tasklist, kode_mekanik).",
        "kata_kunci": ["servis", "wo", "pkb", "sparepart"],
        "tabel": ["srvt_wo", "srvt_wodetail"],
        "sumber": "automotive_thesaurus + global_knowledge_base",
        "prioritas": 3,
        "selalu": False,
        "catatan_kardinalitas": 'Equality kolom bukan bukti target unik. Periksa PK komposit/cabang, pasangan yang hilang dan beberapa pasangan sebelum JOIN nominal.',
    },
    {
        "id": "REL-06",
        "jenis": "relasi",
        "judul": "WO -> Customer",
        "isi": "srvt_wo.nomor_customer = glbm_customer.nomor.",
        "kata_kunci": ["customer", "servis", "pelanggan"],
        "tabel": ["srvt_wo", "glbm_customer"],
        "sumber": "automotive_thesaurus + global_knowledge_base",
        "prioritas": 2,
        "selalu": False,
        "catatan_kardinalitas": 'Equality kolom bukan bukti target unik. Periksa PK komposit/cabang, pasangan yang hilang dan beberapa pasangan sebelum JOIN nominal.',
    },
    {
        "id": "REL-07",
        "jenis": "relasi",
        "judul": "WO -> Faktur servis",
        "isi": "srvt_faktur.nomor_wo = srvt_wo.nomor; srvt_faktur.nomor_customer = glbm_customer.nomor. srvt_faktur memuat grandtotal (revenue servis resmi).",
        "kata_kunci": ["servis", "omzet servis", "faktur servis", "revenue servis"],
        "tabel": ["srvt_faktur", "srvt_wo"],
        "sumber": "automotive_thesaurus + global_knowledge_base",
        "prioritas": 3,
        "selalu": False,
        "catatan_kardinalitas": 'Equality kolom bukan bukti target unik. Periksa PK komposit/cabang, pasangan yang hilang dan beberapa pasangan sebelum JOIN nominal.',
    },
    {
        "id": "REL-08",
        "jenis": "relasi",
        "judul": "Stok part -> Master part",
        "isi": "srvt_stockparts.kode_parts = srvm_parts.kode (nama di srvm_parts.nama; harga jual di hargajual).",
        "kata_kunci": ["stok", "sparepart", "part"],
        "tabel": ["srvt_stockparts", "srvm_parts"],
        "sumber": "automotive_thesaurus + global_knowledge_base",
        "prioritas": 2,
        "selalu": False,
        "catatan_kardinalitas": 'Equality kolom bukan bukti target unik. Periksa PK komposit/cabang, pasangan yang hilang dan beberapa pasangan sebelum JOIN nominal.',
    },
    {
        "id": "REL-09",
        "jenis": "relasi",
        "judul": "SPK -> Tipe kendaraan",
        "isi": "untt_pesanankendaraan.kode_tipe = untm_tipe.kode (kode_warna = untm_tipe_warnah3s.kode_warna).",
        "kata_kunci": ["spk", "tipe", "warna"],
        "tabel": ["untt_pesanankendaraan", "untm_tipe"],
        "sumber": "automotive_thesaurus + global_knowledge_base",
        "prioritas": 1,
        "selalu": False,
        "catatan_kardinalitas": 'Equality kolom bukan bukti target unik. Periksa PK komposit/cabang, pasangan yang hilang dan beberapa pasangan sebelum JOIN nominal.',
    },
]

# ==========================================================================
# 4. PANDUAN PEMILIHAN SUMBER - verifier tetap aktif
# ==========================================================================
KB_TERLARANG: list[dict[str, Any]] = [
    {
        "id": "TER-01",
        "jenis": "aturan_domain",
        "judul": "Pemilihan tabel atau view berdasarkan bukti",
        "isi": "Nama/prefix view tidak membuktikan lambat atau tidak sah. Pilih sumber yang sesuai definisi dan skema efektif; verifier, EXPLAIN dan timeout tetap berlaku.",
        "kata_kunci": ["view", "cari", "tabel"],
        "tabel": [],
        "sumber": "automotive_thesaurus + schema_mapper.py + verifikasi clone",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "TER-02",
        "jenis": "aturan_domain",
        "judul": "Stok fisik dan ketersediaan ready berbeda",
        "isi": "Gunakan snapshot stok dengan periode/lokasi untuk stok fisik. Tidak adanya referensi penjualan pada kendaraan bukan bukti ready availability. Jika diminta ready, sumber/status ketersediaan harus terkonfirmasi.",
        "kata_kunci": ["stok unit", "ready stock", "inventori", "gudang"],
        "tabel": ["untt_datakendaraan"],
        "sumber": "automotive_thesaurus + schema_mapper.py + verifikasi clone",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "TER-03",
        "jenis": "aturan_domain",
        "judul": "Kolom harus tersedia pada skema cabang",
        "isi": "Jangan mengarang kolom. Ikuti skema efektif; nilai pembelian hpunit bukan otomatis HPP akuntansi. Model memakai untm_model, varian memakai untm_tipe bila relasinya tersedia.",
        "kata_kunci": ["kolom", "salah kolom", "tidak ada"],
        "tabel": ["untt_penjualan"],
        "sumber": "automotive_thesaurus + schema_mapper.py + verifikasi clone",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "TER-04",
        "jenis": "aturan_domain",
        "judul": "Estimasi WO dan nilai faktur berbeda",
        "isi": "totalestimasibiaya adalah estimasi, bukan grandtotal faktur atau pendapatan jasa. Snapshot nol historis tidak membuktikan nilai selalu nol atau permintaan estimasi tidak sah.",
        "kata_kunci": ["totalestimasibiaya", "omzet servis", "estimasi biaya"],
        "tabel": ["srvt_wo", "srvt_faktur"],
        "sumber": "automotive_thesaurus + schema_mapper.py + verifikasi clone",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "TER-05",
        "jenis": "aturan_domain",
        "judul": "Identitas parts dan pekerjaan berbeda",
        "isi": "nama_tasklist bukan identitas pasti produk parts. Periksa sumber kode parts dan master; jangan menukar produk dengan pekerjaan, atau menganggap tabel kosong pada setiap tenant tanpa bukti.",
        "kata_kunci": ["sparepart", "part", "servis"],
        "tabel": ["srvt_wodetail"],
        "sumber": "automotive_thesaurus + schema_mapper.py + verifikasi clone",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "TER-06",
        "jenis": "aturan_domain",
        "judul": "Dukungan klausa `HAVING`",
        "isi": "HAVING didukung oleh verifier v2 untuk memfilter hasil agregasi setelah GROUP BY. Contoh: GROUP BY customer HAVING COUNT(*) > 1. Tabel dan kolom tetap mengikuti whitelist skema.",
        "kata_kunci": ["having", "agregat", "filter"],
        "tabel": [],
        "sumber": "automotive_thesaurus + schema_mapper.py + verifikasi clone",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "TER-07",
        "jenis": "aturan_domain",
        "judul": "Sumber laporan dan tabel fisik",
        "isi": "Tabel maupun view dapat sah jika skema, sumber metrik, periode dan kardinalitasnya sesuai. Jangan menolak hanya karena prefix view, jangan menganggap view resmi bebas duplikasi.",
        "kata_kunci": ["view", "vw_"],
        "tabel": [],
        "sumber": "automotive_thesaurus + schema_mapper.py + verifikasi clone",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "TER-08",
        "jenis": "aturan_domain",
        "judul": "Metadata lewat tool yang diizinkan",
        "isi": "Tool KB menyediakan skema efektif. Query katalog tidak otomatis diizinkan hanya karena PostgreSQL mendukungnya. Jawaban bisnis memerlukan fakta domain, bukan jumlah metadata.",
        "kata_kunci": ["information_schema", "pg_catalog", "skema", "struktur"],
        "tabel": [],
        "sumber": "automotive_thesaurus + schema_mapper.py + verifikasi clone",
        "prioritas": 2,
        "selalu": False,
    },
]

# ==========================================================================
# 5. SKEMA TABEL KUNCI - daftar kolom dari KB global
# ==========================================================================
KB_SKEMA: list[dict[str, Any]] = [
    {
        "id": "SK-01",
        "jenis": "skema",
        "judul": "Skema tabel glbm_cabang",
        "isi": "Table glbm_cabang columns: kode, nama, alamat, logo, kodecompany, kodegrup, longitude, latitude, email, web, notlp, npwp, namanpwp, alamatnpwp, tglkasbank, pkp, aktif, tglsimpan, splitbillfaktur, url_api, apikey, splitbillclosewo, localefaktur, efaktur_url, linkapipayroll, passwordapipayroll, usernameapipayroll, clicked, maksimal_wo, kode_dealer, usernamelmaxapi, passwordlmaxapi, tokenlmaxapi, discasuransi, opl, discconfig, backdatetunai, linkapichecksheet, linkjacbapi, usernamejacbapi, passwordjacbapi, syncjacb, fakturpajakotomatis, kreditlimit, fakturpajakuangmuka, nofakturpajakcabang, maxstepbr, adh, usernamehsdapi, passwordhsdapi, tokenhsdapi, whatsapp, folder_form_service, versijasa, otobitzdatacloud_url, waengine, link_antrian, url_api_wapa_senddocument, link_faktur, config_bp_skipclosepart",
        "kata_kunci": [],
        "tabel": ["glbm_cabang"],
        "sumber": "tenant_knowledge_base:TST_01:176",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-02",
        "jenis": "skema",
        "judul": "Skema tabel glbm_customer",
        "isi": "Table glbm_customer columns: nomor, title, nama, alamat, kelurahan, kecamatan, kota, kodepos, notelpkantor, extention, nofax, notelprumah, nohp, nohp2, noktp, tgllahir, agama, email, titlepic, namapic, alamatpic, kelurahanpic, kecamatanpic, kotapic, kodepospic, notelppic, nohppic, emailpic, npwp, nppkp, pkp, kodeppn, limitkredit, nilaitransaksi, nilaiuangmuka, nilaipelunasan, sisalimit, bisnisproses, kode_top, grupcustomer, pemakai, tglsimpan, tglentryawal, ibu_kandung, alamatnpwp, statusgreeting, customerinternal, flagremove, salesman, supervisor, warganegara, title_npwp, nama_npwp, noktp_pemakai, title_pemakai, nama_pemakai, alamat_pemakai, kelurahan_pemakai, kecamatan_pemakai, kota_pemakai, kodepos_pemakai, notelpkantor_pemakai, extention_pemakai, nofax_pemakai, notelprumah_pemakai, nohp_pemakai, email_pemakai, tgllahir_pemakai, agama_pemakai, pkp_pemakai, title_npwp_pemakai, nama_npwp_pemakai, npwp_pemakai, nppkp_pemakai, alamat_npwp_pemakai, pekerjaan, grupdealer, sumbertop, statuscustomer, aktif, hubcustomerpic, areacustomer, arealain, kategori, tglberakhirkontrak, tglnikah, keterangan, nomorrumah, rt, rw, nomorrumahpic, rtpic, rwpic, nokk, provinsi, provinsipic, kodekelurahan, kodekelurahanpic, email2, tempatlahir, nomor_prospect, kode_cabang, kodesubcabang, kodegrupcabang, kodecompany, tittle_npwp, kawin",
        "kata_kunci": [],
        "tabel": ["glbm_customer"],
        "sumber": "tenant_knowledge_base:TST_01:178",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-03",
        "jenis": "skema",
        "judul": "Skema tabel srvm_mechanic",
        "isi": "Table srvm_mechanic columns: kode, nama, alamat, kelurahan, kecamatan, kota, kodepos, notelprumah, mintarget, aktif, pemakai, tglsimpan, kategori, kodemechanich3s, kode_cabang, kodecompany, kodesubcabang, kodegrupcabang, kode_foreman, inisial",
        "kata_kunci": ["mekanik", "teknisi", "mechanic", "technician"],
        "tabel": ["srvm_mechanic"],
        "sumber": "tenant_knowledge_base:TST_01:922",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-04",
        "jenis": "skema",
        "judul": "Skema tabel srvm_parts",
        "isi": "Table srvm_parts columns: kode, nama, hargabeli, hargajual, cogs, lokasi, maxstock, minstock, status, inventory, nilairoundup, jenis_discount, last_discount, tgl_beli_akhir, tgl_jual_akhir, harga_beli_akhir, harga_jual_akhir, kategori, ket, aktif, pemakai, tglsimpan, uppingpricelevel1, uppingpricelevel2, hargajualinternal, awc, persenawc, jenisbarang, kode_jenisbarang, supplyasuransi, average3bulan, uploadweb, qtysalesawc, kode_cabang, kodesubcabang, kodegrupcabang, kodecompany",
        "kata_kunci": [],
        "tabel": ["srvm_parts"],
        "sumber": "tenant_knowledge_base:TST_01:942",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-05",
        "jenis": "skema",
        "judul": "Skema tabel srvt_faktur",
        "isi": "Table srvt_faktur columns: nomor, tanggal, nomor_wo, nomor_customer, kode_foreman, nama_foreman, kode_mechanic, tambahanpekerjaan, total_parts, total_opl, total_bahan, total_jasa, tambahan_jasa, total, persendisc, discount, dpp, ppn, grandtotal, nilaikwitansi, nofakpajak, tglppn, tgljttempo, saran, batal, keteranganbatal, userbatal, tglbatal, cetakanke, pemakai, tglsimpan, tampilmonitorboard, materai, jenisservice, nosms, nosms2, nosms3, statuspekerjaan, nilaivoc, followup, pemakaifollowup, tglfollowup, tglsimpanfollowup, reminder, pemakaireminder, tglreminder, tglsimpanreminder, nomorpreprinted, odmeter, transfer, tgltransfer, nohistorysms01, nohistorysms02, nohistorysms03, panggil, kode_cabang, icnotlp, trfgl, trfglretur, trfgl2, trfgl2retur, claimpoint, noclaimpoint, sarancustomer, puas, status, calling, tglreminderulang, catatanqc, followupcco01, followupcco02, followupcco03, followupcco04, followupcco05, nomor_voucher, trfapp, trfbatalapp, trfpoint, trfpointbatal, point, pointbatal, nomor_member, nohistorywa01, nohistorywa02, nohistorywa03, nohistorywa04, nohistorywa05, nohistorywa06, nohistorywa07, nohistorywa08, nohistorywa09, nomorrrn, statusqrispayment, claimvoucher, claimvoucher2, nomor_voucher2, kodesubcabang, kodecompany, kodegrupcabang, noreferensi, filepdf, dpplainlain",
        "kata_kunci": [],
        "tabel": ["srvt_faktur"],
        "sumber": "tenant_knowledge_base:TST_01:1040",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-06",
        "jenis": "skema",
        "judul": "Skema tabel srvt_fakturdetail",
        "isi": "Table srvt_fakturdetail columns: nomor_faktur, nomor_referensi, kode_referensi, jenis, nama_referensi, qty, harga, persendiscperitem, discountperitem, subtotal, cogs, kode_mechanic, nama_mechanic, pemakai, tglsimpan, ppnsubtotal, nomor_closewo, discsmartpack",
        "kata_kunci": ["servis", "mekanik", "teknisi", "mechanic", "technician"],
        "tabel": ["srvt_fakturdetail"],
        "sumber": "tenant_knowledge_base:TST_01:1045",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-07",
        "jenis": "skema",
        "judul": "Skema tabel srvt_stockparts",
        "isi": "Table srvt_stockparts columns: periode, kode_parts, stockawal, masuk, keluar, booking, outstandinggi, qtypick, backorder, cogs, totalsaldoawal, cogsstd, kode_cabang, kodesubcabang, kodecompany, kodegrupcabang, qtykirim, qtyterima",
        "kata_kunci": [],
        "tabel": ["srvt_stockparts"],
        "sumber": "tenant_knowledge_base:TST_01:1260",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-08",
        "jenis": "skema",
        "judul": "Skema tabel srvt_wo",
        "isi": "Table srvt_wo columns: nomor, nomor_estimasi, nomorurut, tanggal, nopolisi, tahunpembuatan, nomor_customer, namastnk, alamatstnk, keluhan, odmeter, pemeriksaan, izingantipart, claimasuransi, nopolisasuransi, tglberakhir, kodeasuransi, namaasuransi, alamatasuransi, upasuransi, pekerjaantambahan, estimasiselesai, estimasipartregular, estimasiparttambahan, estimasibahanregular, estimasibahantambahan, estimasijasaregular, estimasijasatambahan, totalestimasibiaya, nilaikwitansium, warranty, inventaris, closeparts, status, claimwo, nowoclaim, kode_foreman, nama_foreman, kode_mechanic, penerima, batal, keteranganbatal, userbatal, tglbatal, pemakai, tglsimpan, wointernal, noaccpj, jenisservice, lainlain, statustunggu, mediareminder, intervalreminder, bodypaint, booking, campaign, noantrian, pengambilannomor, pelayanan, pelayanansebelumnya, closepartsbahan, member, nomorpreprinted, diagnosa, nomortwms, aktifitasservice, fasilitasservice, privilege, nohistorysms01, nohistorysms02, nohistorysms03, nomor_member, smartplus, nobooking, kode_cabang, tglclosewo, memberamc, namapic, nohppic, kodedealer, saran, paketcermat, statuscampaign, membermbf, privilegeservice, privilegesales, membercompliment, privilegeunit, kuponservice, norangka, materai, namapaket, keterangan, kodepromo, rekanan, campaigndealer, campaignhpm, trfapp, trfbatalapp, cetakanke, approvedcetakulang, userapprovedcetakulang, tglapprovedcetakulang, kelipatanpm, trfpoint, trfpointbatal, point, pointbatal, tampilapp, notif, approved, userapproved, tglapproved, nohistorywa01, nohistorywa02, nohistorywa03, userclosewo, kuponcafe, autoprint, pc, pcm, kodesubcabang, kodecompany, kodegrupcabang, statuspekerjaan, tambahan_waktu, nosertifikat, billto, nochecksheet, reqpajak, hondaecare, experience",
        "kata_kunci": [],
        "tabel": ["srvt_wo"],
        "sumber": "tenant_knowledge_base:TST_01:1291",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-09",
        "jenis": "skema",
        "judul": "Skema tabel srvt_wodetail",
        "isi": "Table srvt_wodetail columns: nomor_wo, kode_tasklist, nama_tasklist, part, bahan, jasa, harga_frt, jam, faktur, pemakai, tglsimpan, persendiscperitem, discountperitem, subtotal, kode_mekanik",
        "kata_kunci": [],
        "tabel": ["srvt_wodetail"],
        "sumber": "tenant_knowledge_base:TST_01:1297",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-10",
        "jenis": "skema",
        "judul": "Skema tabel untm_salesman",
        "isi": "Table untm_salesman columns: kode, nama, nrp, nohp, status, jenis, tglmasuk, kode_supervisor, aktif, min_target, max_target, min_target_supervisor, pemakai, tglsimpan, nohp2, targetpoint, kodesalesmanh3s, tandatangan, kode_cabang, kodesubcabang, kodegrupcabang, kodecompany",
        "kata_kunci": [],
        "tabel": ["untm_salesman"],
        "sumber": "tenant_knowledge_base:TST_01:1432",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-11",
        "jenis": "skema",
        "judul": "Skema tabel untm_tipe",
        "isi": "Table untm_tipe columns: kode, kode_dealer, nama, versi, point, sedan, kode_model, kode_jenis, kode_bbn, kode_karoseri, minimaldp, maksimaldiskon, leadtimeincentive, hjunit, hjunitind, hpunit, hpunitind, hppbm, kode_top, default_rangka, default_mesin, aktif, pemakai, tglsimpan, kode_toppembelian, reserved, kodekelas, cckendaraan, nilaifakh3s, noaccpersediaan, noaccpenjualan, noacchpp, cadanganfakturpajak, trf, trfbatal, kodetipeh3s, insentifbstk, bahanbakar, isicylinder, umurpasif",
        "kata_kunci": [],
        "tabel": ["untm_tipe"],
        "sumber": "tenant_knowledge_base:TST_01:1435",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-12",
        "jenis": "skema",
        "judul": "Skema tabel untt_datakendaraan",
        "isi": "Table untt_datakendaraan columns: norangka, nomesin, nokunci, kode_tipe, versi, specup, kode_warna, kode_karoseri, nomor_supplier, noregatpm, nodoatpm, tgldoatpm, hpdpp, hpppn, hpunit, hppbm, hppph22, hpbbn, hpaccsmd, hpppnaccsmd, hptotalaccsmd, hpkaroseri, hpaccessories, hpasuransi, hpppnkaroseri, hpppnaccessories, hpppnasuransi, hjunit, hjkaroseri, hjaccessories, hjexpedisi, hjbbn, hjlanggarwilayah, hjnomorkhusus, hjuppingprice, hjasuransi, hjprovisi, hjpbm, hjdpp, hjppn, diskon, hjakhir, exkaroseri, keterangan, kode_asal, nodasal, tgldasal, nopembelian, tglpembelian, notransferin, tgltransferin, notransferout, tgltransferout, nomatching, tglmatching, nopenjualan, tglpenjualan, tgljttempo, nokaroseri, tglkaroseri, tglkaroseriselesai, kodestatus, kode_lokasi, kode_pemilik, kode_lot, indirect, pemakai, tglsimpan, hppmd, permohonanfakturmd, thnpembuatan, nosrtjalanexpedisi, tglsrtjalanexpedisi, gesek, tglestimasikembali, statusbatalan, kode_cabang, kode_warnainterior, kodesubcabang, kodegrupcabang, kodecompany, hjdpplainlain",
        "kata_kunci": [],
        "tabel": ["untt_datakendaraan"],
        "sumber": "tenant_knowledge_base:TST_01:1480",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-13",
        "jenis": "skema",
        "judul": "Skema tabel untt_pembelian",
        "isi": "Table untt_pembelian columns: nomor, norangka, tanggal, kode_asal, nodasal, tgldasal, kode_lokasi, hpdpp, hpppn, hpunit, hpkaroseri, hpaccessories, hppbm, hppph22, tglppn, hpunitkoreksi, hppbmkoreksi, hppph22koreksi, keterangan, history_lokasi, history_pemilik, gudang, indirect, pemakai, tglsimpan, invoice, userinvoice, tglinvoice, batalinvoice, userbatalinvoice, tglbatalinvoice, batal, nomorbatal, keteranganbatal, userbatal, tglbatal, cetak, catakbatal, nofakpajak, noinvoice, tglposting, tglppnacc, nofakpajakacc, noinvoiceacc, tglpostingacc, tgljttempoacc, tgljttempounit, invoiceacc, userinvoiceacc, tglinvoiceacc, retur, userretur, tglretur, nomorretur, penanggungjawab, jabatan, marginunit, tglsrtjalanexpedisi, nosrtjalanexpedisi, warehousein, nomor_warehouse, trfgl, trfglretur, noreferensi, userupdate, tglupdate, kode_cabang, kodesubcabang, kodegrupcabang, kodecompany",
        "kata_kunci": [],
        "tabel": ["untt_pembelian"],
        "sumber": "tenant_knowledge_base:TST_01:1567",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-14",
        "jenis": "skema",
        "judul": "Skema tabel untt_penjualan",
        "isi": "Table untt_penjualan columns: nomor, nomor_matching, norangka, tanggal, nomor_pesanan, hpbbn, hjunit, hjkaroseri, hjaccessories, hjexpedisi, diskon, hjpbm, hjdpp, hjbbn, hjlanggarwilayah, hjnomorkhusus, hjuppingprice, hjprovisi, hjppn, hjakhir, nilaikwitansium, nilaikwitansifaktur, nilaippnum, tgljttempo, kode_salesman, kode_supervisor, keterangan, disetujuioleh, history_lokasi, history_pemilik, dst, namadst, alamatdst, kelurahandst, kecamatandst, kotadst, kodeposdst, notelpdst, extentiondst, userdst, tgldst, dstk, keterangandstk, userdstk, tgldstk, fakturpolisi, gudang, point, h_jual_standard, pemakai, tglsimpan, batal, nomorbatal, keteranganbatal, userbatal, tglbatal, indirect, cetak, catakbatal, tglppn, nofakpajak, cetakfakturpajak, retur, userreturunit, tglreturunit, nilaikwitansiumcust, nilaikwitansifakturcust, kwitansi, nilaikwitansi, nokwitansicustomer, tglkwitansicustomer, cetakanke, approvedbpkb, userapprovedbpkb, tglapprovedbpkb, kode_cabang, refund, incentive, trfgl, trfglretur, approvedbstk, userapprovedbstk, tglapprovedbstk, claimpoint, noclaimpoint, claimvoucher, nomor_voucher, trfpoint, trfpointbatal, pointbatal, kodesubcabang, kodegrupcabang, kodecompany, checkdisctambahan, disctambahan, pengajuanbstk, surat_jalan_no, hjdpplainlain",
        "kata_kunci": [],
        "tabel": ["untt_penjualan"],
        "sumber": "tenant_knowledge_base:TST_01:1596",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-15",
        "jenis": "skema",
        "judul": "Skema tabel untt_pesanankendaraan",
        "isi": "Table untt_pesanankendaraan columns: nomor, tanggal, nomor_customer, jeniscustomer, titlepenerima, namapenerima, alamatpenerima, kelurahanpenerima, kecamatanpenerima, kotapenerima, kodepospenerima, namastnk, alamatstnk1, alamatstnk2, alamatstnk3, kode_tipe, kode_warna, kode_karoseri, jumlah, hargaperunit, hargaaccessories, biayalanggarwilayah, biayanomorkhusus, biayauppingprice, biayaexpedisi, biayabaliknama, hargatotal, nilaikwitansi, jenispenjualan, asuransi, pemerintahan, offtheroad, kode_salesman, kode_supervisor, keterangan, reserved, nomor_reserved, jumlahmatching, jumlahpenjualan, approved, userapproved, tglapproved, approvedkredit, noappkredit, userapprovedkredit, tglapprovedkredit, indirect, pemakai, tglsimpan, batal, keteranganbatal, userbatal, tglbatal, dealer, nosms, namamediator, nilaikomisi, nilaikwitansiumcust, cetakfakturpajak, nofakturpajak, tglppn, tglblanko, discount, discunit, discaccs, noktpstnk, nohpstnk, approvedrevisi, userapprovedrevisi, tglapprovedrevisi, keteranganapprovedrevisi, norangka_automatching, nilaiumfakturpajak, alasanrevisi, spkh3s, tahunkendaraan, norangka_autoreserved, alamatstnk4, tanggalh3s, noantrian, asalprospect, cashback, spkpasif, userspkpasif, tglspkpasif, spkmobile, kode_cabang, reject, userreject, tglreject, alasanreject, kode_bank, nomor_prospect, virtualaccount, disccashback, feekomisi, statusverifikasi, verifikasi1, noteverifikasi1, userverifikasi1, tglverifikasi1, verifikasi2, noteverifikasi2, userverifikasi2, tglverifikasi2, testdrive, tipepembeli, pendidikanpembeli, paketcermat, variasi, subsidimobkas, kode_asuransi, pekerjaanstnk, umurstnk, discunitinternal, kode_wilayah, discpo, namapemakai, nohppemakai, statusapproval, cekfisik, nokkstnk, alamatstnk5, kodeposstnk, kodekelurahanstnk, alasanbatal, tglawalestimasikirim, tglakhirestimasikirim, kodekelurahanpenerima, provinsipenerima, emailstnk, statusverifikasifinal, alasanlangwil, tujuanpembelian, sumberdana, no_booking_hsd, kodesubcabang, kodegrupcabang, kodecompany, kode_warnainterior, namadisc1, jmldisc1, namadisc2, jmldisc2, namadisc3, jmldisc3, namadisc4, jmldisc4, jenispaket, tipepaket, pilihanoli, tenor, nilaisubsidi, keteranganbatalh3s, alasanbatalh3s, userbatalh3s, tglbatalh3s, potunai, spbpkb, pengajuanfaktur, serahterimadoc, userserahterimadoc, tglserahterimadoc, kode_salesmanh3s",
        "kata_kunci": [],
        "tabel": ["untt_pesanankendaraan"],
        "sumber": "tenant_knowledge_base:TST_01:1605",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-16",
        "jenis": "skema",
        "judul": "Skema tabel untt_pembelian (kolom kunci)",
        "isi": "Table untt_pembelian columns: nomor (nomor transaksi), norangka (nomor rangka), hpdpp (nilai DPP tersimpan), hpppn (PPN tersimpan), hpunit (nilai pembelian unit tersimpan, tidak selalu sama dengan hpdpp + hpppn)",
        "kata_kunci": [],
        "tabel": ["untt_pembelian"],
        "sumber": "tenant_knowledge_base:TST_01:7222",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "SK-17",
        "jenis": "skema",
        "judul": "Skema tabel untt_penjualan (kolom kunci)",
        "isi": "Table untt_penjualan columns: nomor, tanggal, batal, retur, hjakhir, hjdpp, hjppn, hjunit, diskon",
        "kata_kunci": [],
        "tabel": ["untt_penjualan"],
        "sumber": "tenant_knowledge_base:TST_01:7223",
        "prioritas": 3,
        "selalu": False,
    },
]

# ==========================================================================
# 6. ATURAN BISNIS KB GLOBAL
# ==========================================================================
KB_ATURAN_GLOBAL: list[dict[str, Any]] = [
    {
        "id": "GB-01",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #2404",
        "isi": "penjualan or sales is usually in untt_* or related transaction tables, not only glbm_customer.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:2404",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-02",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #2405",
        "isi": "cabang or branch maps to table glbm_cabang.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:2405",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-03",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #2406",
        "isi": "pelanggan or customer maps to table glbm_customer.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:2406",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-04",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #9643",
        "isi": "revenue penjualan unit maps to nilai akhir faktur penjualan SUM(untt_penjualan.hjakhir), periode tanggal penjualan. Default transaksi valid non-batal dan non-retur. Bruto/neto serta dashboard tanpa retur adalah definisi berbeda yang memerlukan kebijakan sumber, jangan dianggap sama dengan nilai valid.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9643",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-05",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #9644",
        "isi": "spk outstanding maps to SPK non-batal dengan COALESCE(jumlahpenjualan,0)=0 untuk definisi standar lokal. Bila diminta belum ada faktur valid, periksa penjualan non-batal/non-retur; ini berbeda dari belum ada faktur apa pun. Pemenuhan sebagian membutuhkan sisa jumlah sesuai definisi permintaan.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9644",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-06",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #9645",
        "isi": "spk batal maps to SPK batal = COUNT(untt_pesanankendaraan) dengan filter batal = true.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9645",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-07",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #9646",
        "isi": "penjualan tunai maps to jenis pembiayaan yang harus mengikuti mapping kode resmi cabang. Kode bank kosong tidak membuktikan tunai. Data lokal menunjukkan jenispenjualan 0/1, tetapi arti kode untuk tenant lain belum disahkan; gunakan sumber aplikasi/master atau minta klarifikasi spesifik, jangan menebak dari korelasi.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9646",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-08",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #9648",
        "isi": "revenue servis maps to nilai total faktur servis SUM(srvt_faktur.grandtotal), tanggal faktur dan faktur non-batal. Komponen pendapatan jasa memakai total_jasa dan berbeda dari total faktur. Pengakuan pendapatan akuntansi memerlukan kebijakan resmi yang sesuai.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9648",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-09",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #9649",
        "isi": "laba kotor bengkel maps to pendapatan dikurangi biaya yang terkonfirmasi dalam scope sama. grandtotal-discount tidak membuktikan laba kotor karena tidak mengurangi biaya pokok. Jika sumber biaya belum tersedia minta definisi/sumber biaya spesifik, jangan mengganti laba dengan omzet. Nilai nol estimasi WO adalah observasi snapshot lokal, bukan sifat permanen kolom.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9649",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-10",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #9650",
        "isi": "unit entry wo maps to jumlah kunjungan WO non-batal. Hitung identitas WO satu kali, tanggal WO. Pada TST_01 lokal nomor unik saat audit, tetapi PK fisik komposit sehingga uniqueness tidak boleh diasumsikan lintas cabang. Gunakan identitas sumber yang terbukti.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9650",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-11",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #9651",
        "isi": "sisa stok part maps to stockawal+masuk-keluar dari srvt_stockparts per periode dan lokasi/cabang. Jangan jumlahkan snapshot lintas periode. Stok terkini memakai snapshot terakhir yang tersedia dalam scope dan menyebut periode data, bukan menganggapnya tanggal hari ini.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9651",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-13",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #9655",
        "isi": "rata-rata per faktur maps to rata-rata per faktur servis non-batal = SUM(kolom)/COUNT(faktur): jasa dari total_jasa, parts dari total_parts, revenue dari grandtotal (tabel srvt_faktur).",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9655",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-14",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #9656",
        "isi": "laba unit resmi maps to definisi laporan yang dipilih. Komponen labaunit vw_detailprofit lokal memakai hjdpp-hjaccessories-hpdpp, tetapi view juga memproses retur dan komponen lain. Dashboard profit memakai hjdpp-hpdpp. Jangan menyamakan kedua laporan atau menyebut selisih bruto hjakhir-hpunit sebagai laba resmi. Jika sumber/kebijakan belum jelas, ajukan klarifikasi spesifik.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9656",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-15",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #9657",
        "isi": "Pemisahan GR/BP belum terverifikasi dan belum punya mapping bisnis yang disahkan. Jangan menyimpulkan kategori dari bodypaint atau jenisservice. Periksa sumber mapping cabang atau tanyakan pemetaan yang diperlukan, tanpa mengganti kategori dengan metrik lain.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9657",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-16",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #9664",
        "isi": "service advisor SA maps to penanggung jawab WO adalah kolom srvt_wo.penerima (BUKAN namapic, BUKAN nama_foreman, BUKAN kode_mechanic). Hitung WO per SA dengan GROUP BY penerima.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9664",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GB-17",
        "jenis": "aturan_domain",
        "judul": "Aturan KB global #16895",
        "isi": "revenue dealer gabungan maps to total dari komponen yang terbukti tidak tumpang tindih dan memakai basis/status/periode yang sesuai. Parts merupakan komponen faktur servis; jangan menjumlahkan lagi nilai parts WO di atas grandtotal faktur servis. Accessories unit nol tidak membuktikan servis dan parts terpisah. Sajikan rincian sumber atau ajukan klarifikasi definisi total bila pemisahannya belum tersedia.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:16895",
        "prioritas": 2,
        "selalu": False,
    },
    {
        "id": "GP-scope",
        "jenis": "aturan_global",
        "judul": "Aturan umum lintas tenant",
        "isi": "Bedakan tidak ada baris, NULL, transaksi bernilai nol dan kalender buatan bernilai nol. Ringkasan sampel atau hasil terpotong tidak mewakili seluruh data. Hasil parsial menyebut bagian yang belum terjawab.\nGunakan skema efektif cabang yang sedang dipilih. Nama tabel, kolom dan hubungan data harus berasal dari KB atau skema cabang, bukan tebakan.\nJawab seluruh bagian permintaan: domain, metrik, periode per domain, dimensi, pengecualian, ranking dan jumlah. Perintah lanjutan hanya mengubah bagian yang disebut; topik baru tidak membawa filter lama.\nJika makna metrik, sumber, periode atau dimensi belum dapat ditentukan dari pertanyaan dan konteks, ajukan satu klarifikasi spesifik. Kegagalan teknis tidak disamarkan sebagai ambiguitas.\nBedakan kunjungan, faktur, transaksi, kuantitas, nilai bruto, nilai sebelum pajak dan komponen nilai. Definisi sumber dan kode bisnis mengikuti KB tenant; jangan menukar ukuran agar query berhasil.\nEquality kolom bukan bukti hubungan satu-ke-satu. Jaga grain dan identitas fakta, periksa kunci komposit dan pasangan yang hilang atau ganda sebelum JOIN dan agregasi nominal.\nGunakan tanggal sumber yang ditetapkan untuk metrik, rentang awal inklusif dan akhir eksklusif. Pengelompokan bulanan tidak mengubah periode atau dasar tanggal. Scope domain yang eksplisit berbeda tetap dipertahankan.\nPertanyaan data menghasilkan SQL dari AI yang dikonfigurasi. SQL harus lolos verifier dan dieksekusi read-only dalam batas akses, waktu dan baris yang berlaku. Contoh SQL dalam KB bukan izin replay otomatis.\nDefinisi, kebijakan dan observasi historis mempunyai jenis bukti berbeda. Sebutkan sumber, scope dan tanggal bukti. Korelasi data tidak mengesahkan mapping kode atau kebijakan akuntansi; angka historis bukan hasil query terkini.\nHutang berarti accounts payable dan piutang berarti accounts receivable. Sumber saldo, populasi transaksi serta tanggal cut-off mengikuti definisi tenant.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "global_knowledge_base:16896,global_knowledge_base:2398,global_knowledge_base:2407,global_knowledge_base:16898,global_knowledge_base:16899,global_knowledge_base:16900,global_knowledge_base:9654,global_knowledge_base:2399,global_knowledge_base:16901,global_knowledge_base:2402",
        "prioritas": 2,
        "selalu": True,
    },
]

# ==========================================================================
# 7. CONTOH SQL DAN KLARIFIKASI - baca scope dan bukti masing-masing
# ==========================================================================
KB_CONTOH_SQL: list[dict[str, Any]] = [
    {
        "id": "CS-01",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: berikan data pembelian 2025 dan 2026 diurutkan berdasarkan tanggal invoice",
        "isi": "Pertanyaan: berikan data pembelian 2025 dan 2026 diurutkan berdasarkan tanggal invoice\nSQL:\nSELECT nomor,tglinvoice,norangka,hpunit,hpdpp,hpppn FROM untt_pembelian WHERE tglinvoice>='2025-01-01' AND tglinvoice<'2027-01-01' AND NOT COALESCE(batal,false) AND NOT COALESCE(retur,false) ORDER BY tglinvoice DESC,nomor",
        "kata_kunci": [],
        "tabel": ["untt_pembelian"],
        "sumber": "tenant_knowledge_base:TST_01:2",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'query_example', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-02",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: sales data for 3 month for jan until march 2026",
        "isi": "Pertanyaan: sales data for 3 month for jan until march 2026\nSQL:\nSELECT TO_CHAR(DATE_TRUNC('month',tanggal),'YYYY-MM') AS bulan,COUNT(*) AS jumlah_faktur,SUM(hjakhir) AS total_hjakhir FROM untt_penjualan WHERE tanggal>='2026-01-01' AND tanggal<'2026-04-01' AND NOT COALESCE(batal,false) AND NOT COALESCE(retur,false) GROUP BY DATE_TRUNC('month',tanggal) ORDER BY DATE_TRUNC('month',tanggal)",
        "kata_kunci": [],
        "tabel": ["untt_penjualan"],
        "sumber": "tenant_knowledge_base:TST_01:4",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'query_example', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-03",
        "jenis": "glosarium",
        "judul": "Klarifikasi: coba tampilkan top5 customer?",
        "isi": "Klarifikasi coba tampilkan top5 customer?: Top customer membutuhkan ukuran yang belum disebut: jumlah unit, frekuensi transaksi, atau nominal pembelian? AI menanyakan ukuran spesifik berdasarkan konteks; jangan otomatis memilih nilaitransaksi master.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:5",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'clarification', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-04",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: List cabang or branches",
        "isi": "Pertanyaan: List cabang or branches\nSQL:\nSELECT kode,nama FROM glbm_cabang ORDER BY kode",
        "kata_kunci": [],
        "tabel": ["glbm_cabang"],
        "sumber": "tenant_knowledge_base:TST_01:6",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'query_example', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-05",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: Berapa jumlah customer?",
        "isi": "Pertanyaan: Berapa jumlah customer?\nSQL:\nSELECT COUNT(*) AS jumlah FROM glbm_customer",
        "kata_kunci": [],
        "tabel": ["glbm_customer"],
        "sumber": "tenant_knowledge_base:TST_01:7",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-07",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: Tren penjualan unit dan omzet per bulan",
        "isi": "Pertanyaan: Tren penjualan unit dan omzet per bulan\nSQL:\nSELECT TO_CHAR(DATE_TRUNC('month',tanggal),'YYYY-MM') AS bulan,\nCOUNT(nomor) AS volume_unit,SUM(hjakhir) AS total_omzet FROM untt_penjualan\nWHERE NOT COALESCE(batal,false) AND NOT COALESCE(retur,false) GROUP BY DATE_TRUNC('month',tanggal) ORDER BY DATE_TRUNC('month',tanggal)",
        "kata_kunci": [],
        "tabel": ["untt_penjualan"],
        "sumber": "tenant_knowledge_base:TST_01:9632",
        "prioritas": 3,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'query_example', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-09",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: Top 10 sparepart menurut nilai DPP pada faktur servis",
        "isi": "Pertanyaan: Top 10 sparepart menurut nilai DPP pada faktur servis\nSQL:\nWITH parts AS (\nSELECT kode,kode_cabang,CASE WHEN COUNT(DISTINCT nama)=1 THEN MIN(nama) ELSE NULL END AS nama\nFROM srvm_parts GROUP BY kode,kode_cabang)\nSELECT fd.kode_referensi AS kode_parts,f.kode_cabang,\nCOALESCE(p.nama,'Nama parts belum tersedia') AS nama_parts,\nSUM(fd.qty) AS jumlah_parts,SUM(fd.subtotal) AS nilai_dpp_parts\nFROM srvt_fakturdetail fd JOIN srvt_faktur f ON f.nomor=fd.nomor_faktur\nLEFT JOIN parts p ON p.kode=fd.kode_referensi AND p.kode_cabang=f.kode_cabang\nWHERE fd.jenis=1 AND NOT COALESCE(f.batal,false)\nGROUP BY fd.kode_referensi,f.kode_cabang,p.nama\nORDER BY nilai_dpp_parts DESC,fd.kode_referensi,f.kode_cabang LIMIT 10",
        "kata_kunci": [],
        "tabel": ["parts", "srvm_parts", "srvt_faktur", "srvt_fakturdetail"],
        "sumber": "tenant_knowledge_base:TST_01:9634",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'query_example', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-10",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: Top 10 customer dengan pembelian unit terbanyak",
        "isi": "Pertanyaan: Top 10 customer dengan pembelian unit terbanyak\nSQL:\nSELECT c.nomor AS kode_customer,c.nama AS nama_customer,\nCOUNT(p.nomor) AS total_unit_dibeli,SUM(p.hjakhir) AS total_pembelian\nFROM untt_penjualan p JOIN untt_pesanankendaraan spk ON spk.nomor=p.nomor_pesanan\nJOIN glbm_customer c ON c.nomor=spk.nomor_customer\nWHERE NOT COALESCE(p.batal,false) AND NOT COALESCE(p.retur,false)\nGROUP BY c.nomor,c.nama ORDER BY total_unit_dibeli DESC,c.nomor LIMIT 10",
        "kata_kunci": [],
        "tabel": ["glbm_customer", "untt_penjualan", "untt_pesanankendaraan"],
        "sumber": "tenant_knowledge_base:TST_01:9635",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'query_example', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-11",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: Bandingkan pembelian unit kendaraan tahun 2025 dan 2026",
        "isi": "Pertanyaan: Bandingkan pembelian unit kendaraan tahun 2025 dan 2026\nSQL:\nSELECT EXTRACT(YEAR FROM tglinvoice)::int AS tahun_invoice,\nCOUNT(*) AS jumlah_transaksi,SUM(hpunit) AS nilai_pembelian_tercatat\nFROM untt_pembelian WHERE tglinvoice>='2025-01-01' AND tglinvoice<'2027-01-01'\nAND NOT COALESCE(batal,false) AND NOT COALESCE(retur,false) GROUP BY EXTRACT(YEAR FROM tglinvoice)::int ORDER BY tahun_invoice",
        "kata_kunci": [],
        "tabel": ["tglinvoice", "untt_pembelian"],
        "sumber": "tenant_knowledge_base:TST_01:9636",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'query_example', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-12",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: Stok fisik unit per tipe, warna dan lokasi pada periode terakhir tersedia",
        "isi": "Pertanyaan: Stok fisik unit per tipe, warna dan lokasi pada periode terakhir tersedia\nSQL:\nWITH periods AS (SELECT kode_cabang, kodesubcabang, kodegrupcabang, kodecompany,MAX(periode) AS periode FROM untt_stockfisikkendaraan GROUP BY kode_cabang, kodesubcabang, kodegrupcabang, kodecompany) SELECT s.periode,s.kode_tipe, s.kode_warna, s.kode_cabang, s.kodesubcabang, s.kodegrupcabang, s.kodecompany,(s.stockawal+s.masuk-s.keluar) AS sisa_stok FROM untt_stockfisikkendaraan s JOIN periods p ON s.periode=p.periode AND s.kode_cabang=p.kode_cabang AND s.kodesubcabang=p.kodesubcabang AND s.kodegrupcabang=p.kodegrupcabang AND s.kodecompany=p.kodecompany ORDER BY sisa_stok,s.periode",
        "kata_kunci": [],
        "tabel": ["periods", "untt_stockfisikkendaraan"],
        "sumber": "tenant_knowledge_base:TST_01:9637",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'query_example', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-13",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: Stok sparepart <= 5 pada periode terakhir tersedia per lokasi",
        "isi": "Pertanyaan: Stok sparepart <= 5 pada periode terakhir tersedia per lokasi\nSQL:\nWITH periods AS (SELECT kode_cabang, kodesubcabang, kodegrupcabang, kodecompany,MAX(periode) AS periode FROM srvt_stockparts GROUP BY kode_cabang, kodesubcabang, kodegrupcabang, kodecompany) SELECT s.periode,s.kode_parts, s.kode_cabang, s.kodesubcabang, s.kodegrupcabang, s.kodecompany,(s.stockawal+s.masuk-s.keluar) AS sisa_stok FROM srvt_stockparts s JOIN periods p ON s.periode=p.periode AND s.kode_cabang=p.kode_cabang AND s.kodesubcabang=p.kodesubcabang AND s.kodegrupcabang=p.kodegrupcabang AND s.kodecompany=p.kodecompany WHERE (s.stockawal+s.masuk-s.keluar)<=5 ORDER BY sisa_stok,s.periode",
        "kata_kunci": [],
        "tabel": ["periods", "srvt_stockparts"],
        "sumber": "tenant_knowledge_base:TST_01:9638",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'query_example', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-14",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: Tampilkan 5 model mobil dengan penjualan tertinggi",
        "isi": "Pertanyaan: Tampilkan 5 model mobil dengan penjualan tertinggi\nSQL:\nWITH vehicles AS (\nSELECT norangka,CASE WHEN COUNT(DISTINCT kode_tipe)=1 THEN MIN(kode_tipe) ELSE NULL END AS kode_tipe\nFROM untt_datakendaraan GROUP BY norangka)\nSELECT m.kode AS kode_model,COALESCE(m.nama,'Model belum tersedia') AS nama_model,\nCOUNT(p.nomor) AS unit_terjual,SUM(p.hjakhir) AS total_omzet\nFROM untt_penjualan p LEFT JOIN vehicles v ON v.norangka=p.norangka\nLEFT JOIN untm_tipe t ON t.kode=v.kode_tipe LEFT JOIN untm_model m ON m.kode=t.kode_model\nWHERE NOT COALESCE(p.batal,false) AND NOT COALESCE(p.retur,false)\nGROUP BY m.kode,m.nama ORDER BY unit_terjual DESC,m.kode LIMIT 5",
        "kata_kunci": [],
        "tabel": ["untm_model", "untm_tipe", "untt_datakendaraan", "untt_penjualan", "vehicles"],
        "sumber": "tenant_knowledge_base:TST_01:9641",
        "prioritas": 3,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'query_example', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-16",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: Berapa total revenue penjualan unit tahun 2025?",
        "isi": "Pertanyaan: Berapa total revenue penjualan unit tahun 2025?\nSQL:\nSELECT COUNT(*) AS unit,SUM(hjakhir) AS omzet,SUM(diskon) AS diskon FROM untt_penjualan WHERE tanggal>='2025-01-01' AND tanggal<'2026-01-01' AND NOT COALESCE(batal,false) AND NOT COALESCE(retur,false)",
        "kata_kunci": [],
        "tabel": ["untt_penjualan"],
        "sumber": "tenant_knowledge_base:TST_01:9658",
        "prioritas": 3,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'query_example', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-18",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: Berapa SPK outstanding dan batal tahun 2025?",
        "isi": "Pertanyaan: Berapa SPK outstanding dan batal tahun 2025?\nSQL:\nSELECT count(*) AS total, count(*) FILTER (WHERE batal) AS batal, count(*) FILTER (WHERE NOT coalesce(batal, false) AND coalesce(jumlahpenjualan, 0) = 0) AS outstanding FROM untt_pesanankendaraan WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01'",
        "kata_kunci": [],
        "tabel": ["untt_pesanankendaraan"],
        "sumber": "tenant_knowledge_base:TST_01:9660",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-19",
        "jenis": "glosarium",
        "judul": "Klarifikasi: Komposisi leasing SPK tahun 2025 termasuk tunai?",
        "isi": "Klarifikasi Komposisi leasing SPK tahun 2025 termasuk tunai?: Komposisi leasing termasuk tunai memerlukan mapping jenis pembiayaan yang disahkan. Kode bank kosong tidak membuktikan tunai. Jika mapping tersedia hitung kategori tunai tersendiri tanpa menghilangkannya lewat LIMIT; jika belum, tanyakan pemetaan kode spesifik.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9661",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'clarification', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-20",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: Berapa umur piutang per bucket keterlambatan?",
        "isi": "Pertanyaan: Berapa umur piutang per bucket keterlambatan?\nSQL:\nSELECT coalesce(sum(belumjt), 0) AS belum_jt, coalesce(sum(jtsampai30), 0) AS jt30, coalesce(sum(jtsampai60), 0) AS jt60, coalesce(sum(jtsampai90), 0) AS jt90, coalesce(sum(jtlebih90), 0) AS jt_lebih90 FROM srv_vw_daftarumurpiutang",
        "kata_kunci": [],
        "tabel": ["srv_vw_daftarumurpiutang"],
        "sumber": "tenant_knowledge_base:TST_01:9662",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-21",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: Rata-rata jasa dan parts per faktur servis tahun 2025?",
        "isi": "Pertanyaan: Rata-rata jasa dan parts per faktur servis tahun 2025?\nSQL:\nSELECT COUNT(*) AS jumlah_faktur,AVG(total_jasa) AS rata_rata_jasa,AVG(total_parts) AS rata_rata_parts,COUNT(total_jasa) AS faktur_dengan_nilai_jasa,COUNT(total_parts) AS faktur_dengan_nilai_parts FROM srvt_faktur WHERE tanggal>='2025-01-01' AND tanggal<'2026-01-01' AND NOT COALESCE(batal,false)",
        "kata_kunci": [],
        "tabel": ["srvt_faktur"],
        "sumber": "tenant_knowledge_base:TST_01:9663",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'query_example', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-22",
        "jenis": "glosarium",
        "judul": "Klarifikasi: bagaimana performa transaksi tahun 2025",
        "isi": "Klarifikasi bagaimana performa transaksi tahun 2025: Performa transaksi membutuhkan domain dan ukuran bila konteks belum menentukan: penjualan, pembelian, servis, jumlah, nilai atau status? Jangan memilih penjualan total termasuk batal secara diam-diam.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9665",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'clarification', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-23",
        "jenis": "glosarium",
        "judul": "Klarifikasi: bagaimana performa transaksi tahun 2025",
        "isi": "Klarifikasi bagaimana performa transaksi tahun 2025: Performa transaksi membutuhkan domain dan ukuran bila konteks belum menentukan. Gunakan definisi periode/status dari konteks atau ajukan satu klarifikasi spesifik, bukan metrik pengganti.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9666",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'clarification', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-24",
        "jenis": "glosarium",
        "judul": "Klarifikasi: bandingkan data pembelian tahun 2025 vs data pembelian tahun 2026",
        "isi": "Klarifikasi bandingkan data pembelian tahun 2025 vs data pembelian tahun 2026: Pembelian unit default invoice, tetapi pembelian accessories/lain-lain memakai sumber/status yang berbeda. Untuk pembelian lintas kategori, tentukan sumber, dasar tanggal dan bruto/neto yang sama; bila belum tersedia tanyakan kategori dan dasar nilai tanpa menjumlah basis berbeda.",
        "kata_kunci": [],
        "tabel": [],
        "sumber": "tenant_knowledge_base:TST_01:9667",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'clarification', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "CS-25",
        "jenis": "contoh_sql",
        "judul": "Contoh SQL dengan sumber dan scope: Bandingkan total kunjungan paket servis 20K dan total penjualan unit tahun 2024",
        "isi": "Pertanyaan: Bandingkan total kunjungan paket servis 20K dan total penjualan unit tahun 2024\nSQL:\nSELECT 'Servis paket 20K' AS metrik,COUNT(DISTINCT w.nomor) AS jumlah,\nNULL::numeric AS nilai_faktur FROM srvt_wo w\nWHERE NOT COALESCE(w.batal,false) AND w.tanggal>='2024-01-01' AND w.tanggal<'2025-01-01'\nAND EXISTS(SELECT 1 FROM srvt_wodetail d WHERE d.nomor_wo=w.nomor\nAND d.nama_tasklist ~* '(^|[[:space:](])20([.]000|000|k)([^0-9]|$)')\nUNION ALL SELECT 'Penjualan unit' AS metrik,COUNT(*) AS jumlah,SUM(hjakhir) AS nilai_faktur\nFROM untt_penjualan WHERE tanggal>='2024-01-01' AND tanggal<'2025-01-01'\nAND NOT COALESCE(batal,false) AND NOT COALESCE(retur,false)",
        "kata_kunci": [],
        "tabel": ["srvt_wo", "srvt_wodetail", "untt_penjualan"],
        "sumber": "tenant_knowledge_base:TST_01:16897",
        "prioritas": 3,
        "selalu": False,
        "kb_review": {'source': 'docs/PROGRES-IMPLEMENTASI.md#3bx', 'version': '2026-10-06-kb-facts-v1', 'category': 'query_example', 'physical_validation_scope': 'TST_01', 'business_authority_approved': False},
    },
    {
        "id": "GS-01",
        "jenis": "contoh_sql",
        "judul": "Contoh query, ikuti scope permintaan: Omzet & unit terjual per tahun",
        "isi": "Pertanyaan: Omzet & unit terjual per tahun\nSQL:\nSELECT EXTRACT(YEAR FROM tanggal)::INT AS tahun, SUM(hjakhir) AS omzet_unit, COUNT(nomor) AS unit_terjual FROM untt_penjualan WHERE NOT COALESCE(batal,false) AND NOT COALESCE(retur,false) GROUP BY 1 ORDER BY 1 DESC",
        "kata_kunci": ["omzet", "penjualan", "unit", "terjual", "tahun"],
        "tabel": ["untt_penjualan"],
        "sumber": "Reviewed query definitions; local proofs in output/kb-query-example-validation.json",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "GS-02",
        "jenis": "contoh_sql",
        "judul": "Contoh query, ikuti scope permintaan: Tren penjualan unit & omzet per bulan",
        "isi": "Pertanyaan: Tren penjualan unit & omzet per bulan\nSQL:\nSELECT TO_CHAR(DATE_TRUNC('month',tanggal),'YYYY-MM') AS bulan,\nCOUNT(nomor) AS volume_unit,SUM(hjakhir) AS total_omzet FROM untt_penjualan\nWHERE NOT COALESCE(batal,false) AND NOT COALESCE(retur,false) GROUP BY DATE_TRUNC('month',tanggal) ORDER BY DATE_TRUNC('month',tanggal)",
        "kata_kunci": ["tren", "bulanan", "penjualan", "omzet"],
        "tabel": ["untt_penjualan"],
        "sumber": "Reviewed query definitions; local proofs in output/kb-query-example-validation.json",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "GS-03",
        "jenis": "contoh_sql",
        "judul": "Contoh query, ikuti scope permintaan: Jumlah faktur dan omzet faktur servis per bulan",
        "isi": "Pertanyaan: Jumlah faktur dan omzet faktur servis per bulan\nSQL:\nSELECT TO_CHAR(DATE_TRUNC('month', f.tanggal), 'YYYY-MM') AS bulan, COUNT(DISTINCT f.nomor) AS faktur, COALESCE(SUM(f.grandtotal),0) AS omzet_servis FROM srvt_faktur f WHERE NOT COALESCE(f.batal,false) GROUP BY DATE_TRUNC('month', f.tanggal) ORDER BY 1 DESC",
        "kata_kunci": ["omzet faktur servis", "omzet servis", "faktur servis", "bengkel", "bulanan"],
        "tabel": ["srvt_faktur"],
        "sumber": "Reviewed query definitions; local proofs in output/kb-query-example-validation.json",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "GS-04",
        "jenis": "contoh_sql",
        "judul": "Contoh query, ikuti scope permintaan: Top 10 sparepart menurut nilai DPP pada faktur servis",
        "isi": "Pertanyaan: Top 10 sparepart menurut nilai DPP pada faktur servis\nSQL:\nWITH parts AS (\nSELECT kode,kode_cabang,CASE WHEN COUNT(DISTINCT nama)=1 THEN MIN(nama) ELSE NULL END AS nama\nFROM srvm_parts GROUP BY kode,kode_cabang)\nSELECT fd.kode_referensi AS kode_parts,f.kode_cabang,\nCOALESCE(p.nama,'Nama parts belum tersedia') AS nama_parts,\nSUM(fd.qty) AS jumlah_parts,SUM(fd.subtotal) AS nilai_dpp_parts\nFROM srvt_fakturdetail fd JOIN srvt_faktur f ON f.nomor=fd.nomor_faktur\nLEFT JOIN parts p ON p.kode=fd.kode_referensi AND p.kode_cabang=f.kode_cabang\nWHERE fd.jenis=1 AND NOT COALESCE(f.batal,false)\nGROUP BY fd.kode_referensi,f.kode_cabang,p.nama\nORDER BY nilai_dpp_parts DESC,fd.kode_referensi,f.kode_cabang LIMIT 10",
        "kata_kunci": ["sparepart", "top part", "servis"],
        "tabel": ["srvm_parts", "srvt_faktur", "srvt_fakturdetail"],
        "sumber": "Reviewed query definitions; local proofs in output/kb-query-example-validation.json",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "GS-05",
        "jenis": "contoh_sql",
        "judul": "Contoh query, ikuti scope permintaan: Top customer berdasarkan jumlah unit",
        "isi": "Pertanyaan: Top customer berdasarkan jumlah unit\nSQL:\nSELECT c.nomor AS kode_customer,c.nama AS nama_customer,\nCOUNT(p.nomor) AS total_unit_dibeli,SUM(p.hjakhir) AS total_pembelian\nFROM untt_penjualan p JOIN untt_pesanankendaraan spk ON spk.nomor=p.nomor_pesanan\nJOIN glbm_customer c ON c.nomor=spk.nomor_customer\nWHERE NOT COALESCE(p.batal,false) AND NOT COALESCE(p.retur,false)\nGROUP BY c.nomor,c.nama ORDER BY total_unit_dibeli DESC,c.nomor LIMIT 10",
        "kata_kunci": ["customer", "pelanggan", "top customer"],
        "tabel": ["glbm_customer", "untt_penjualan", "untt_pesanankendaraan"],
        "sumber": "Reviewed query definitions; local proofs in output/kb-query-example-validation.json",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "GS-06",
        "jenis": "contoh_sql",
        "judul": "Contoh query, ikuti scope permintaan: Stok fisik unit per tipe, warna dan lokasi pada periode terakhir tersedia",
        "isi": "Pertanyaan: Stok fisik unit per tipe, warna dan lokasi pada periode terakhir tersedia\nSQL:\nWITH periods AS (SELECT kode_cabang, kodesubcabang, kodegrupcabang, kodecompany,MAX(periode) AS periode FROM untt_stockfisikkendaraan GROUP BY kode_cabang, kodesubcabang, kodegrupcabang, kodecompany) SELECT s.periode,s.kode_tipe, s.kode_warna, s.kode_cabang, s.kodesubcabang, s.kodegrupcabang, s.kodecompany,(s.stockawal+s.masuk-s.keluar) AS sisa_stok FROM untt_stockfisikkendaraan s JOIN periods p ON s.periode=p.periode AND s.kode_cabang=p.kode_cabang AND s.kodesubcabang=p.kodesubcabang AND s.kodegrupcabang=p.kodegrupcabang AND s.kodecompany=p.kodecompany ORDER BY sisa_stok,s.periode",
        "kata_kunci": ["stok", "ready stock", "tipe"],
        "tabel": ["untt_stockfisikkendaraan"],
        "sumber": "Reviewed query definitions; local proofs in output/kb-query-example-validation.json",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "GS-07",
        "jenis": "contoh_sql",
        "judul": "Contoh query, ikuti scope permintaan: Stok sparepart <= 5 pada periode terakhir tersedia per lokasi",
        "isi": "Pertanyaan: Stok sparepart <= 5 pada periode terakhir tersedia per lokasi\nSQL:\nWITH periods AS (SELECT kode_cabang, kodesubcabang, kodegrupcabang, kodecompany,MAX(periode) AS periode FROM srvt_stockparts GROUP BY kode_cabang, kodesubcabang, kodegrupcabang, kodecompany) SELECT s.periode,s.kode_parts, s.kode_cabang, s.kodesubcabang, s.kodegrupcabang, s.kodecompany,(s.stockawal+s.masuk-s.keluar) AS sisa_stok FROM srvt_stockparts s JOIN periods p ON s.periode=p.periode AND s.kode_cabang=p.kode_cabang AND s.kodesubcabang=p.kodesubcabang AND s.kodegrupcabang=p.kodegrupcabang AND s.kodecompany=p.kodecompany WHERE (s.stockawal+s.masuk-s.keluar)<=5 ORDER BY sisa_stok,s.periode",
        "kata_kunci": ["stok", "sparepart", "menipis"],
        "tabel": ["srvt_stockparts"],
        "sumber": "Reviewed query definitions; local proofs in output/kb-query-example-validation.json",
        "prioritas": 3,
        "selalu": False,
    },
    {
        "id": "GS-08",
        "jenis": "contoh_sql",
        "judul": "Contoh query, ikuti scope permintaan: Peringkat salesman (contoh Q3)",
        "isi": "Pertanyaan: Peringkat salesman (contoh Q3)\nSQL:\nSELECT s.nama AS salesman, SUM(p.hjakhir) AS omzet FROM untt_penjualan p JOIN untm_salesman s ON p.kode_salesman = s.kode WHERE NOT COALESCE(p.batal,false) AND NOT COALESCE(p.retur,false) AND p.tanggal >= DATE '2025-01-01' AND p.tanggal < DATE '2026-01-01' GROUP BY s.kode,s.nama ORDER BY omzet DESC LIMIT 5",
        "kata_kunci": ["salesman", "top sales", "peringkat"],
        "tabel": ["untm_salesman", "untt_penjualan"],
        "sumber": "Reviewed query definitions; local proofs in output/kb-query-example-validation.json",
        "prioritas": 3,
        "selalu": False,
    },
]

# ==========================================================================
# 8. ARSIP OBSERVASI CLONE - bukan hasil current tenant
# ==========================================================================
KB_FAKTA: list[dict[str, Any]] = [
    {
        "id": "FK-01",
        "jenis": "fakta",
        "judul": "Jawaban ground truth 4 pertanyaan uji (clone, 2025)",
        "isi": "Observasi clone POC historis, bukan bukti cabang/permintaan saat ini: Terverifikasi di DB clone: (1) total penjualan 2025 = Rp 69.825.000.000 (SUM(hjakhir), batal=false, 350 transaksi); (2) jumlah unit terjual 2025 = 350 unit; (3) 5 salesman omzet tertinggi 2025 = ELYANI BELLA, NOLA NUR PRATIWI, DHERA RAHMADIANTI, WELI SUSANTI, DAVID TIRTA; (4) total omzet servis bengkel 2025 = Rp 14.650.498.858 (SUM(srvt_faktur.grandtotal), batal=false, 13.298 faktur).",
        "kata_kunci": ["2025", "total penjualan", "unit terjual", "salesman", "omzet servis"],
        "tabel": ["untt_penjualan", "srvt_faktur", "untm_salesman"],
        "sumber": "verifikasi langsung ke DB clone poc_vanna_tenant",
        "prioritas": 3,
        "selalu": False,
        "kb_review": {'category': 'archived', 'reason': 'Historical clone snapshot; recompute facts from actual tenant'},
    },
    {
        "id": "FK-02",
        "jenis": "fakta",
        "judul": "Bukti `totalestimasibiaya` = 0",
        "isi": "Observasi clone POC historis, bukan bukti cabang/permintaan saat ini: COUNT(*) srvt_wo WHERE COALESCE(totalestimasibiaya,0) <> 0 = 0 dari 138.738 baris. Setiap jawaban yang memakai kolom ini pasti mengembalikan 0.",
        "kata_kunci": ["totalestimasibiaya", "omzet servis"],
        "tabel": ["srvt_wo"],
        "sumber": "verifikasi langsung ke DB clone poc_vanna_tenant",
        "prioritas": 3,
        "selalu": False,
        "kb_review": {'category': 'archived', 'reason': 'Historical clone snapshot; recompute facts from actual tenant'},
    },
    {
        "id": "FK-03",
        "jenis": "fakta",
        "judul": "Filter `retur` tidak material di data clone",
        "isi": "Observasi clone POC historis, bukan bukti cabang/permintaan saat ini: untt_penjualan dengan retur = true hanya 3 baris; SUM(hjakhir) 2025 identik dengan atau tanpa filter retur (Rp 69.825.000.000).",
        "kata_kunci": ["retur", "batal"],
        "tabel": ["untt_penjualan"],
        "sumber": "verifikasi langsung ke DB clone poc_vanna_tenant",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'category': 'archived', 'reason': 'Historical clone snapshot; recompute facts from actual tenant'},
    },
    {
        "id": "FK-04",
        "jenis": "fakta",
        "judul": "Skala database (clone = salinan tenant TST_01)",
        "isi": "Observasi clone POC historis, bukan bukti cabang/permintaan saat ini: total 2.387 objek di schema public: vw_ 706, srv/srvt/srvm 1.080, untt/untm 274, stpm 88, cari_ 67, glbm 33, acctt/acctm 31, lainnya 108. Prefix adalah konvensi ERP Otobitz, bukan penamaan bebas.",
        "kata_kunci": ["kategori tabel", "berapa tabel", "peta database"],
        "tabel": [],
        "sumber": "verifikasi langsung ke DB clone poc_vanna_tenant",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'category': 'archived', 'reason': 'Historical clone snapshot; recompute facts from actual tenant'},
    },
    {
        "id": "FK-05",
        "jenis": "fakta",
        "judul": "Tabel kunci yang wajib dipakai per domain",
        "isi": "Observasi clone POC historis, bukan bukti cabang/permintaan saat ini: Unit: untt_penjualan, untt_datakendaraan, untt_pesanankendaraan, untt_pembelian, untm_tipe, untm_salesman. Servis: srvt_wo, srvt_wodetail, srvt_faktur. Sparepart: srvm_parts, srvt_stockparts. Master: glbm_customer, glbm_cabang.",
        "kata_kunci": ["tabel", "domain", "unit", "servis", "sparepart"],
        "tabel": [],
        "sumber": "verifikasi langsung ke DB clone poc_vanna_tenant",
        "prioritas": 2,
        "selalu": False,
        "kb_review": {'category': 'archived', 'reason': 'Historical clone snapshot; recompute facts from actual tenant'},
    },
]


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
    return re.sub(r"\s+", " ", teks).strip()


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
            r"\b(\d{1,3})\s*(?:\.?\s*000|k|ribu)\s*(?:km|kilometer)?\b",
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
                if topic in title and not re.search(r'\b'+topic+r'\b',q_norm):
                    return False
            if 'performa transaksi' in title and re.search(r'\b(servis|service|penjualan|pembelian|bengkel)\b',q_norm):
                return False
        # Aturan khusus tidak ikut hanya karena berbagi tabel servis yang sama.
        if item_id.startswith("AD-komparasi_performa_tahunan-") and not re.search(
            r"\b(komparasi|bandingkan|perbandingan|performa|tren)\b", q_norm
        ):
            return False
        if item_id.startswith("AD-bengkel_gr_bp_dan_sa-") and not re.search(
            r"\b(gr|bp|general repair|body paint|service advisor|penerima)\b", q_norm
        ):
            return False
        servis_spesifik = bool(re.search(
            r"\b(servis|service|bengkel|faktur servis|kunjungan wo)\b", q_norm
        ))
        sparepart_spesifik = bool(re.search(
            r"\b(sparepart|suku cadang|inventori|stok parts?)\b", q_norm
        ))
        if servis_spesifik and not sparepart_spesifik:
            if item_id.startswith(("AD-suku_cadang_inventori-", "AD-stok_")):
                return False
            if item_id in {"GL-18", "GL-20"}:
                return False
            gr_bp_sa = bool(re.search(
                r"\b(gr|bp|general repair|body paint|service advisor|penerima)\b",
                q_norm,
            ))
            rata_rata = bool(re.search(r"\b(rata rata|rata-rata|average)\b", q_norm))
            detail_spesifik = bool(re.search(
                r"\b(detail|tasklist|komponen|sparepart|suku cadang)\b", q_norm
            ))
            km_spesifik = bool(re.search(
                r"\b(?:20\s*\.?\s*000|20k|10\s*\.?\s*000|10k)\s*(?:km)?\b",
                q_norm,
            ))
            if item_id in {"GL-09", "GL-10"} and not gr_bp_sa:
                return False
            if item_id == "GL-19" and not rata_rata:
                return False
            if item_id in {"REL-05"} and not detail_spesifik:
                return False
            if item_id == "REL-06" and not re.search(
                r"\b(customer|pelanggan|konsumen)\b", q_norm
            ):
                return False
            if item_id in {"AD-servis_bengkel-03", "AD-servis_bengkel-07"} and not detail_spesifik:
                return False
            if item_id == "AD-servis_bengkel-08" and not re.search(
                r"\b(customer|pelanggan|konsumen)\b", q_norm
            ):
                return False
            if item_id == "AD-servis_bengkel-06" and not km_spesifik:
                return False
            if item_id.startswith("AD-periode_waktu-") and not re.search(
                r"\b(bulan|triwulan|kuartal|musim|libur|lebaran|ramadan|ramadhan|nataru)\b",
                q_norm,
            ):
                return False
            if item.get("jenis") == "contoh_sql":
                judul = _normalisasi(item.get("judul", ""))
                if re.search(r"\b(sparepart|parts|suku cadang)\b",judul) and not sparepart_spesifik:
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
            baris.extend(_baris_item(it))
    teks = "\n".join(baris)

    if maks_char and len(teks) > maks_char:
        teks = teks[:maks_char].rsplit("\n", 1)[0] + "\n    ... (KB dipotong karena batas panjang)"
    return teks


def _baris_item(it: dict[str, Any]) -> list[str]:
    """Baris teks satu item KB; dipakai bersama oleh kedua penyusun."""
    baris = [f"- [{it['id']}] {it['judul']}"]
    if it.get('sumber'):
        baris.append(f"    Sumber: {it['sumber']}")
    if it.get('kb_review'):
        baris.append('    Status dan cakupan bukti: '+repr(it['kb_review']))
    if it.get('catatan_kardinalitas'):
        baris.append('    Kardinalitas: '+it['catatan_kardinalitas'])
    for ln in str(it["isi"]).splitlines():
        baris.append(f"    {ln}")
    return baris


def susun_teks_kb_stabil(items: Iterable[dict[str, Any]], khas_ids: Iterable[str],
                         indeks: dict[str, int], penanda: str,
                         dasar_ids: Iterable[str] | None = None,
                         penanda_domain: str = '') -> str:
    """Seperti susun_teks_kb, tetapi awal teksnya sama antar-pertanyaan.

    Provider men-cache awalan prompt yang identik. Susunan lama mengurutkan item
    menurut urutan pemilihan dan menulis jumlah item di header, sehingga satu
    item yang berbeda memutus awalan di dekat permulaan. Di sini:
      - item inti (bukan khas pertanyaan) lebih dulu, per jenis, diurutkan menurut
        posisinya di daftar sumber (`indeks`), bukan menurut urutan pemilihan;
      - header jenis tanpa hitungan item;
      - item khas pertanyaan menyusul setelah `penanda`, dengan aturan yang sama.
    Bila `dasar_ids` dan `penanda_domain` diberikan, item inti dibagi lagi: item
    dasar (himpunan yang sama untuk hampir semua pertanyaan, lihat
    vanna_context.item_dasar_ids) di depan, lalu item inti di luar dasar
    (tambahan domain) setelah `penanda_domain`, lalu item khas. Dengan begitu
    dasar dapat dibagi lintas domain, sedangkan tambahan domain tetap dibagi antar
    pertanyaan di domain yang sama.
    Isi setiap item dan item yang dikirim tidak berubah; hanya urutan dan hitungan.
    """
    khas = set(khas_ids or ())
    semua = list(items)
    akhir = len(indeks)

    def posisi(it: dict[str, Any]) -> tuple[int, str]:
        return (indeks.get(it["id"], akhir), str(it["id"]))

    def bagian(kelompok: list[dict[str, Any]]) -> list[str]:
        per_jenis: dict[str, list[dict[str, Any]]] = {}
        for it in sorted(kelompok, key=posisi):
            per_jenis.setdefault(it["jenis"], []).append(it)
        baris: list[str] = []
        for jenis in URUTAN_JENIS:
            grup = per_jenis.get(jenis) or []
            if not grup:
                continue
            baris.append("")
            baris.append(f"## {JUDUL_JENIS[jenis]}")
            for it in grup:
                baris.extend(_baris_item(it))
        return baris

    kepala = [
        "=== KNOWLEDGE BASE DOMAIN (DMS OTOMOTIF - DATABASE OPERASIONAL) ===",
        "Konteks berisi skema, definisi dan kebijakan dengan sumber/status pembuktiannya.",
        "Gunakan skema efektif. Mapping/ukuran yang belum terverifikasi memerlukan bukti atau klarifikasi, bukan tebakan. Observasi historis bukan hasil query saat ini.",
    ]
    inti = [it for it in semua if it["id"] not in khas]
    khusus = [it for it in semua if it["id"] in khas]
    if dasar_ids is not None and penanda_domain:
        dasar = set(dasar_ids)
        dasar_item = [it for it in inti if it["id"] in dasar]
        domain_item = [it for it in inti if it["id"] not in dasar]
    else:
        dasar_item, domain_item = inti, []
    teks = "\n".join(kepala + bagian(dasar_item))
    if domain_item:
        teks += penanda_domain + "\n".join(bagian(domain_item)).lstrip("\n")
    if khusus:
        teks += penanda + "\n".join(bagian(khusus)).lstrip("\n")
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
