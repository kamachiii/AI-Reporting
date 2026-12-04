# Paket demo Vanna — verifikasi lokal 12 Oktober 2026

## Status penyerahan

**Alur data paket ini sudah cocok dengan sumber TST_01. Narasi AI belum lulus
sepenuhnya.** Paket ini dapat dipakai untuk menunjukkan alur yang telah diuji,
dengan batas tersebut disampaikan. Bukan pengesahan seluruh pertanyaan bebas
atau kesiapan production. Tidak ada commit, perubahan master, atau akses
production pada fase ini. HEAD `9c3f2dc`, working tree `feat/vanna-poc` dipertahankan.

Backend existing: `http://127.0.0.1:8000`. Frontend existing:
`http://127.0.0.1:5173/chat`. Login tester01, pilih TST_01.
Provider tetap Pak Jup / `deepseek/deepseek-v4.1-flash` sesuai konfigurasi web.
Agent resmi Vanna, native context dan KB tool aktif. Pemeriksa makna SQL tetap
off sesuai arahan pengguna; pengaman SQL, akses, EXPLAIN, batas baris, baca-saja
dan kepemilikan konteks tetap aktif. SQL Memory otomatis tetap nonaktif.

## Urutan demo yang sudah diuji

### A. Data → perbulan → refresh/riwayat → ekspor

1. Percakapan baru:
   > Bandingkan nilai penjualan unit valid tahun 2024 vs 2025. Tampilkan jumlah unit dan total nilai penjualan masing-masing tahun.
2. Dalam sesi yang sama:
   > Rincikan perbulan. Tampilkan tahun, bulan, jumlah unit, dan total nilai penjualan.
3. Refresh, tunggu riwayat selesai memuat. Pilih sesi ini dari sidebar setelah
   berpindah ke sesi lain. Jawaban tahunan dan bulanan kembali tanpa AI/SQL baru.
4. Periksa tabel dan KPI bulanan. Pilih **Unduh Excel** pada jawaban bulanan.

Sesi browser yang diverifikasi: **3933**, audit **12280 / 12281**.
Sumber: transaksi unit non-batal/non-retur, tanggal penjualan, COUNT(nomor),
SUM(hjakhir). Query sumber lewat tenant_pool dalam transaksi baca-saja lokal.

| Tahun | Unit | Nilai penjualan |
| --- | ---: | ---: |
| 2024 | 952 | Rp 189.924.000.000 |
| 2025 | 350 | Rp 69.825.000.000 |

Seluruh **23 kelompok tahun/bulan**, jumlah unit dan nominal, cocok sumber.
KPI tren **−63,2%, 2024 → 2025**, mempertahankan tabel/grain bulanan. Sebelum
perbaikan KPI membandingkan Januari 2024 dengan November 2025 dan menampilkan
sekitar −79%; itu tidak menjawab perbandingan tahun yang diminta.

Unduhan browser mempunyai nama laporan/cabang dan ekstensi `.xlsx`. Pembaca
workbook memeriksa **92 sel A6:D28**, seluruh 23 kelompok cocok sumber, nama
bulan Indonesia dan dua chart tersimpan. Desktop Microsoft Excel tidak dibuka.
Bukti: `output/demo-source-reference.json`, `demo-annual-proof.json`,
`demo-monthly-proof.json`, `demo-export-proof.json`, `demo-final-trend.jpg`.

**Batas narasi:** ringkasan audit12281 menganggap 11 kelompok transaksi 2025
berarti cakupan tahun belum setara 12 bulan. SQL mencakup seluruh tahun2025;
ketiadaan kelompok Desember tidak membuktikan data belum lengkap. Data/tabel
lulus, inferensi narasi ini belum lulus. Tidak mengubah jawaban tersimpan.

### B. Ambiguitas → refresh → pilihan singkat → perbulan → penjelasan

1. Percakapan baru:
   > Bandingkan nilai jasa header dengan jumlah subtotal rincian jasa untuk seluruh faktur servis non-batal tahun 2024, termasuk faktur tanpa rincian. Tampilkan nomor faktur, tanggal, kedua nilai dan selisihnya, hanya yang berbeda.
2. AI menanyakan apakah rincian yang tidak ada dianggap nol atau tidak tersedia.
   Refresh ketika pertanyaan ini tertunda, tunggu sesi kembali.
3. Jawab:
   > Yang tanpa rincian dianggap nol.
4. Lanjut:
   > perbulan
5. Lanjut:
   > Kenapa hasilnya kosong?

Sesi UI **3943**, audit **12389–12392**. Pilihan singkat diproses tanpa pertanyaan
NULL tambahan. Tahun2024, sumber header/detail, jenis jasa3 dan filter **hanya
yang berbeda** tetap ada. SQL membatasi header ke2024 dan menjumlahkan rincian
per nomor_faktur sebelum LEFT JOIN, sehingga nilai header tidak digandakan.
SQL bulanan mengelompokkan hasil selisih per bulan, tidak mengganti cakupan.
Hasil **0 perbedaan** cocok query sumber independen; bukan klaim seluruh
transaksi bernilai Rp0. Penjelasan memakai **0 SQL baru**. Refresh dan berpindah
kembali ke sesi penjualan A berhasil melalui UI asli.

**Batas narasi:** audit12392 menjelaskan kosong secara benar, lalu menyisipkan
contoh header NULL dengan pembandingan yang tidak menganggapnya berbeda.
Header fisik TST_01 NOT NULL, dan SQL memakai IS DISTINCT FROM. Contoh itu tidak
didukung bukti skema/SQL aktif; penjelasan lengkap belum lulus. UI tidak diubah
untuk menyembunyikan hal ini. Bukti: `output/demo-ui-clarification-proof.json`,
`demo-ui-clarification.jpg`, `demo-ui-choice-result.jpg`,
`demo-ui-empty-explanation.jpg`.

## Durasi dan pengulangan terukur

Semua angka berikut dalam detik. Provider adalah jumlah durasi panggilan yang
tercatat, bukan estimasi. Panggilan sesudah tool tidak otomatis berarti repair.

| Audit / tahap | Aplikasi | Provider | SQL | Panggilan AI / SQL |
| --- | ---: | ---: | ---: | ---: |
| 12280 tahunan | 3,950 | 3,174 | 0,018 | 2 / 1 |
| 12281 bulanan | 4,450 | 3,943 | 0,012 | 2 / 1 |
| 12389 klarifikasi | 13,187 | 8,407 | 0 | 3 / 0 |
| 12390 pilihan singkat | 12,080 | 9,876 | 1,040 | 5 / 1 |
| 12391 bulanan servis | 6,330 | 5,172 | 0,546 | 2 / 1 |
| 12392 penjelasan | 5,250 | 2,808 | 0 | 1 / 0 |

Audit12390: d.nomor_wo ditolak karena kolom itu tidak tersedia, lalu bentuk yang
mengagregasi seluruh rincian ditolak EXPLAIN cost118884 > budget100000. Vanna
memperbaiki sumber menjadi nomor_faktur dan membatasi detail pada faktur2024
melalui EXISTS. SQL tidak diganti diam-diam oleh backend, budget tidak dinaikkan.
Trace menandai tiga panggilan sql_repair; sebagian prior_rejection_gate null,
jadi tidak seluruh panggilan dapat diatribusikan ke alasan yang sama.
Tahunan/bulanan penjualan masing-masing initial + after_tool, tanpa sql_repair.
Token aktual: 12280=54467,12281=66931;12389–12392=127858/173248/51772/27201.

## Pemeriksaan setelah perubahan aplikasi terakhir

| Pemeriksaan | Hasil |
| --- | --- |
| Backend pytest tests/ -q -rs, PYTHONUTF8=1 pada proses tes | 1920 passed,449 warning,125,73 detik,exit0 |
| compileall app poc_vanna | exit0 |
| Frontend npm test | 90 passed,2,223 detik,exit0 |
| Frontend lint | exit0,11 warning lama |
| Frontend build | exit0,2,97 detik,warning bundle >500kB |
| ESLint smartInsights.js --max-warnings0 | exit0 |
| git diff --check | exit0 |

Run backend biasa sebelumnya menghasilkan1918passed/2skipped karena thread
pembaca subprocess Windows mencoba decodeUTF8 sebagai cp1252. Rerun dengan
PYTHONUTF8 proses-lokal menghasilkan1920passed tanpa skip. Tidak mengubah .env
atau pengaturan encoding global. Log memakai prefix `output/demo-final-utf8-`
dan `demo-latest-`. Backend listener5676 berasal dari launcher2708 menggunakan
backend/.venv; frontend listener9708 berasal dari Vite working tree ini.

## Risiko tersisa dan fase berikut

- Narasi pada dua contoh di atas belum sepenuhnya sesuai bukti. Kesimpulan
  kuantitatif benar tidak otomatis meluluskan seluruh penjelasan nonnumerik.
- Membandingkan dua jawaban lama berbeda cakupan pada sesi3917 masih ditolak
  pemeriksa angka penjelasan (audit12183/12184): angka sumber lama tidak masuk
  referensi hasil terakhir yang diperiksa. Bukti disimpan, belum diperbaiki
  pada penutupan demo ini. Jangan jadikan skenario itu sebagai demo yang lulus.
- Pernah terjadi timeout keseluruhan300detik pada pilihan singkat sesi3924.
  Retry sesi baru dengan provider yang sama berhasil. Detail waktu tahap turn
  yang dibatalkan tidak lengkap, sehingga belum pasti provider atau SQL menjadi
  penyebab. Ini risiko stabilitas yang belum ditutup.
- Dua putaran API keluarga nilai/pilihan selesai11respons200 tanpa perubahan
  kode di antara putaran. Itu bukan dua putaran seluruh matriks30skenario,
  bukan seluruh variasi bahasa bebas, dan bukan profiling ketikan10jawaban.
- Tenant nullable lain, remote/production, seluruh definisi keuangan dan
  desktop Excel belum diuji pada fase ini. Warning lama dan bundle tetap ada.
- **Fase penolakan SQL/notifier dipisahkan.** Saat penyerahan demo, prompt
  berikut belum tersedia. Prompt kemudian diterima 12 Oktober dan implementasi
  serta verifikasinya dicatat di PROGRES §3cx. Ini tidak menutup otomatis
  temuan referensi jawaban lama atau narasi yang berbeda cakupan.

## Audit terhadap goal aktif

Audit penutupan 12 Oktober 2026 setelah status demo diserahkan:

| Poin goal | Bukti / status |
| --- | --- |
| 1. Perubahan, pekerjaan berjalan, kegagalan dan waktu terukur dilaporkan | Status penyerahan, tabel waktu dan risiko di atas; laporan pengguna sudah diserahkan |
| 2. Verifikasi fase tanpa memperluas refactor | Perubahan aplikasi telah diuji; tidak ada perubahan aplikasi setelah suite final; temuan tambahan dicatat |
| 3. Paket chat → rincian → klarifikasi/lanjutan → refresh/riwayat → ekspor | Audit12280/12281 dan12389–12392, query sumber, workbook dan screenshot. Data lulus untuk paket ini; narasi yang belum lulus disebut eksplisit |
| 4. Pemeriksaan final, server terbaru, urutan/bukti/masalah tersisa | 1920/90passed,compile/lint/build0, runtime8000/5173 aktif; dokumen ini berisi urutan dan batas bukti |
| 5. Rencana SQL rejection/notifier dari prompt berikut, sebagai fase terpisah | Prompt diterima 12 Oktober; rencana di `docs/archive/RENCANA-PENOLAKAN-SQL-DAN-NOTIFIER.md`, implementasi dan bukti di PROGRES §3cx |

Pemeriksaan lanjutan menemukan0berkasPython aplikasi/poc_vanna/tests yang lebih
baru dari akhir log backend14:34:14+07, dan0berkasJS/JSX/TS/TSXsrc/tests yang
lebih baru dari build14:21:49+07. Ini pemeriksaan urutan waktu berkas, bukan
klaim hash baseline pengujian tersimpan. Bukti data dicek ulang dari artefak:
2kelompok tahunan/23bulanan cocok sumber; active_request servis mempertahankan
tahun2024, missing_detail=zero dan result_selection=different_only.

Prompt poin5 diterima12Oktober2026 dan dicatat pada
`docs/archive/RENCANA-PENOLAKAN-SQL-DAN-NOTIFIER.md`, implementasi dilaporkan di PROGRES3cx.
Penutupan paket
demo tidak menyatakan narasi sempurna, seluruh matriks atau goal luas selesai.
Tidak menetapkan penerima/channel notifier, memperluas izin, mengaktifkan
pemeriksa makna, atau mengubah production berdasarkan dugaan.
