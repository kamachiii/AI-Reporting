# Eksplorasi Vanna setelah matriks dasar

Disusun 7 Oktober 2026 sebelum perubahan aplikasi pada fase ini.
Tujuan: memperluas bahasa, kombinasi filter, bentuk hasil dan kedalaman
percakapan. Pertanyaan tidak dibatasi ke 30 skenario dasar.

## Batas kerja

- Working tree feat/vanna-poc, perubahan sebelumnya dipertahankan, tanpa commit.
- API/frontend/Agent Vanna existing dan konfigurasi AI web aktif.
- TST_01/TST_02/TST_03 baca-saja melalui tenant_pool; tanpa tenant DDL/data/config.
- Kebijakan akses KB/role dan view cache yang ditunda tetap tidak diubah.
- Jawaban pemilik DMS belum tersedia. Tidak membuat definisi keuangan baru.

## Kasus eksplorasi

| ID | Permintaan | Acuan dan kedalaman |
| --- | --- | --- |
| X01 | Tiga model terlaris pada setiap bulan 2024 | Ranking per partisi bulan; count unit; kode/nama model; tie kode |
| X02 | Dua pelanggan pembeli terbanyak setiap bulan 2024 | Identitas pelanggan; ranking per bulan; count dan nilai penjualan |
| X03 | Penjualan 2024 per kuartal | Empat kelompok, periode tanggal penjualan |
| X04 | Pembelian 2024 per semester | Dua kelompok, tanggal invoice, hpunit |
| X05 | Januari–Maret 2023 vs Januari–Maret 2024 | Dua rentang terbatas, bukan dua tahun penuh; kelompok tahun/bulan |
| X06 | Rata-rata nilai akhir faktur per model pada Q2 2024 | AVG hjakhir, bukan SUM; April–Juni; dua angka desimal |
| X07 | Servis 15 ribu tanpa 20 ribu pada PKB yang sama | EXISTS positif dan NOT EXISTS negatif per WO, alias bahasa |
| X08 | Servis 20K tanpa 120K/220K pada WO yang sama | Batas angka dan pengecualian berlaku pada seluruh WO |
| X09 | Header jasa nol tetapi rincian jasa positif | Dua sumber terpisah; jangan mengarang penyebab selisih |
| X10 | Selisih header/rincian jasa per faktur seluruh periode | Detail jenis jasa; tidak menganggap seluruh header pasti sama |
| X11 | Lima faktur servis terbesar 2024 | Identitas/tanggal/grandtotal, jumlah dan urutan eksplisit |
| X12 | Transaksi yang tercatat pada 2000 | Count nol/SUM NULL dibedakan dari transaksi bernilai nol |
| X13 | Dua gaya bahasa untuk pembelian bulanan 2023 | Parafrasa mempertahankan tiap bulan, nilai dan dasar tanggal |
| X14 | Penjualan bulanan 2024 dengan ambang harga | Tanpa filter vs minimal Rp300 juta; hanya cakupan harga berubah |
| X15 | Ranking model → April–Juni → ubah tahun dan jumlah | Bulan, grain dan metrik tetap; tahun 2023 dan top 5 mengganti bagian terkait |
| X16 | Dua domain dengan tahun berbeda → koreksi tanggal → Q1 | Cakupan per domain 2023/2024 tetap; tanggal pembelian berubah untuk pembelian saja |
| X17 | Rincian terbesar → nominal nol → semua 2023 | Filter nol/urutan tetap; batas top 5 dihapus; preview/cap diungkapkan |
| X18 | "Yang paling bagus 2024" → pilih metrik → Mei saja | Klarifikasi spesifik; jawaban singkat melengkapi konteks; tahun tetap |

## Pemeriksaan

Sumber ditetapkan dan dibaca sebelum AI ditanya. Model/warna menggunakan
pemetaan VIN yang tidak menggandakan fakta; identitas master tetap dijaga.
Header jasa dan rincian jasa disimpan terpisah, bukan direkonsiliasi memakai
rumus yang belum disahkan. SQL source selalu parameterized dan READ ONLY.

Bandingkan setiap kelompok/baris dan urutan eksplisit. Metrik diperiksa
melalui sumber fisik/ekspresi SQL, tidak dipilih karena angka kebetulan sama.
Simpan respons, audit SQL, request context, koreksi, durasi dan token aktual.
HTTP 200 sendiri tidak cukup. Perbedaan alat uji dicatat terpisah dari bug aplikasi.

Putaran pertama adalah diagnosis eksploratif pada ketiga tenant. Temuan
aplikasi dibuat menjadi regresi sebelum perbaikan; hasil diagnosis yang
gagal tidak dilabeli lulus. Setelah perbaikan, skenario yang terdampak diulang
dengan sesi baru dan hasil dibandingkan lagi. Pengujian tambahan tidak
mengubah definisi resmi, membuka akses, atau menjamin semua bahasa bebas.
