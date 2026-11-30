# Rancangan kontrak blok jawaban (usulan, belum dikerjakan)

> Status: tahap 2 (perbandingan dua periode, tiga blok) SUDAH dikerjakan pada cabang `blok-jawaban`
> (lihat PROGRES §3fv). Tahap 3 (diskusi/anomali) dan perluasan di luar bagian terpisah belum.
> Disusun 2026-11-30 dari percakapan dengan pengguna.
> Tujuan: satu jawaban dapat memuat banyak ringkasan, tabel dan grafik berurutan
> (contoh: 2023, 2024, lalu perbandingan), serta mode diskusi/anomali, tanpa melonggarkan
> kebenaran angka. Cakupan hanya DMS.

## 1. Masalah sekarang

- Jalur jawaban biasa memilih satu hasil utama (`selected_result_id`); hasil lain hanya
  `supporting_results` untuk pemeriksaan. Frontend menampilkan satu kartu, atau tab per domain.
- Pertanyaan perbandingan sudah umum (±17% pertanyaan unik di audit) dan sekarang dipaksa
  masuk satu tabel.

## 2. Kontrak

Respons memuat `blocks`, daftar berurutan. Respons lama (satu hasil) tetap sah dan dibaca
sebagai satu blok `result` (kompatibilitas mundur: klien lama mengabaikan `blocks`).

```json
{
  "blocks": [
    {"id": "b1", "type": "text", "text": "Ringkasan pembuka", "claims": []},
    {"id": "b2", "type": "result", "result_id": "r1", "title": "Penjualan 2023",
     "view": {"table": true, "chart": {"kind": "bar", "x": "bulan", "y": ["omzet"]}},
     "narrative": "…", "claims": [{"text": "…", "refs": [{"result_id": "r1", "row": 3, "col": "omzet"}]}]},
    {"id": "b3", "type": "result", "result_id": "r2", "title": "Penjualan 2024", "…": "…"},
    {"id": "b4", "type": "comparison", "left": "r1", "right": "r2",
     "keys": ["bulan"], "measures": ["omzet", "jumlah_unit"],
     "view": {"table": true, "chart": {"kind": "line"}}, "narrative": "…"},
    {"id": "b5", "type": "finding", "kind": "anomaly", "result_id": "r3",
     "text": "…", "evidence": [{"result_id": "r3", "row": 2}], "certainty": "data"},
    {"id": "b6", "type": "text", "text": "…", "certainty": "hypothesis"}
  ],
  "results": {"r1": {"sql": "…", "columns": [], "rows": [], "scope": {}, "row_count": 12}}
}
```

Aturan kontrak:

1. Setiap blok `result` menunjuk satu `result_id` yang SQL-nya sudah lolos verifier dan
   dijalankan baca-saja. Tabel, grafik, KPI dan ekspor Excel blok itu memakai hasil yang sama
   (metrik dan cakupan tidak boleh berbeda antar tampilan).
2. Blok `comparison` dihitung sistem dari baris dua hasil (selisih, persen, kunci gabungan).
   Model tidak menulis angkanya. Kunci tak berpasangan ditampilkan sebagai kosong, bukan nol.
   Hanya metrik yang terbukti aditif atau sebanding yang boleh dibandingkan.
3. Narasi memakai angka hanya dari hasil yang dirujuknya. Pemeriksa angka yang sudah ada
   (`summary_evidence`, ikatan metrik narasi) dijalankan per blok, bukan per jawaban.
4. `certainty`: `data` (didukung baris hasil, wajib `evidence`) atau `hypothesis` (penyebab
   di luar data; wajib diberi label di UI dan tidak boleh memuat angka tanpa rujukan).
   Pernyataan `data` tanpa bukti ditolak, bukan diturunkan diam-diam.
5. Batas: jumlah blok `result` per jawaban (usulan 6), jumlah query eksplorasi (usulan 8),
   baris per hasil mengikuti batas yang ada, dan satu anggaran waktu total yang sama dengan
   `CHAT_REQUEST_TIMEOUT_SECONDS`.
6. Kegagalan satu blok tidak menggugurkan blok lain: blok gagal ditandai `error` dengan
   alasan teknis, jawaban ditandai parsial (sama dengan perilaku `is_partial` tab sekarang).
7. Visibilitas SQL mengikuti kebijakan role di server; `results[*].sql` disaring seperti
   respons sekarang.

## 3. Perubahan per lapisan

| Lapisan | Perubahan |
|---|---|
| Agen/tool | Tool baru `tampilkan_hasil(result_id, judul, view)` dan `bandingkan(left, right, keys, measures)`; `run_sql` tetap satu-satunya jalan ke data. Katalog hasil (`result_catalog`) yang sudah ada dipakai sebagai sumber `result_id`. |
| Penyusun jawaban | Merakit `blocks` dari panggilan tool, memeriksa klaim per blok, lalu menghasilkan respons lama bila hanya satu blok. |
| Pemeriksa | Pemeriksa angka per blok; pemeriksa komparasi tahun yang ada menjadi blok `comparison`. |
| Frontend | Penyaji daftar blok menggantikan satu kartu; tabel/grafik per blok; label `hypothesis`. Ekspor Excel satu sheet per blok. |
| Audit | Catat `blocks` ringkas, `result_id` → SQL, dan klaim yang ditolak. |
| Tes kontrak | Tambah modul kontrak; daftarkan di inventaris; snapshot rute hanya berubah bila ada rute baru. |

## 4. Mode diskusi dan anomali

- Temuan dicari deterministik: SQL/statistik sederhana (perubahan bulan ke bulan di luar
  kebiasaan, nilai ekstrem, periode kosong per kalender, parsial vs lengkap). Model hanya
  memilih apa yang ditelusuri dan menjelaskan temuan.
- Setiap telusuran lanjutan menjadi `result` baru; temuan memakai `finding` dengan `evidence`.
- Data parsial/terpotong tidak boleh dibaca sebagai penurunan (aturan cakupan yang ada).
- Penyebab di luar data selalu `hypothesis`.

## 5. Tahap dan bukti

1. Cakupan katalog metrik dari audit (lihat §6).
2. Satu kasus ujung ke ujung: "bandingkan 2023 dan 2024" menghasilkan blok 2023, 2024, perbandingan.
   Bukti: eval golden set kasus baru, tes kontrak blok, uji UI nyata.
3. Mode diskusi/anomali di atas fondasi itu, dengan kasus eval anomali yang dijawab dari data.
4. Ukur ulang akurasi, token dan waktu terhadap baseline #121–#123 sebelum diperluas.

## 6. Hasil pengukuran cakupan awal (2026-11-30)

Sumber: `audit_logs` lokal, 400 pertanyaan teratas menurut frekuensi dari 1452 unik, setelah
membuang catatan aksi admin. Pengelompokan memakai kata kunci kasar (bukan penilaian manusia).

Penting: audit ini didominasi pertanyaan uji/regresi buatan kita sendiri, bukan lalu lintas
pengguna nyata. Angka di bawah memperkirakan keluarga topik, bukan kombinasi metrik/dimensi/filter.

| Kelompok | % pertanyaan unik | % kemunculan |
|---|---|---|
| Penjualan (unit/omzet) | 20 | 18 |
| Perbandingan antar periode/domain | 18 | 17 |
| Servis (WO/faktur/kunjungan) | 11 | 12 |
| Pembelian | 6 | 10 |
| Ranking top-N | 8 | 7 |
| Master/daftar | 3 | 2 |
| **Terkandung dalam katalog** | **66** | **66** |
| Lanjutan pendek ("per bulan", "per model") | 8 | 16 |
| Penjelasan/meta hasil sebelumnya | 7 | 6 |
| Tidak jelas ("hasil analitik 2023") | 13 | 6 |
| Sapaan, serangan | 1, <1 | 1, 1 |

Pembacaan: sekitar dua pertiga pertanyaan masuk keluarga yang dapat dikompilasi dari definisi
baku. Pertanyaan lanjutan pendek mengubah hasil sebelumnya (kontrak request v2), jadi ikut
tercakup bila hasil asalnya tercakup. Ambang kelayakan yang saya tetapkan sendiri (≥70%)
dicapai hanya bila lanjutan dihitung, dan itu bergantung pada kualitas pengelompokan kata
kunci. Perlu dikonfirmasi pada lalu lintas pengguna nyata sebelum investasi besar.

## 7. Penyimpangan dari rancangan saat dikerjakan (2026-11-30)

- Pemicu blok: TIDAK memerlukan kata kunci dari pengguna. Model memutuskan dari maksud pertanyaan
  (instruksi pemilihan hasil). Satu hasil berkolom tahun yang memuat tepat tahun-tahun yang dibandingkan
  juga dipecah per tahun oleh aplikasi tanpa query baru (`partisi_per_tahun`). Jawaban multi-domain lama
  (tab) ditampilkan dengan blok yang sama.
- Pemilihan hasil jamak lewat tool `respond_to_conversation` kind `data_answer`
  (`result_id` + `additional_result_ids` + `result_titles`), bukan tool baru. Hasil pertama tetap
  hasil utama untuk kontrak lama; kolom, baris dan SQL tingkat atas milik hasil pertama.
- Narasi tiap blok disusun aplikasi dari barisnya sendiri; teks `answer` model tidak dipakai pada
  jawaban beberapa blok. Judul dari model disaring (tanpa persen, rupiah, angka mirip nilai).
- Perbandingan hanya untuk tepat dua hasil dengan struktur kolom sama; 3+ hasil tampil tanpa
  perbandingan otomatis. Kunci `YYYY-MM`/awal bulan dipasangkan menurut bulan.
- Gerbang bentuk hasil dilonggarkan SECARA TERBATAS: query yang benar-benar satu tahun (tanpa nama,
  filter atau literal tahun lain selain batas atas eksklusif) diterima untuk pertanyaan perbandingan
  mana pun; `comparison_coverage_error` dijalankan saat memilih hasil (agar model bisa memperbaiki),
  pada hasil run_sql (memaksa pemilihan) dan di akhir, dan menolak jawaban yang gabungan hasilnya
  tidak menutup semua tahun yang diminta. Rentang berlabel ganda tetap ditolak (regresi tertulis).
- Ekspor Excel: blok diperlakukan seperti tab pada snapshot (satu lembar per blok, dipilih lewat id).
- Tampilan: komponen blok baru (`components/User/blok/`), bukan kartu jawaban lama bertumpuk: grafik
  dan tabel berdampingan (container query), pilihan metrik, kartu total, rupiah ringkas dengan angka
  penuh pada `title`, kolom konstan (mis. tahun) tidak diulang di tabel.
- Belum: tindak lanjut percakapan yang merujuk blok tertentu (konteks hasil sebelumnya hanya
  melihat hasil pertama).

## 8. Keputusan yang butuh pengguna

- Daftar metrik baku dan definisinya (tipe vs model kendaraan, pembelian neto, laba).
- Batas jumlah blok dan query eksplorasi per jawaban.
- Apakah blok `hypothesis` boleh tampil tanpa tombol konfirmasi/analisis lanjutan.
