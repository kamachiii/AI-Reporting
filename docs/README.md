# Indeks dokumentasi

Tidak perlu membaca semua file. Mulai dari aturan proyek, status terbaru, lalu buka hanya referensi yang cocok dengan tugas.

## Acuan aktif

- [`../AGENTS.md`](../AGENTS.md): urutan sumber kebenaran dan batas keselamatan.
- [`STATUS.md`](STATUS.md): ringkasan satu halaman. Mulai dari sini.
- [`RENCANA-PERBAIKAN-REVIEW.md`](RENCANA-PERBAIKAN-REVIEW.md): rencana perbaikan hasil review (fase 1-4, keputusan K1-K6).
- [`PROGRES-IMPLEMENTASI.md`](PROGRES-IMPLEMENTASI.md): keputusan, hasil uji, dan pekerjaan terbaru. Bagian lama ada di
  [`archive/PROGRES-ARSIP-HISTORIS.md`](archive/PROGRES-ARSIP-HISTORIS.md),
  [`archive/PROGRES-ARSIP-REVIEW-FASE-1-3.md`](archive/PROGRES-ARSIP-REVIEW-FASE-1-3.md), dan
  [`archive/PROGRES-ARSIP-REVIEW-FASE-4.md`](archive/PROGRES-ARSIP-REVIEW-FASE-4.md); indeksnya di awal PROGRES.
- [`KB-GLOBAL-DAN-TENANT.md`](KB-GLOBAL-DAN-TENANT.md): pemisahan KB global dan KB tenant.
- [`CATATAN-KENDALA-DAN-PELAJARAN.md`](CATATAN-KENDALA-DAN-PELAJARAN.md): kendala nyata, akar masalah, dan cara verifikasinya (alat, gerbang SQL, narasi, KB, model, frontend). Baca sebelum mengubah prompt, KB, gerbang, atau penyaji jawaban.
- [`RANCANGAN-DATASET-DAN-METRIK.md`](RANCANGAN-DATASET-DAN-METRIK.md): arah sistem yang disetujui (dataset terkurasi + metrik buatan admin) dan urutan fasenya.
- [`TINGKAT-ADMIN.md`](TINGKAT-ADMIN.md): tingkatan admin root/platform/perusahaan yang berlaku di kode sekarang.
- [`PERTANYAAN-KONFIRMASI-DEFINISI-DMS.md`](PERTANYAAN-KONFIRMASI-DEFINISI-DMS.md): definisi bisnis yang masih perlu pengesahan.

## Referensi sesuai topik

- [`METRIK-RESMI.md`](METRIK-RESMI.md): definisi metrik resmi. Cocokkan dengan katalog metrik di tab admin "Katalog Data".
- [`RENCANA-KONTEKS-NATIVE-VANNA.md`](RENCANA-KONTEKS-NATIVE-VANNA.md): konteks percakapan native Vanna dan temuan ranking/KB.
- [`RANCANGAN-KONTRAK-BLOK-JAWABAN.md`](RANCANGAN-KONTRAK-BLOK-JAWABAN.md): kontrak blok jawaban (ringkasan, tabel, grafik berurutan); status tiap tahap ada di PROGRES.
- [`PANDUAN-AKUN-BACA-SAJA-DATABASE.md`](PANDUAN-AKUN-BACA-SAJA-DATABASE.md): panduan DBA/admin menyiapkan akun baca-saja dan mendaftarkan sumber tenant.
- [`ANALISIS-DOMAIN-ROLE-DEALER.md`](ANALISIS-DOMAIN-ROLE-DEALER.md): konteks domain. Bukan aturan akses atau definisi bisnis yang disahkan.
- [`RENCANA-ADMIN-DUA-TINGKAT-DAN-KATEGORI-AKSES.md`](RENCANA-ADMIN-DUA-TINGKAT-DAN-KATEGORI-AKSES.md): rancangan awal admin dua tingkat dan kategori akses. Sudah diimplementasikan (migrasi 033, 035, 036); perilaku aktual ada di `TINGKAT-ADMIN.md` dan kode.
- [`PAKET-DEMO-VANNA.md`](PAKET-DEMO-VANNA.md) dan [`VANNA-DEMO-GUIDE.md`](VANNA-DEMO-GUIDE.md): hanya buka saat menyiapkan demo, setelah memeriksa tanggal dan prasyaratnya.
- Dokumen `PERANCANGAN-*`, `POC-VANNA-*`, dan `EVALUASI-ENGINE-ADIL.md` adalah sejarah desain/eksperimen. Mesin Tier 1/Tier 2, SQL Memory, dan latih pgvector yang dibahas di sana sudah dihapus. Bukan kontrak runtime.

## Arsip

[`archive/`](archive/) berisi matriks, laporan bertanggal, rencana fase lama, serta handbook dan panduan demo yang sudah tidak menjadi acuan aktif. Buka hanya jika membutuhkan bukti atau konteks historis. Beberapa dokumen arsip lokal sengaja diabaikan Git, sesuai aturan di `.gitignore`.
