# Pertanyaan konfirmasi definisi laporan DMS

Tanggal penyusunan: 7 Oktober 2026.
Status: pertanyaan untuk pemilik/pengembang DMS, belum menjadi fakta KB.

## Pesan yang dapat langsung dikirim

Kami sedang memastikan asisten laporan memakai definisi dan angka yang sama
dengan laporan resmi DMS. Mohon bantu menjelaskan pertanyaan berikut.
Untuk setiap jawaban, mohon sebutkan apakah berlaku untuk seluruh cabang/versi
DMS atau hanya cabang tertentu, serta nama laporan/menu yang menjadi acuan.

### 1. Laporan neto dan retur

1. Untuk penjualan dan pembelian neto, bagaimana transaksi retur dihitung?
   Apakah transaksi awal tetap dicatat lalu dikurangi nilai retur, atau
   transaksi berstatus retur dikeluarkan seluruhnya? Bagaimana retur sebagian?
2. Jika pembelian Desember 2023 diretur Januari 2024, pengurangannya masuk
   laporan Desember 2023 atau Januari 2024? Apakah laporan operasional dan
   laporan akuntansi menggunakan kebijakan yang berbeda?
3. Tanggal apa yang menjadi acuan retur, dan laporan/menu DMS mana yang harus
   menghasilkan angka pembanding yang sama?

### 2. Pendapatan jasa bengkel

4. Ketika disebut "pendapatan jasa", apakah yang dimaksud hanya komponen jasa
   atau nilai total faktur servis yang juga mencakup komponen lain?
   Apakah nilainya sebelum atau sesudah diskon dan pajak?
5. Jika nilai jasa pada header faktur berbeda dari jumlah rincian jasanya,
   sumber mana yang menjadi acuan resmi? Bagaimana diskon atau penyesuaian
   tersebut dialokasikan ketika laporan dirinci per mekanik?
6. Apakah ada kondisi sah ketika nilai jasa header nol tetapi rincian jasa
   positif? Mohon contoh dan penjelasannya agar kami tidak menyebutnya sebagai
   kerusakan data tanpa dasar.

### 3. Nilai dan komponen pembelian kendaraan

7. Apa saja yang termasuk dalam "total nilai pembelian kendaraan"?
   Mohon rumus lengkapnya, termasuk perlakuan DPP, PPN, PPnBM, diskon,
   aksesori, biaya tambahan dan pembulatan apabila memang termasuk.
8. Jika nilai pembelian tersimpan berbeda dari DPP + PPN, apakah selisihnya
   mempunyai definisi atau kolom sumber tertentu? Laporan resmi mana yang
   dipakai untuk rekonsiliasi?
9. Untuk laporan pembelian bulanan standar, tanggal yang dipakai tanggal
   invoice, tanggal pembelian, tanggal posting, atau tanggal penerimaan kendaraan?
   Apakah dasar tanggal berbeda untuk laporan keuangan dan operasional?

### 4. Tunai, kredit dan kode pembiayaan

10. Apa arti resmi seluruh kode jenis penjualan/pembiayaan, termasuk 0, 1,
    2 dan kode lain yang tersedia? Apakah pemetaan ini sama pada database
    Otobitz dan Chery serta seluruh cabang?
11. Apakah kode bank/leasing boleh kosong pada transaksi kredit atau kategori
    lain? Field/master apa yang benar untuk membedakan tunai, kredit dan
    kategori lainnya? Mohon jangan memakai bank kosong sebagai satu-satunya
    penanda apabila itu bukan aturan resmi.

### 5. Laba dan dasar perhitungan

12. Untuk "laba kendaraan", rumus dan laporan DMS mana yang menjadi acuan?
    Apakah nilai aksesori, diskon, pajak, biaya pembelian tambahan dan retur
    ikut dihitung? Apakah terdapat beberapa laporan dengan definisi berbeda?
13. Bagaimana membedakan laba kotor kendaraan dari laba dealer setelah biaya
    operasional? Jika pengguna hanya menyebut "laba", definisi standar apa
    yang sebaiknya ditawarkan atau diklarifikasi?

### 6. Cakupan dan bukti jawaban

14. Apakah aturan di atas berubah menurut cabang, merek, versi DMS atau periode
    berlakunya? Mohon daftar pengecualiannya dan tanggal mulai berlaku.
15. Dapatkah diberikan nama laporan acuan, pemetaan sumber data atau query
    laporan dari pengembang, serta satu-dua contoh transaksi tanpa identitas
    pelanggan? Contoh retur yang melewati pergantian tahun sangat membantu.

### 7. Nilai tidak tersedia pada rekonsiliasi header dan rincian

Tambahan investigasi lokal 12 Oktober 2026, belum menjadi aturan aktif KB:

16. Pada perbandingan nilai header faktur dengan jumlah rincian, bagaimana
    memperlakukan faktur tanpa baris rincian: jumlah rincian dianggap nol atau
    ditandai tidak tersedia? Apakah rincian yang ada tetapi seluruh nilainya
    NULL mengikuti aturan yang sama, atau merupakan keadaan yang berbeda?
17. Jika header NULL dan jumlah rincian nol/positif, apakah faktur tersebut
    masuk daftar perbedaan, daftar tidak dapat dibandingkan, atau dikecualikan
    dari perbandingan numerik? Nilai header NULL dan selisihnya akan tetap
    ditampilkan sebagai tidak tersedia kecuali ada aturan pengganti yang
    dikonfirmasi. Mohon sebutkan laporan DMS dan cakupan cabang yang menjadi
    acuan, serta apakah aturan ini berbeda menurut komponen jasa/parts/pajak.

Hasil rekonsiliasi yang kosong hanya membuktikan tidak ditemukan perbedaan
menurut aturan yang dipilih. Ini belum membuktikan semua faktur mempunyai
rincian atau semua header terisi; pemeriksaan kelengkapan membutuhkan bukti
tersendiri. Pilihan sementara pengguna untuk sebuah laporan bukan kebijakan
resmi seluruh tenant.

## Format jawaban yang memudahkan penerapan

| Nomor pertanyaan | Jawaban/rumus resmi | Cabang/versi yang berlaku | Berlaku sejak | Laporan/menu atau sumber pendukung |
| --- | --- | --- | --- | --- |
| … | … | Semua / daftar cabang | … | … |

Jika suatu aturan belum ditentukan, cukup tandai "belum ditentukan".
Kami akan mempertahankan klarifikasi pada permintaan yang membutuhkannya,
bukan menjadikan pilihan sementara sebagai aturan resmi.

## Catatan teknis untuk pengembang DMS, bila diperlukan

Nama berikut hanya petunjuk investigasi. Keberadaan kolom tidak membuktikan
rumus atau makna akuntansinya.

| Bagian | Sumber fisik yang sedang diperiksa |
| --- | --- |
| Nilai pembelian | `untt_pembelian.hpunit`, `hpdpp`, `hpppn`; `tglinvoice` vs `tanggal` |
| Jasa faktur | `srvt_faktur.total_jasa` vs jumlah `srvt_fakturdetail.subtotal` untuk detail jenis jasa; `grandtotal` adalah nilai total faktur |
| Kategori pembiayaan | `untt_pesanankendaraan.jenispenjualan` dan pemetaan bank/leasing/master terkait |
| Laba | Laporan/view laba yang tersedia pada masing-masing tenant, termasuk perbedaan perlakuan aksesori dan retur |

Audit TST_03 sebelumnya menemukan tiga faktur dengan nilai jasa header/detail
berbeda, serta 1.224 dari 5.302 pembelian valid yang nilainya tidak sama dengan
DPP + PPN. Ini observasi pada data yang diperiksa, bukan bukti penyebab atau
rumus penggantinya. Jawaban diminta dari sumber DMS yang berwenang.

## Penempatan jawaban dalam KB

**Tidak cukup menaruh seluruh jawaban di KB Global.** Ikuti pemisahan KB yang
berlaku sekarang:

| Isi jawaban | Penempatan |
| --- | --- |
| Definisi bisnis umum dan kebijakan yang dinyatakan sama untuk semua tenant, tanpa nama sumber fisik | KB Global, setelah bukti dan cakupan dikonfirmasi |
| Rumus yang menyebut tabel/kolom, dasar tanggal fisik, relasi, pemetaan kode, dan query contoh | KB tenant terkait |
| Pengecualian cabang/merek/versi/periode serta selisih yang ditemukan pada data cabang | KB tenant terkait |
| Pertanyaan yang belum dijawab atau dugaan penyebab selisih | Catatan verifikasi berstatus belum terkonfirmasi; tidak menjadi aturan aktif |

Contoh: kebijakan umum "retur diakui pada periode kejadian retur" dapat
menjadi aturan Global bila DMS menyatakan berlaku di seluruh tenant. Sumber
tabel/tanggal/nilai retur untuk menjalankan kebijakan itu tetap dipetakan
dan diverifikasi dalam KB setiap tenant. Jika cabang memakai kebijakan lain,
pengecualiannya harus tercatat pada KB tenant dan tidak tertimpa aturan umum.

Sebelum aktivasi, cocokkan jawaban dengan skema efektif dan contoh laporan
sumber masing-masing tenant. Simpan pemberi jawaban, sumber, tanggal,
cakupan, periode berlaku dan status verifikasi. Dokumen pertanyaan ini sendiri
tidak dimasukkan sebagai definisi aktif. KB tidak menggantikan aturan izin role.
