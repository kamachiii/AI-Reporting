# Rancangan C: lapisan semantik (usulan, belum diputuskan)

Status: usulan 9 Des 2026. Belum ada kode. Perlu keputusan pengguna sebelum dikerjakan.

## Masalah yang mau diselesaikan

Pendekatan B (commit 359225e) memberi model rumus metrik dan syarat wajib dalam bentuk teks prompt. Setelah itu
model tetap menulis SQL dari nol, dan gerbang memeriksa apakah syaratnya ikut. Akibatnya:

- kebenaran angka resmi masih bergantung pada kepatuhan model terhadap prompt, dan gerbang hanya menangkap
  kesalahan yang aturannya sudah ditulis;
- setiap tolakan membuat percobaan ulang, sehingga panggilan AI dan waktu bertambah (eval #1025: 2 panggilan,
  ~55 ribu token per pertanyaan);
- syarat yang sama ditulis di tiga tempat: prompt, gerbang, dan SQL acuan golden set.

## Usulan

Untuk pertanyaan yang seluruhnya tercakup katalog (metrik disahkan + dimensi + periode + filter sederhana),
model tidak menulis SQL. Model hanya memilih:

```
{metrik: ["omzet_penjualan"], dimensi: ["salesman"], periode: {dari, sampai}, filter: [...], urut, batas}
```

Lalu kode deterministik menyusun SQL dari definisi katalog, termasuk syarat wajib, dasar tanggal, dan join.
SQL hasil susunan tetap melewati `query_verifier.verify_query`. Pertanyaan yang tidak tercakup tetap memakai jalur
Vanna seperti sekarang.

## Kenapa ini bukan `sql_composer` lama

`sql_composer` dan `query_planner` dihapus di commit 029452e (Fase 2.0). Bedanya dengan usulan ini harus jelas,
karena kalau tidak, kita membangun ulang hal yang sudah dibuang:

| | sql_composer lama (Tier 1) | Usulan C |
|---|---|---|
| Sumber definisi | aturan di kode/KB, tidak dikelola admin | katalog yang disahkan admin, berversi |
| Cakupan | mencoba menangani banyak bentuk pertanyaan | hanya metrik × dimensi × periode dari katalog |
| Jalur cadangan | mesin terpisah, dua jalur paralel | satu tool tambahan di agen Vanna yang sama |
| Penyusun SQL | kode bebas | dibatasi pada ekspresi katalog (sudah diparse sqlglot per dialek) |

## Risiko

- Ini dua jalur lagi. Bila cakupannya pelan-pelan melebar (ranking per periode, perbandingan tahun, CTE), kita
  kembali ke mesin Tier 1. Batasnya harus ditulis sebagai tes, bukan hanya kesepakatan.
- Model bisa memilih tool yang salah untuk pertanyaan campuran (sebagian metrik di katalog, sebagian tidak).
- Butuh dialek untuk lima engine (penyusun ekspresi katalog sudah ada di `katalog_definisi`).

## Prasyarat sebelum dikerjakan

1. B stabil: asap katalog nyala minimal setara katalog mati selama 2-3 putaran, dengan biaya (eval_biaya)
   tidak naik.
2. KB bentrok dibereskan admin (TST_01 sekarang punya 8 istilah yang menduplikasi metrik).
3. Ada angka: berapa persen pertanyaan golden set yang seluruhnya tercakup katalog. Kalau di bawah ~30%,
   manfaatnya tidak sebanding dengan jalur kedua.

## Status prasyarat (9 Des 2026)

1. B stabil: asap #1098 (katalog nyala) 15/15; token per pertanyaan -10% vs #1060 dan -2% vs katalog mati #1059.
2. KB bentrok: TST_01 bersih (bentrok = []); rumus metrik di dokumen domain KB diganti rujukan katalog
   (commit 36cfec2).
3. Cakupan (klasifikasi SQL acuan/SQL akhir dengan sqlglot: satu tabel sumber dataset, tanpa JOIN/CTE/window/
   CASE, agregat = ekspresi metrik katalog):
   - golden set aktif TST_01 + LCL_CH_02: 54 dari 62 kasus data (87%) tercakup penuh; bias, karena banyak kasus
     dibuat bersama katalog;
   - chat sungguhan 60 hari (bukan akun eval, 47 pertanyaan unik): 22 (47%) tercakup ketat, sekitar 68% bila
     ekspresi setara (`COUNT(nomor)` di ClickHouse, `COUNT(DISTINCT nomor_customer)`) dihitung;
   - yang tidak tercakup hampir semua butuh JOIN ke master (nama salesman/customer/mekanik) atau detail WO
     (servis 20K), yaitu persis wilayah yang membuat cakupan C melebar.

## Keputusan yang dibutuhkan

- Lanjut ke prototipe C (tool `tanya_katalog` di agen, cakupan sempit, di balik flag), atau
- Tetap dengan B dan memperkuat gerbang/pesan tolakan saja.

## Prototipe C (9 Des 2026)

Dibangun di balik flag `KATALOG_TANYA_ENABLED` (mati bawaan; hanya aktif bila katalog runtime nyala dan tidak kosong).

- `app/services/katalog_tanya.py`: tool `tanya_katalog` menerima dataset, metrik, dimensi (kolom dimensi dataset,
  `tahun`, `bulan`), periode `dari`/`sampai`, filter sama-dengan/IN pada dimensi, urut, dan batas. SQL disusun
  sqlglot dari ekspresi fisik katalog dan syarat wajib; literal di-escape sqlglot, bukan disambung teks.
- Registry agen mengalihkan panggilan itu menjadi `run_sql` biasa (`result_role=answer`), jadi verifier keamanan,
  gerbang makna, audit, dan tampilan hasil tetap satu jalur. Jumlah pemakaian tercatat di
  `stage_timing.tanya_katalog`.
- Batas cakupan dikunci `tests/test_katalog_tanya.py`: satu tabel; tanpa JOIN, CTE, subquery, window, UNION (CASE hanya
  dari ekspresi metrik yang disahkan);
  dimensi master, kebalikan syarat wajib, daftar baris, dan periode terakhir ditolak dengan arahan ke `run_sql`.
  Melebarkan batas ini adalah keputusan rancangan (risiko membangun ulang `sql_composer`).
- Biaya prompt: definisi tool +~659 token per panggilan (prompt contoh 24.612 -> 25.331).

Eval tertarget, TST_01, akun tester01, satu putaran, kasus tercakup 16,17,18,22,30,34,35,36,43,80:

| | B (run #1098, 5 kasus yang ada di asap) | C (run #1102) |
|---|---|---|
| Akurasi | 5/5 | 10/10 |
| Jalur | run_sql | tanya_katalog 10/10, satu SQL per kasus |
| Panggilan AI | sama (1, kasus 80: 2) | sama |
| Token | basis | +2-3% (definisi tool) |
| Waktu | 25-58 dtk | 19-34 dtk (provider berfluktuasi; bukan bukti) |

Asap 15 kasus dengan flag nyala (run #1109, 10 Des 2026): 14/15, tanpa satu pun tolakan verifier.

- 9 kasus lewat `tanya_katalog` (total, per bulan, perbandingan tahun, ranking 3 bulan, tahun 2030 kosong, dan
  tindak lanjut "Bagaimana dengan tahun 2024?"). 6 kasus di luar cakupan tetap memakai `run_sql` dengan benar:
  batal (#37, #91), daftar 5 faktur (#86), Januari vs Januari (#84), tipe kendaraan (#44), dan "Berapa nilainya?".
- Gagal: #44 "jumlah tipe kendaraan yang aktif" (bukan topik katalog, jalur run_sql). Model menulis
  `GROUP BY aktif` alih-alih `WHERE aktif = TRUE`. Bentuk jawabannya sudah melebar sejak #1060/#1098, jadi ini
  variasi model, bukan akibat C.
- Biaya vs B (#1098, 15 kasus sama): panggilan AI 1,20 -> 1,33 (+11%), token +14%, waktu -45%. Dibanding katalog
  mati (#1059): token +12%, waktu +9%. Kenaikan token berasal dari definisi tool (~659 token per panggilan) dan
  tiga kasus yang memakai panggilan kedua untuk menyusun jawaban. Selisih waktu didominasi fluktuasi provider.

Kesimpulan sementara: C tidak menurunkan akurasi di TST_01 dan model memilah cakupan dengan benar, tetapi pada
golden set ini B sudah 15/15, sehingga C belum terbukti lebih akurat; biayanya +12-14% token. Belum diukur:
LCL_CH_02 (ClickHouse). Flag tetap mati sampai ada keputusan.

LCL_CH_02 (ClickHouse, akun lclch02, kasus 95-99, run #1110 lalu #97 diulang di #1111):

- #95, #96, #99 lewat `tanya_katalog` (`toYear`/`toMonth`, kolom fisik peka huruf), satu panggilan AI, token setara
  B (#1085).
- #97 (SPK batal) di #1110 ditolak pagar CASE prototipe, padahal metrik `spk_batal` yang disahkan memakai CASE;
  model jatuh ke run_sql (2 panggilan, 42.583 token). Pagar diperbaiki: CASE hanya boleh dari ekspresi metrik
  (validasi metrik sudah menolak subquery/window). Ulang #1111: lewat `tanya_katalog`, 1 panggilan, 21.161 token
  (B 20.948).
- #98 (sisa stok periode terakhir) di luar cakupan C, tetap run_sql, dan pelanggaran seperti B (#1087-#1097):
  gerbang `request_interpretation` dan angka jawaban pendukung. Kasus ini yang membuat rata-rata biaya #1110 naik
  (148.018 token dari 6 panggilan); bukan akibat C.

Sumber biaya C dan pemangkasan (10 Des 2026):

- Urai asap #1109 vs #1098 per kasus: definisi tool hanya +460-1.000 token per panggilan (2-3%). Sebagian besar
  +14% berasal dari dua kasus dengan panggilan AI tambahan: #44 (bukan topik katalog, variasi model) dan #88.
- #88 (tahun 2030 tanpa data): `SUM(grandtotal)` menghasilkan NULL, dan jawaban cepat satu baris
  (`jawaban_agregat_satu_baris`) mundur pada NULL sehingga butuh panggilan kedua. B menulis `COALESCE(SUM(...), 0)`.
  Penyusun C kini membungkus metrik SUM dengan COALESCE 0 bila tanpa dimensi (rasio tidak disentuh). Ulang #88
  (run #1135): 1 panggilan, 30.256 token (sebelumnya 62.663; B 29.811).
- Deskripsi tool dan field dipendekkan: tool 659 -> 503 token; prompt contoh 24.612 (mati) -> 25.175 (nyala),
  tambahan +2,3% (sebelumnya +2,9%).

Perkiraan biaya C sekarang: sekitar +2% token per panggilan, tanpa panggilan tambahan pada kasus tercakup. Belum
dikonfirmasi dengan asap penuh ulang.
