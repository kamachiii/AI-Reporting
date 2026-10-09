# Matriks ketepatan sesudah pemisahan KB — 2026-10-07

Ditetapkan sebelum perubahan aplikasi fase ini. Matriks 30 skenario dari
MATRIKS-KETEPATAN-VANNA.md dijalankan untuk masing-masing TST_01, TST_02,
TST_03, termasuk delapan rangkaian 06–13. Angka TST_01 pada dokumen lama
bukan acuan untuk tenant lain. Sumber setiap tenant dihitung ulang baca-saja.

## Koreksi acuan sebelum pengujian

- Model/warna menggunakan satu pemetaan per VIN. Pemetaan tipe/warna yang
  bertentangan tetap tidak diketahui, tidak memilih kendaraan secara acak.
- Kasus 22 memakai EXISTS 15K dan NOT EXISTS 20K untuk keseluruhan WO.
- Kasus 08/29 tidak mengasumsikan servis 15K kosong di semua tenant.
- Ranking mempertahankan identitas, metrik dan kelompok. Ikatan ranking
  diperiksa sebagai himpunan kandidat dengan nilai batas yang sama.
- Nol dan NULL dibandingkan terhadap sumber, tidak memakai angka lama.
- Pajak pembelian dan jasa header/detail diperiksa sebagai komponen terpisah,
  tanpa menyatakan rumus akuntansi atau kode pembayaran sudah disahkan.
- Pemeriksaan sumber menggunakan tenant_pool, transaksi READ ONLY dan timeout
  sesi. Tidak mengubah konfigurasi production atau membuat indeks.

## Bukti dan kelulusan

Runner output/e2e_post_scope_matrix.py menyimpan SQL acuan, parameter, seluruh
baris acuan, SQL audit, konteks, respons, durasi tahap dan token tersedia.
Kasus independen memakai percakapan baru, lanjutan mempertahankan sesi.
Sesudah perbaikan, dua putaran lengkap memakai hash kode aplikasi yang sama.
Perbedaan parser/verifikasi alat pengujian dibedakan dari kesalahan produk.
Skenario yang gagal, belum dieksekusi, atau terhalang akun/provider tidak lulus.

Aturan akses KB/role dan aktivasi view cache TST_03 ditunda. Pengujian HTTP
memerlukan akun nyata yang sudah memiliki izin, tanpa token buatan atau
penambahan akses. Tidak ada perubahan master, commit, atau data production.
