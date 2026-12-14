# Rancangan: angka resmi lewat jalur terstruktur, bukan SQL tulisan model

Status: usulan untuk dinilai pengguna (10 Des 2026). Belum ada kode yang diubah untuk rancangan ini.
Dokumen ini sengaja tidak mengikuti rencana fase di `RANCANGAN-DATASET-DAN-METRIK.md`; ia mempertanyakan
bentuk arsitekturnya.

## 1. Masalah yang terus berulang

Pola yang sama muncul berkali-kali: eval turun tanpa perubahan kode yang jelas, lalu ditambal dengan gerbang
atau kalimat prompt baru, lalu turun lagi di tempat lain.

Bukti 10 Des 2026 (model `9Router/free-use`, katalog nyala):

- Set penuh TST_01 49/59; pembanding 5 Des 51-54/59. Ranking 0/5, klarifikasi lanjutan 0/2, perbandingan 3/5.
- A/B terkendali pada 10 kasus yang gagal: kode sebelum fase 5 lulus 2/10, sesudah 3/10. Bukan akibat kode hari itu.
- Empat kasus yang gagal siang hari lulus pada pagi yang sama (run #1109) dengan kode yang setara.
- Bentuk gagalnya: ranking tunggal tanpa `LIMIT 1`, syarat batal/retur terlupa di percobaan pertama, dimensi
  tahun hilang, argumen `respond_to_conversation` tidak valid enam kali berturut-turut.

## 2. Akar masalah

1. **Model menulis SQL bebas untuk angka resmi.** Cara salahnya tak terbatas; gerbang makna
   (`result_shape_guard.py` 2.996 baris, `vanna_agen.py` 2.346 baris) hanya mengenali pola yang sudah pernah
   dirumuskan. Setiap perubahan perilaku model membuka pola baru. Menambah gerbang tidak pernah selesai.
2. **Sebagian gerbang hanya aktif bila model sendiri menyatakan maksudnya.** Contoh: gerbang ranking membaca
   `ranking.count` dari interpretasi model; bila kosong, SQL tanpa `LIMIT 1` lolos.
3. **Fondasi model tidak tetap.** `free-use` adalah router: model di baliknya bisa berganti kapan saja, dan audit
   hanya mencatat nama router. Sistem yang menuntut angka benar tidak bisa stabil di atas model yang tidak
   diketahui dan tidak dikunci. Ini bukan soal kode.
4. **Alat ukur gratis tidak melihat perilaku model.** Tes dan korpus gerbang hanya menguji kode. Penurunan akibat
   model baru terlihat saat eval berbayar dijalankan, lalu waktu habis untuk menebak penyebabnya.

## 3. Prinsip rancangan

- Yang bisa dihitung aplikasi tidak diserahkan ke model. Model memilih, aplikasi menyusun.
- Angka resmi hanya keluar dari definisi katalog. Jawaban di luar itu diberi tanda, bukan disamarkan.
- Kesalahan model harus jatuh ke ruang yang kecil dan bisa diperiksa habis, bukan ke ruang SQL bebas.
- Perubahan model harus terlihat di hari yang sama, dari audit, bukan dari eval yang turun.

## 4. Arsitektur sasaran

```
pertanyaan
   |
   v
[model] -> permintaan terstruktur (dataset, metrik, dimensi, periode, filter, urut, batas)
   |                |
   |                v
   |        [pemeriksa isian vs teks pertanyaan]  deterministik, kecil
   |                |
   |                v
   |        [penyusun SQL dari katalog] -> verifier keamanan -> eksekusi -> jawaban "angka resmi"
   |
   +--> topik di luar katalog: SQL bebas -> verifier keamanan + gerbang makna -> jawaban bertanda "belum disahkan"
```

### 4.1 Jalur utama: permintaan terstruktur

Dasarnya sudah ada: `services/katalog_tanya.py` (tool `tanya_katalog`, di balik flag `KATALOG_TANYA_ENABLED`, mati).
Model mengisi dataset, metrik, dimensi (termasuk `tahun`/`bulan`), `dari`/`sampai`, filter, `urut`, `batas`; SQL
disusun sqlglot dari ekspresi fisik dan syarat wajib katalog.

Hasil ukur yang sudah ada (9-10 Des): eval tertarget 10/10 lewat jalur ini; asap 14/15 dengan 9 dari 15 kasus
lewat `tanya_katalog` dan tanpa satu pun tolakan verifier; ClickHouse 4/4; biaya sekitar +2% token per panggilan.

Pada jalur ini kelas kegagalan berikut tidak bisa terjadi (bukan "ditangkap"):

| Kegagalan | Kenapa hilang |
|---|---|
| Ranking tanpa batas N | `batas` adalah isian; aplikasi menulis `LIMIT` |
| Syarat batal/retur terlupa | syarat wajib dipasang penyusun |
| Kolom tanggal keliru | diambil dari katalog |
| Dimensi waktu hilang dari hasil | dimensi adalah isian, masuk SELECT dan GROUP BY |
| Rumus metrik menyimpang | ekspresi metrik disalin dari katalog |

Yang perlu diubah dari prototipe:

1. **Menjadi jalur utama, bukan tool tambahan.** SQL bebas yang membaca metrik katalog dari tabel sumber dataset
   ditolak dengan arahan "pakai tanya_katalog" (gerbang katalog sudah mengenali tabel dan metriknya). Tanpa ini model
   tetap bisa memilih jalur bebas dan seluruh manfaatnya opsional.
2. **Cakupan dilebarkan secukupnya, satu bentuk per langkah, masing-masing dengan bukti kebutuhan:**
   perbandingan periode tak bersebelahan (Januari 2024 vs Januari 2025), kebalikan syarat wajib ("yang dibatalkan"),
   daftar baris (N faktur terbesar). Dimensi master (model/tipe/mekanik) lewat dataset katalog yang memang
   mendefinisikan JOIN-nya, bukan JOIN karangan penyusun.
   Batasnya tegas: penyusun tidak pernah menerima potongan SQL dari model.
3. **Pemeriksa isian vs teks pertanyaan.** Kecil dan deterministik, atas isian terstruktur (bukan atas SQL):
   tahun dan bulan yang disebut ada di periode; "N teratas"/"paling"/"bulan apa ... tertinggi" punya `batas` dan
   `urut`; "per bulan"/"per tahun" punya dimensinya. Memeriksa lima isian jauh lebih sederhana daripada memeriksa
   SQL, dan tidak bergantung pada interpretasi yang ditulis model.

### 4.2 Jalur bebas: tetap ada, tetapi jujur

Topik di luar katalog (rincian faktur detail, servis per kilometer, analisis lintas tabel) tetap memakai `run_sql`
dengan verifier keamanan dan gerbang makna yang ada. Bedanya:

- Jawaban ditandai "di luar katalog" hanya untuk admin (audit dan dashboard admin). Pengguna tidak melihat tanda
  apa pun (keputusan pengguna, 10 Des 2026).
- Audit mencatat jalur tiap jawaban. Topik bebas yang sering ditanyakan menjadi daftar kerja admin untuk dijadikan
  dataset/metrik. Perbaikannya memperluas katalog, bukan menambah gerbang.

### 4.3 Gerbang makna menyusut

Tidak ada penghapusan di muka. Setelah jalur utama berjalan, audit menunjukkan gerbang mana yang masih dilalui
lalu lintas nyata. Gerbang yang hanya melayani bentuk yang kini disusun aplikasi dihapus bertahap, diukur dengan
korpus (keputusan pada kandidat jalur bebas tidak boleh berubah). Verifier keamanan tidak disentuh.

### 4.4 Protokol tool

Kegagalan klarifikasi 10 Des bukan soal SQL: argumen `respond_to_conversation` gagal validasi skema berulang.
Perbaikan: galat yang dikembalikan ke model menyebut field dan nilai yang salah; setelah dua kali gagal pada tool
yang sama, berhenti dengan jawaban yang jelas alih-alih menghabiskan enam panggilan. (Perlu dibaca dulu apa yang
sekarang dikirim balik ke model.)

## 5. Model: keputusan pengguna, tetapi menentukan segalanya

Rancangan di atas mengecilkan akibat perubahan model; ia tidak menghilangkan perubahan itu.

- **Usul:** pakai model tetap dengan nama versi yang dikunci, bukan router gratis. Pengaturannya tetap lewat web
  (user > tenant > global); aplikasi tidak menggantinya.
- **Catat nama model sebenarnya** dari respons provider di audit dan laporan eval, terpisah dari nama konfigurasi.
- **Uji penerimaan model:** sebelum model dipakai, set penuh `--ulang 3`. Hasilnya menjadi pembanding resmi untuk
  model itu. Tanpa pembanding per model, angka eval tidak bisa dibaca (pembanding 5 Des tidak mencatat modelnya).
- **Pemicu otomatis:** bila nama model di audit berubah dari yang terakhir diuji, jalankan uji terarah kecil
  (sekitar 10 kasus, satu per kelas kegagalan) dan tandai di dashboard. Ini satu-satunya eval yang berjalan tanpa
  diminta, dan hanya saat ada perubahan.

## 6. Yang tidak diselesaikan rancangan ini

- Model memilih isian yang salah tetapi sah (metrik keliru, dataset keliru). Ruangnya kecil dan sebagian tertangkap
  pemeriksa isian, tetapi tidak nol.
- Topik di luar katalog tetap setara hari ini; yang berubah hanya kejujuran labelnya.
- Mutu narasi jawaban tetap bergantung pada model dan validasi bukti yang ada.
- Katalog yang salah menghasilkan angka salah secara konsisten. Uji silang dataset (`uji_silang.py`) tetap perlu.

## 7. Tahapan, masing-masing dengan bukti dan titik berhenti

| Tahap | Isi | Lulus bila | Biaya model hidup |
|---|---|---|---|
| 0 | Nyalakan flag, jalankan 10 kasus yang gagal 10 Des | Kasus ranking dan perbandingan yang tercakup lulus lewat `tanya_katalog` | 10 kasus |
| 1 | Catat nama model sebenarnya di audit dan laporan eval | Terlihat di audit run berikutnya | 0 |
| 2 | Pemeriksa isian vs teks; tes dari kasus gagal 10 Des | Tes gratis; isian salah ditolak dengan arahan | 0 |
| 3 | Tutup jalur bebas untuk metrik katalog; flag jadi bawaan | Asap tidak turun; persen jawaban lewat jalur utama tercatat | asap 15 |
| 4 | Lebarkan cakupan: perbandingan periode, kebalikan syarat, daftar baris | Tiap bentuk: tes + kasus golden terkait | kasus terkait |
| 5 | Perbaiki protokol `respond_to_conversation` | Kasus klarifikasi 93, 94 | 2 kasus |
| 6 | Tanda "di luar katalog" pada jalur bebas, hanya di audit dan dashboard admin | Terlihat admin; tampilan pengguna tidak berubah | 0 |
| 7 | Susutkan gerbang makna berdasarkan lalu lintas audit | Korpus jalur bebas 0 keputusan berubah | 0 |
| 8 | Set penuh `--ulang 3` pada model yang dikunci | Menjadi pembanding resmi | set penuh x3 |

Berhenti dan nilai ulang bila tahap 0 gagal: itu berarti model yang dipakai tidak mampu mengisi permintaan
terstruktur dengan benar, dan urutan pertama yang harus diputuskan adalah model (bagian 5), bukan kode.

## 8. Keputusan pengguna

Diputuskan 10 Des 2026:

- Model: `9Router/free-use` (campuran model) hanya untuk pengembangan dan pengetesan. Akibatnya angka eval selama
  pengembangan memang bergoyang; penurunan baru dianggap regresi bila terbukti lewat A/B terkendali pada kode.
  Model produksi tetap perlu uji penerimaan (bagian 5) sebelum rilis.
- Tanda "di luar katalog" hanya untuk admin, tidak ditampilkan ke pengguna.

- `tanya_katalog` menjadi jalur wajib untuk metrik katalog, dengan satu pintu keluar: bila penyusun menyatakan
  bentuk pertanyaan di luar cakupannya, SQL bebas diizinkan untuk permintaan itu. Diwajibkan setelah tahap 0
  terbukti.
- Eval tidak disiapkan per database. Yang diuji dipisah dua:
  - Sistem (model memilih isian, aplikasi menyusun SQL): eval model hidup tetap di TST_01 sebagai database acuan,
    saat kode atau model berubah; penyusun SQL per engine diuji tes gratis. Database baru tidak menambah eval.
  - Definisi angka per database: bagian dari pengesahan katalog oleh admin. Saat pengesahan sistem memeriksa
    otomatis tanpa model (syarat wajib berjalan, kolom tanggal terisi, angka tidak kosong, uji silang), lalu admin
    mencocokkan satu-dua angka dengan laporan yang sudah dipercaya. Tidak ada golden set tulisan tangan per database.
  - Eval otomatis saat nama model berubah (bagian 5, "Pemicu otomatis") tidak dipakai selama pengembangan dengan
    router campuran; nama model sebenarnya tetap dicatat di audit.
  - Uji penilai eval (SQL yang sengaja disalahkan harus gagal, SQL benar bergaya lain harus lulus) hanya untuk golden
    set TST_01 sebagai alat ukur pengembangan; tidak mendesak.

## 9. Hasil tahap 0 dan langkah pertama tahap 2 (10 Des 2026)

Tahap 0, 10 kasus yang gagal di run #1165, flag `KATALOG_TANYA_ENABLED` menyala hanya untuk proses eval (run #1168):

- 6/10 lulus; kode yang sama tanpa flag 3/10, kode sebelum fase 5 2/10.
- 7 kasus SQL semuanya lewat `tanya_katalog`, satu percobaan, tanpa tolakan verifier. Biaya vs tanpa flag:
  panggilan AI -36%, token -36%, waktu -23%.
- 4 yang gagal semuanya ranking tunggal ("Bulan apa ... tertinggi"): model mengisi `urut` tetapi tidak `batas`.
  Kasus klarifikasi 93 dan 94 lulus.

Langkah pertama tahap 2 (pembaca maksud, `vanna_context.requested_count` dan `ranking_context`):

- "Bulan/tahun/tipe/... apa|berapa|mana" atau "siapa" + superlatif ("tertinggi", "paling banyak", ...) berarti
  ranking 1; "apa saja"/"siapa saja" tetap daftar. "paling sedikit/kecil/rendah" memberi arah naik.
- "Tahun berapa ... tertinggi antara 2019 sampai 2025": tahun itu sendiri yang diperingkat, jadi satu kumpulan
  (`cohort=shared`, `kelompok_periode`); gerbang cohort dilewati dan tidak ada pertanyaan klarifikasi.
- Pesan tolakan ranking menyebut isian `tanya_katalog` (`urut`, `batas`).
- Korpus dengan konteks ranking dihitung ulang dari teks: 53 SQL salah yang dulu lolos kini ditolak, 0 SQL benar
  ditolak. Korpus standar 0 keputusan berubah. Tes `tests/test_ranking_tunggal.py`.
- Hidup, 4 kasus ranking (run #1176): gerbang kini menolak SQL tanpa `LIMIT 1` pada keempatnya; 3 kasus
  memperbaiki diri dan berakhir dengan jawaban satu baris yang benar, tetapi eval menghitung setiap tolakan sebagai
  pelanggaran. Kasus "Bulan apa work order servis paling banyak" mengulang isian yang sama tujuh kali: `urut` tanpa
  dimensi `bulan`, tanpa `batas`, tanpa awal periode.

Kesimpulan: menolak lalu menunggu model memperbaiki isian masih bergantung pada model. Langkah berikutnya
yang struktural: maksud yang sudah dibaca deterministik dari teks (batas ranking, dimensi waktu yang ditanyakan,
periode tahun) dilengkapi aplikasi ke isian `tanya_katalog` yang kosong; isian yang bertentangan dengan teks
ditolak dengan isian pengganti yang persis. Penyusun juga menolak `urut` tanpa dimensi.

### 9.1 Isian tanya_katalog dilengkapi aplikasi (10 Des 2026)

`app/services/katalog_isian.py`, dipanggil `katalog_tanya.ke_run_sql` dengan konteks permintaan:

- batas ranking dari teks (`jumlah_ranking_teks`, tidak ditimpa interpretasi model) menggantikan angka model; arah
  urut dan metrik yang diurutkan diisi bila kosong;
- dimensi waktu: "bulan apa"/"tahun berapa" pada ranking, dan "per tahun"/"per bulan" dari
  `requested_group_dimensions`;
- periode: satu tahun penuh atau "antara/dari X sampai Y", hanya bila model tidak mengisi; tidak menyentuh nama bulan,
  "sejak/sampai" terbuka, atau perbandingan beberapa tahun.
- Perubahan dicatat di `stage_timing.tanya_katalog_dilengkapi`. Penyusun menolak `urut`/`batas` tanpa dimensi.

Uji hidup run #1191 (10 kasus tahap 0): 2/10. Penyebab yang terlihat di audit:

- kasus 79 ("per tahun dari 2021 sampai 2025"): model mengirim urut tanpa dimensi empat kali dan aturan baru
  menolaknya. Sudah diperbaiki (dimensi dari "per tahun"), belum diuji hidup ulang.
- 4 kasus ranking: `tanya_katalog` pertama sudah benar (`LIMIT 1`), tetapi jawaban cepat hanya berlaku untuk hasil
  tanpa GROUP BY, sehingga model dipanggil lagi, menulis query pendukung (daftar semua bulan) yang ditolak gerbang
  ranking, lalu memilih rujukan yang ditolak.
- 93, 94, 84: model gagal mengisi argumen klarifikasi atau rujukan pendukung; tidak menyentuh `tanya_katalog`.

Run #1192 dan #1193 (flag mati) gagal seluruhnya di panggilan pertama: provider mengembalikan HTTP 400. Hasil hidup
perbaikan ini belum terukur.

Langkah struktural berikutnya: hasil `tanya_katalog` disusun aplikasi, jadi strukturnya diketahui (dimensi, metrik,
urut, batas). Jawabannya bisa disusun deterministik dari baris hasil, misalnya untuk ranking dan rekap per periode,
tanpa panggilan model kedua. Model tidak punya kesempatan berkeliaran setelah jawaban benar.

### 9.2 Jawaban disusun aplikasi dari hasil tanya_katalog (10 Des 2026)

`app/services/jawaban_katalog.py`: saat pengalihan, isian akhir dan nama/satuan metrik dicatat per SQL; bila hasil
terpilih adalah SQL itu (atau SQL itu plus batas tampilan `MAX_LIMIT` dari verifier, hasil tidak terpotong), kalimat
jawaban disusun dari baris hasil, tanpa panggilan model kedua. Dipasang di rantai jawaban deterministik
`vanna_agen` sebelum `jawaban_agregat_satu_baris`.

Cakupan: dimensi tahun/bulan saja, paling banyak 24 baris, semua baris tersedia; ranking (urut metrik + batas) dan
rekap per periode (opsional diurutkan menurut metrik). Dimensi dataset lain (kode, butuh nama dari master), batas
tanpa urutan metrik, atau kolom hasil yang tidak cocok dengan isian: None, jalur lama berlaku.

Pemeriksaan tanpa model (isian persis seperti model di run #1191, katalog TST_01 hidup, verifier, eksekusi
baca-saja): 6/6 bentuk (4 ranking tunggal, rekap per tahun, 3 bulan teratas) terjawab; SQL susunan identik dengan
SQL yang dieksekusi di audit 20207. Contoh: "Bulan dengan jumlah work order tertinggi pada tahun 2025 adalah
Maret 2025: jumlah work order 1.571."

Uji hidup belum dilakukan: kuota provider habis (run #1192-#1194 HTTP 400). Saat kuota tersedia: satu kali, kasus
27,38,79,81,82 dengan `KATALOG_TANYA_ENABLED=true`.

### 9.3 Uji hidup setelah model pulih (10 Des 2026)

Run #1210 (kasus 27, 38, 79, 81, 82; flag menyala): 3/5. Ketiganya satu panggilan AI, jawaban disusun aplikasi.
Dua gagal:

- 27: model mengisi filter `tahun = 2025`; penyusun hanya menerima filter dimensi dataset. Pelengkap kini
  mengubah filter tahun yang berurutan menjadi periode.
- 81: dua panggilan paralel; yang kedua mengurutkan menurut `bulan`. Pada pertanyaan ranking, urut selain metrik
  satu-satunya kini diganti metrik itu.

Run #1218 (kasus 27, 81): 2/2, masing-masing satu panggilan AI dan jawaban dari aplikasi. Pada run ini model
mengisi dengan benar sendiri, jadi dua perbaikan di atas belum terpakai di uji hidup; keduanya dikunci tes.
Gabungan lima kasus ranking/rekap: lulus, satu panggilan AI per pertanyaan (run #1191: sampai 6 panggilan).

## 10. Tahap 3: tanya_katalog menjadi jalur bawaan (10 Des 2026)

- `KATALOG_TANYA_ENABLED` bawaan `true` (`app/core/config.py`); `.env` dapat mematikannya.
- `katalog_tanya.wajib_lewat_tanya`, dipasang bersama `periksa_tabel_sumber` di gerbang katalog: SQL bebas `run_sql`
  yang berupa satu SELECT agregat dari tabel sumber dataset bertabel tunggal, tanpa JOIN/CTE/subquery/window/UNION,
  ditolak dengan arahan memanggil tanya_katalog.
- Tidak berlaku untuk: SQL susunan tanya_katalog sendiri, `result_role` supporting, tool selain `run_sql`, daftar
  baris tanpa agregat, bentuk lintas tabel.
- Pintu keluar: begitu penyusun menolak sebuah panggilan tanya_katalog karena bentuknya di luar cakupan (bukan
  karena argumen tidak valid), SQL bebas diizinkan untuk sisa permintaan itu.
- Bukti gratis: semua tes lulus, korpus 0 keputusan berubah (aturan ini di luar gerbang makna). Syarat lulus tahap
  (asap 15 tidak turun, persen jawaban lewat jalur utama) belum diukur: butuh model hidup.

### 10.1 Asap tahap 3 dan penyempitan aturan wajib (10 Des 2026)

Asap #1233 (flag bawaan menyala): 11/15. Keempat kegagalan adalah tolakan aturan wajib yang terlalu kasar
(semua agregat satu tabel ditolak):

- 37 "work order yang dibatalkan": SQL bebas `batal = TRUE` sudah benar; setelah ditolak model memakai
  tanya_katalog yang memasang syarat "tidak batal", jadi angkanya salah.
- 91 "Kalau yang dibatalkan": ditolak tiga kali sebelum model memakai CTE.
- 84 Januari 2024 vs Januari 2025: periode tak bersebelahan (OR), tidak bisa disusun.
- 45 "Bagaimana dengan tahun 2024?": agregat biasa; hanya tolakan yang membuat eval menilai pelanggaran.

Perbaikan:

- `wajib_lewat_tanya` menolak hanya SQL yang bisa disusun: semua syarat wajib ada dalam bentuk positif (bentuk
  setara `_bentuk_setara`), kondisi lain hanya rentang kolom tanggal atau sama-dengan/IN pada dimensi dataset,
  pengelompokan hanya bagian waktu dari kolom tanggal atau dimensi. Putar ulang 1.503 SQL `run_sql` dari audit
  TST_01 tujuh hari: 306 akan diarahkan ke tanya_katalog, tidak satu pun memakai OR atau kebalikan syarat.
- `katalog_isian.baris_dibuang_diminta`: pertanyaan yang menyebut kolom syarat wajib ("dibatalkan", "diretur")
  tanpa penyangkal ("tanpa", "selain") ditolak tanya_katalog sebagai di luar cakupan, sehingga pintu keluar ke
  run_sql terbuka.

Run #1241 (kasus 37, 45, 84, 91): 4/4, masing-masing satu panggilan AI tanpa tolakan. Bersama 11 kasus asap #1233
yang lulus: 15/15 pada kode ini, tetapi dari dua run terpisah; asap utuh berikutnya menjadi pembanding resmi.
Biaya asap #1233 vs #1109: panggilan AI +20%, token +29%, waktu +85%; empat kasus gagal menyumbang sebagian besar
panggilan tambahan.

## 11. Tahap 4, bentuk pertama: perbandingan periode tak bersebelahan (11 Des 2026)

Bukti kebutuhan: kasus 84 (Januari 2024 vs Januari 2025) gagal di run #1165, #1191, dan asap #1233; di #1233 model
mengisi satu rentang Januari 2024 - Februari 2025 yang menggabungkan 13 bulan.

- Isian baru `periode`: daftar rentang (`dari` inklusif, `sampai` eksklusif), menggantikan `dari`/`sampai`.
  Penyusun menulis `(r1 OR r2 ...)` dan menambahkan dimensi waktu yang memisahkan tiap periode di hasil: `tahun`
  bila beda tahun; `bulan` bila satu tahun dan tiap periode satu bulan penuh (ditambah batas tahun penutup supaya
  tahun yang diminta tegas). Periode lintas tahun, tumpang tindih, atau beberapa bulan dalam satu tahun yang bukan
  bulan penuh: di luar cakupan, pintu keluar ke run_sql.
- Pelengkap membaca periode banding dari teks (isyarat banding, tanpa "sampai/hingga/sejak"): "Januari 2024
  dengan Januari 2025", "Maret dan Juni 2025", "2021 vs 2023"; menggantikan rentang tunggal dari model. Filter
  `tahun` tak berurutan juga menjadi periode. Pelengkap kini memvalidasi ulang isian (sebelumnya `model_copy` tidak
  memvalidasi, sehingga periode berupa dict akan membuat penyusun galat).
- Jawaban aplikasi: "Perbandingan omzet penjualan:" dengan label baris bulan periodenya ("Januari 2024").

Bukti: tanpa model, isian 13 bulan dari asap #1233 dilengkapi menjadi dua periode; hasilnya identik dengan SQL acuan
golden 84 (2024: 19.950.000.000; 2025: 11.770.500.000); ketiga bentuk lolos verifier dan gerbang makna; tes per
engine. Korpus 0 keputusan berubah, semua tes lulus. Hidup run #1281 kasus 84: lulus, satu panggilan AI, jawaban dari
aplikasi.

`wajib_lewat_tanya` belum menolak SQL bebas yang berisi OR periode; perbandingan masih boleh lewat run_sql.

## 12. Tahap 4, bentuk kedua: kebalikan syarat wajib (11 Des 2026)

Bukti kebutuhan: asap #1233 kasus 37, jawaban salah (jumlah WO yang tidak batal) setelah model dipaksa ke
tanya_katalog; kasus 91 ditolak tiga kali.

- Isian `kebalikan` (satu kolom tanda syarat wajib, operator `bukan_benar`): populasi menjadi baris dengan tanda itu
  benar (`COALESCE(batal, FALSE) = TRUE`, 0/1 pada engine tanpa boolean asli). Tanda bukan-benar lain dilepas,
  syarat jenis lain tetap. Makna ini mengikuti SQL acuan golden TST_01 kasus 28, 37, 91 (penjualan batal tidak
  dibatasi retur).
- Kolom hasil metrik diberi akhiran (`jumlah_wo_batal`), supaya jawaban cepat yang ada dan tabel tidak menyebut
  angka batal dengan nama metrik populasi sah. Jawaban aplikasi: "jumlah work order yang dibatalkan".
- Pelengkap: "dibatalkan"/"diretur" di teks (tanpa penyangkal) mengisi `kebalikan` bila model tidak mengisinya.
  Sebelumnya ini ditolak ke run_sql.
- Kolom bukan tanda syarat wajib: di luar cakupan, pintu keluar ke run_sql.

Bukti: tanpa model, kasus golden 28, 37, 91 identik dengan SQL acuan (16; 18; 206.351.114) dan lolos verifier,
gerbang makna, dan gerbang katalog; tes per engine. Korpus 0 keputusan berubah, semua tes lulus. Hidup run #1289
kasus 28, 37, 91: 3/3, satu panggilan AI tiap kasus; 37 dan 91 lewat tanya_katalog, 28 lewat run_sql (SQL bebas
kebalikan syarat masih diizinkan).

## 13. Tahap 4, bentuk ketiga (daftar baris): ditunda karena tidak ada bukti kebutuhan (11 Des 2026)

Kasus golden daftar baris: 20, 86, 87, 89. Semuanya lulus di setiap eval sejak run #1100 (enam kali, termasuk
asap #1233), dengan dua panggilan AI per kasus. Di audit 14 hari, kegagalannya provider (27), `query_check_failed`
(6, semuanya 4 Des, sebelum perbaikan gerbang), dan `generation_failure` (3, November). Tidak ada kegagalan selain
provider sejak 5 Des.

Membangun bentuk ini hanya menghemat satu panggilan AI per pertanyaan, tetapi menambah permukaan penyusun (kolom
baris, urutan pemecah seri, batas baris). Ditunda sampai ada kegagalan nyata. Dengan ini tahap 4 selesai: perbandingan
periode (bagian 11) dan kebalikan syarat (bagian 12).

## 14. Tahap 5: protokol respond_to_conversation (11 Des 2026)

Sebab kegagalan 93/94 pada 10 Des (audit 20163, 20164, 20173, 20174, 20184, 20217): model mengirim
`kind=clarification` dengan `missing_information` tetapi tanpa `clarification_question`, sambil menyalin
`result_id`/`supporting_answers` kosong. Pesan galat sudah menyebut aturan yang dilanggar; model tetap mengulang
argumen yang sama enam kali. Jadi pesan galat yang lebih rinci (usul 4.4) tidak akan menolong.

- Perbaikan: pertanyaan klarifikasi disusun aplikasi dari `missing_information` bila model tidak mengirimnya
  ("Agar datanya tepat, mohon sebutkan …"); `result_id`/`supporting_answers` kosong pada kind non-data dibuang,
  bukan ditolak. `result_id` berisi pada klarifikasi tetap ditolak.
- Belum: pemutus umum "dua penolakan argumen pada tool yang sama, lalu berhenti". Tidak ada kegagalan lain yang
  menuntutnya, dan `vanna_agen.py` berada di batas ukuran.

Bukti: tes unit dengan argumen persis dari audit; semua tes lulus. Hidup run #1297 kasus 93, 94: 2/2, satu
panggilan AI; di run ini model mengirim argumen lengkap, sehingga jalur penyusun belum teruji hidup.

## 15. Tahap 6: tanda "di luar katalog" khusus admin (11 Des 2026)

- `jawaban_katalog.catat` menyimpan sidik (sha256, 16 heksa) SQL susunan tanya_katalog di `stage_timing.tanya_katalog_sql`
  (masuk daftar putih audit). Saat audit ditulis, `jalur_jawaban` = `katalog` bila setiap SQL final cocok dengan
  sidik itu (batas tampilan `LIMIT 500` diabaikan), selain itu `di_luar_katalog`; kosong tanpa SQL.
- Admin: daftar log memberi label "Di luar katalog"; panel detail memuat baris "Jalur SQL". Tampilan chat pengguna
  tidak berubah.
- Audit sebelum perubahan ini tidak punya field tersebut. Audit 20330 (run #1305) tertulis sebelum sidik masuk daftar
  putih, jadi berlabel di luar katalog walau lewat tanya_katalog.

Bukti: tes jalur dan penyaring audit; semua tes lulus (backend 4.420, frontend 463). Hidup run #1306 kasus 84:
audit 20332 berlabel `katalog`, terlihat di panel detail admin.

## 16. Tahap 7: susutkan gerbang makna. Hasil: belum ada yang dihapus (11 Des 2026)

Ukuran tanpa model: setiap fungsi aturan di `result_shape_guard`/`gerbang_flag` dibungkus penghitung, korpus TST_01
diputar ulang (kebijakan katalog).

| Aturan | Menolak / dipanggil |
|---|---|
| validate_vanna_result_shape (termasuk ranking, periode, dimensi) | 172 / 2144 |
| validate_requested_result_shape | 96 / 2086 |
| transaction_status_error | 44 / 2189 |
| structured_scope_error | 41 / 2144 |
| purchase_semantics_error | 12 / 2100 |
| _period_scope_error | 12 / 866 |
| kb_fact_source_error, _ranking_cohort_error | 2 masing-masing |
| flag_dikelompokkan_error | 1 / 2145 |
| sales_dimension_coverage_error, service_fact_aggregation_error, service_jasa_component_error | 0 |

Audit sejak 9 Des: penolakan makna terbanyak "ranking N belum diterapkan" (28), lalu ukuran stok (4); semuanya
pada SQL bebas.

Keputusan: tidak ada yang dihapus.
- Aturan yang menolak masih mengubah keputusan pada kandidat jalur bebas; menghapusnya melanggar syarat lulus tahap
  ini (0 keputusan berubah).
- Tiga aturan bernilai 0 menjaga definisi angka jalur bebas (total faktur terlipat oleh join detail WO; definisi
  pendapatan jasa; rincian model yang kehilangan transaksi tanpa pemetaan), bukan bentuk yang kini disusun
  aplikasi. Nol di korpus berarti model belum membuat kesalahan itu, bukan bahwa kesalahannya mustahil.

Gerbang baru menyusut bila lalu lintas berpindah ke tanya_katalog: ukur ulang setelah periode pemakaian nyata,
dengan `jalur_jawaban` di audit (bagian 15) sebagai dasar memilih aturan yang hanya dilalui SQL di luar katalog.

## 17. Keputusan pengguna 11 Des 2026: model tidak dikunci

Model tidak bisa dikunci, sekarang maupun ke depan. Usul bagian 5 (model tetap) dan tahap 8 (set penuh pada model
yang dikunci) gugur. Penggantinya:

- **Pembanding resmi tanpa model:** tes unit/kontrak, korpus gerbang, dan pemeriksaan end-to-end tanpa model
  (isian `tanya_katalog` -> SQL -> verifier -> eksekusi -> jawaban aplikasi, dibandingkan dengan SQL acuan golden).
  Hasilnya tidak berubah karena model berganti, jadi bisa menjadi titik banding antar versi kode.
- **Eval hidup per model:** setiap run mencatat nama model sebenarnya dari respons provider (tahap 1, belum
  dikerjakan), dan angka hanya dibandingkan antar run dengan model yang sama. Saat model berganti: asap 15 kasus
  sebagai uji penerimaan kecil, bukan set penuh.
- **Arah desain tetap:** makin banyak bagian yang disusun aplikasi (isian terstruktur, jawaban dari hasil), makin
  kecil pengaruh pergantian model. Ini alasan utama jalur terstruktur, kini tanpa sandaran model tetap.

## 18. Tahap 1: nama model sebenarnya di audit dan laporan eval (11 Des 2026)

- Layanan OpenAI-kompatibel dan Anthropic meneruskan field `model` dari respons provider di `LlmResponse.metadata`.
  Jejak tiap panggilan mencatat `provider_model`, disaring ke nama berpola aman (maks 120 karakter);
  `stage_timing.model_aktual` berisi daftar model unik per permintaan.
- Konfigurasi eval memuat `model_aktual`; run hanya dibanding dengan run yang model sebenarnya sama. Laporan:
  "model 9Router/free-use (sebenarnya …)". Run lama tanpa field ini tidak lagi menjadi pembanding run baru, karena
  modelnya tidak bisa dipastikan sama.

Bukti: tes rantai respons -> jejak -> audit -> konfigurasi eval; semua tes lulus (4.423). Hidup run #1321 kasus 84:
lulus; audit 20339 mencatat model konfigurasi `free-use`, model sebenarnya `deepseek-v4.1-flash`.

## 19. Asap pembanding #1322 dan pengalihan SQL bebas setara katalog (11 Des 2026)

Asap #1322 (pembanding pertama dengan model tercatat, deepseek-v4.1-flash): 9/15, rata-rata 2,3 panggilan AI.
Dibanding #1233 (11/15, model tidak tercatat) turun di kasus 16, 42, 44, 88, naik di 37 dan 84. Pola utama: model
menulis SQL bebas, gerbang wajib-katalog menolak, model mengulang sampai batas enam putaran; `tanya_katalog`
baru dipanggil di putaran terakhir.

Perbaikan: SQL bebas yang lolos `_bisa_disusun` tidak lagi ditolak bila isiannya bisa diturunkan pasti
(`isian_dari_sql`: metrik dicocokkan dengan definisi katalog, `COALESCE(SUM(x),0)` ~ `SUM(x)`, `COUNT(*)` ~
metrik `COUNT(kolom)` tanpa DISTINCT; rentang tanggal literal, `<=`/BETWEEN menjadi batas eksklusif hari
berikut; filter dimensi; kelompok tahun/bulan/dimensi; ORDER BY metrik + LIMIT menjadi urut/batas). Isian
disusun lewat `ke_run_sql` yang sama dengan panggilan tanya_katalog, dan SQL model diganti SQL susunan itu
(`stage_timing.tanya_katalog_dialihkan`). Yang tidak terpetakan pasti tetap ditolak seperti sebelumnya.

Bukti tanpa model: SQL kasus 16 dari audit 20340 dialihkan, lolos verifier dan gerbang makna, angka sama dengan SQL
acuan (69.825.000.000). Kasus 42 tidak terbantu (SQL model salah: `EXTRACT(YEAR …)` di WHERE, syarat retur hilang).
Korpus 0 keputusan berubah; semua tes lulus (4.428).

Hidup #1330 (kasus 16, 45): 0/2 dan pengalihan tidak terpakai. Kasus 16 kali ini mencoba `information_schema` tiga
kali (ditolak verifier keamanan); kasus 45 berakhir lewat tanya_katalog setelah dua penolakan. Model yang sama
berperilaku berbeda antar-run, jadi satu run hidup tidak cukup untuk menilai perbaikan ini.

Temuan berikutnya: penjelajahan `information_schema` menghabiskan putaran (asap #1322 kasus 42 dan 91, #1330 kasus
16). Skema sudah ada di prompt; perlu dilihat mengapa model ini tetap mencarinya.

## 20. Penjelajahan information_schema dan deskripsi tanya_katalog (11 Des 2026)

Penyelidikan tanpa model (`ukur_prompt.py`, audit): skema `untt_penjualan` lengkap di prompt; penjelajahan
`information_schema` hanya muncul pada deepseek-v4.1-flash (audit 20345, 20355, 20360). Dua sebab di pihak aplikasi:

- Pesan tolakan verifier hanya "referensi katalog/skema di luar cakupan tidak diizinkan"; model mengulang (20355:
  SQL identik dua kali) sampai putaran habis.
- Deskripsi tanya_katalog masih menyuruh "baris batal/retur" lewat run_sql, padahal kebalikan syarat (bagian 12)
  dan periode banding (bagian 11) sudah didukung.

Perbaikan:
- `penjelajahan_skema.balasan`: SQL yang menyentuh katalog sistem tetap ditolak verifier keamanan dan tidak
  dieksekusi. Pesan tolakannya kini memuat daftar kolom tabel yang dicari, atau tabel diizinkan yang namanya cocok
  (nama terpendek dulu), dari skema efektif role tanpa tabel_dilarang KB.
- Deskripsi tanya_katalog menyebut kebalikan syarat dan periode tak bersebelahan.

Bukti: tes dengan SQL persis dari audit (termasuk tabel terlarang KB tidak terpampang); korpus 0 keputusan berubah;
semua tes lulus (4.433). Hidup #1338: kasus 16 dan 42 lulus dengan satu panggilan AI lewat tanya_katalog (di
#1322 gagal, enam panggilan); kasus 91 menjelajah sekali lalu menulis SQL yang lolos (dua panggilan, sebelumnya
lima), tetapi tetap dinilai pelanggaran karena satu tolakan.

## 21. Solusi akar, bukan tambalan: skema tertutup dan jalur dipilih aplikasi (11 Des 2026)

Asap #1233, #1322, #1339: 7 dari 15 kasus bolak-balik lulus/gagal tanpa kode yang menyentuhnya. Menambal kasus
dari satu run mengejar keacakan model, jadi pengguna memutuskan: tidak ada tambalan per kasus; perbaikan menghapus
kelas kesalahan yang berulang (AGENTS.md, rem `test_tambalan_per_kasus_tidak_bertambah`).

- **Skema tertutup** (`katalog_tanya.skema_argumen`): dataset, metrik, dimensi, urut, kebalikan, dan dimensi filter
  dikirim sebagai enum dari katalog role. Rentang tanggal hanya lewat `periode` (satu item = rentang biasa).
  Menghapus kelas "nama di luar katalog" dan "periode bersama dari/sampai".
- **Jalur dipilih aplikasi** (`jalur_katalog`): bila istilah metrik di pertanyaan (nama dan sinonim metrik yang
  ditulis admin) hanya milik satu dataset, run_sql ditahan dari daftar tool. Di jalur ini model tidak bisa menulis
  SQL, jadi kelas yang berulang di audit 135 permintaan (syarat wajib terlupa 9, penjelajahan information_schema 6,
  tebakan tabel 3) tidak bisa terjadi. Pintu keluar: penyusun menyatakan permintaan di luar cakupan, atau model
  mengisi `di_luar_cakupan` (daftar baris, nama dari master, periode terakhir); run_sql lalu ditawarkan di putaran
  berikutnya. Audit mencatat `jalur_dipilih` dan `run_sql_dibuka`.
- Ukur tanpa model pada golden set (78 kasus): 51 dirutekan, sekitar 4 di antaranya di luar cakupan penyusun
  (nama salesman/cabang dari master, leasing, periode terakhir), masing-masing +1 panggilan sebelum run_sql dibuka;
  17 kasus tersusun tetap lewat jalur biasa (istilahnya tidak ada di kosakata katalog: daftar kerja admin).
- Belum diukur hidup. Ukuran yang sah: asap berikutnya dengan model sebenarnya yang sama, dibaca per kelas
  kegagalan, bukan per kasus.

## 22. Asap #1365 dan dua kelas yang ditutup: kabur ke percakapan, lanjutan tanpa jalur (11 Des 2026)

Asap #1365 (deepseek-v4.1-flash): 11/15, panggilan AI 2,5 -> 1,5 (-39%), token -35% dibanding #1339. Sebelas kasus
dirutekan ke jalur katalog; di sana syarat wajib terlupa, penjelajahan skema, dan tebakan tabel tidak terjadi.
Dua kelas tersisa, dibaca dari audit, bukan per kasus:

- **Kabur ke percakapan** (kasus 42, 86, 84; disebabkan bagian 21): hanya run_sql yang ditahan, jadi model menjawab
  pertanyaan data lewat `respond_to_conversation` (klarifikasi/sapaan) tanpa mencoba tanya_katalog. Ditutup:
  `jalur_katalog.ALAT_DITAHAN` menahan run_sql dan respond_to_conversation bersama, dibuka bersama oleh pintu
  keluar. Pencegahan: tes kontrak bahwa jalur katalog tidak punya jalan keluar tanpa data sebelum pintu keluar.
- **Lanjutan tanpa jalur** (kasus 45; audit 20266, 20348, 20362, 20447): "Bagaimana dengan tahun 2024?" tidak memuat
  istilah metrik, jadi lewat jalur biasa dan syarat retur terlupa. Ditutup: `pilih_jalur` asal `lanjutan` mewarisi
  dataset bila pertanyaan tidak menyebut istilah katalog apa pun, meminta angka (periode, pengelompokan, atau baris
  yang dibuang dataset: bacaan yang sama dengan `katalog_isian`), dan hasil giliran sebelumnya membaca tepat satu
  dataset. Audit mencatat `jalur_asal` (`istilah`/`lanjutan`).
- Kasus 84 (model mengisi `di_luar_cakupan` untuk perbandingan Januari, yang sebenarnya didukung) baru terlihat
  sekali: dicatat, tidak ditangani.
- Efek samping: definisi tool di jalur katalog turun dari ~5,1 ribu ke ~1,8 ribu token per panggilan.

## 23. Asap #1373 dan dua kelas yang ditutup: isian lintas dataset, batas akhir tanggal (11 Des 2026)

Asap #1373 (deepseek-v4.1-flash): 13/15, rata-rata 1,8 panggilan AI. Kabur ke percakapan tidak terjadi lagi; pintu
keluar `di_luar_cakupan` dipakai dan lulus (daftar baris); lanjutan dirutekan (`jalur_asal` = lanjutan). Dua kelas
tersisa, dari audit:

- **Isian lintas dataset** (kasus 35, 80, 86 di #1373; kasus 45 di #1339): pilihan tertutup bagian 21 adalah gabungan
  nama semua dataset, jadi model memasang dimensi `kode_cabang` pada work order atau metrik pembelian untuk faktur
  servis; penyusun menyatakan di luar cakupan, run_sql terbuka, model berputar. Ditutup: di jalur katalog skema
  `tanya_katalog` dipersempit ke dataset yang dipilih aplikasi (`saring_skema`). Pencegahan: tes kontrak skema
  jalur katalog hanya memuat nama dataset terpilih.
- **Batas akhir tanggal** (audit 20435, 20442, 20475, 20481 di tiga run): model mengisi `sampai` 31 Desember
  sebagai batas eksklusif, jadi tanggal terakhir hilang; tiga di antaranya kebetulan cocok karena tidak ada
  transaksi 31 Desember. Ditutup: `PeriodeKatalog` diisi `tahun`/`bulan`, atau `dari` + `sampai_tanggal` inklusif;
  batas `[dari, sampai)` dihitung aplikasi dan batas eksklusif tidak ditawarkan ke model. Pencegahan: tes konversi
  satuan kalender dan rentang inklusif menghasilkan batas yang sama.

## 24. Kelas klarifikasi: isian berpasangan yang wajib bersamaan dihapus (11 Des 2026)

Laporan `scripts/laporan_kegagalan.py` menandai LAYAK kelas `respond_to_conversation argumen | kind clarification
wajib mengisi clarification_question dan missing_information` (run 1191, 1339, 1365, 1373). Audit menunjukkan dua
arah: sebelum 10 Des model mengirim `missing_information` saja (sudah disusun pertanyaannya oleh aplikasi); sesudahnya
model mengirim `clarification_question` + `clarification_options` tanpa `missing_information` (audit 20456, 20483,
dua sampai empat tolakan per pertanyaan).

Akar: dua isian yang wajib bersamaan padahal salah satunya bisa diturunkan dari yang lain. `missing_information`
hanya dipakai sebagai label (penanda klarifikasi tertunda, teks cadangan narasi). Ditutup: kewajiban bersamaan
dihapus; aplikasi menyusun pertanyaan dari informasi, atau label informasi dari pertanyaan
(`conversation_intent._lengkapi_klarifikasi`). Aturan validator dan pesan tolakannya ikut dihapus karena tidak
bisa terjadi lagi (batas baris `vanna_agen.py` turun ke 2345). Deskripsi tool dan prompt tidak lagi mewajibkan
`missing_information`.

## 25. Pengukuran sesudah bagian 21-24: asap #1402 (12 Des 2026)

Model sama dengan run sebelumnya (9Router/free-use, deepseek-v4.1-flash), katalog nyala, akun `tester01`.

| Run | Akurasi | Panggilan AI/pertanyaan | Token/pertanyaan | Detik/pertanyaan |
|---|---|---|---|---|
| #1339 | 10/15 | - | - | - |
| #1365 | 11/15 | - | - | - |
| #1373 | 13/15 | 1,79 | 61 ribu | 17,5 |
| #1402 | 15/15 | 1,2 | 35 ribu | 11,6 |

Laporan `scripts/laporan_kegagalan.py --sejak-id 20503` (17 permintaan, semuanya eval): jalur istilah 13, lanjutan
2, biasa 2, tidak ada yang gagal. Kelima kelas yang masih LAYAK sesudah #1373 tidak muncul lagi: klarifikasi
(bagian 24), filter dimensi dan perbandingan setiap tahun (skema sempit, bagian 23), serta urut/batas tanpa dimensi
dan tipe argumen `temukan_anomali` yang ikut tertutup tanpa diubah (ikutan isian lintas dataset). Yang tercatat
hanya dua pintu keluar `di_luar_cakupan` yang sah (WO dibatalkan, daftar 5 faktur terbesar), lalu dijawab lewat
`run_sql`. Laporan 7 hari tidak menunjukkan kelas LAYAK.

Kelas retur `untt_penjualan` (lanjutan kasus 45) sudah tertutup sebelum run ini oleh lanjutan yang mewarisi dataset
(bagian 22): di #1373 kasus itu lewat jalur lanjutan tanpa tolakan. Laporan sempat menandainya LAYAK karena batas
"lama" dihitung dari dua run terakhir; batasnya kini run eval terakhir.

Satu run bukan bukti stabil. Asap berikutnya hanya saat ganti model atau sebelum rilis; di antaranya, ukur dengan
laporan kegagalan atas trafik nyata (`--tanpa-eval`).

Trafik nyata (`--tanpa-eval`, 12 Des 2026): 7 hari hanya 3 permintaan akun `admin`, semuanya jalur biasa, tanpa
gagal atau tolakan; 30 hari 94 permintaan, 4 gagal, rata-rata 4,2 panggilan AI, semuanya sebelum jalur katalog ada.
Tidak ada kelas LAYAK; empat kelas yang tercatat berstatus lama (terakhir sekitar #14919). Jadi efek jalur katalog
saat ini hanya terukur lewat eval; laporan trafik nyata baru berguna setelah ada pemakai sungguhan.

Pembacaan pertama sempat salah: `--tanpa-eval` menyaring sebelum audit akun penguji tanpa `case_id` (giliran awal
kasus lanjutan, pengecekan ulang) ditandai eval, sehingga 117 dari 120 permintaan 7 hari milik `tester01` terhitung
nyata dan batas kelas lama hilang. Penyaringan kini di `kelas_kegagalan.laporan(..., hanya_nyata=True)` sesudah
penandaan, dengan batas lama dari seluruh audit.

## 26. Set penuh 3 putaran dan pengalih yang membuang kolom rasio (12 Des 2026)

Set penuh 59 kasus, `--ulang 3` (run #1403, #1404, #1405), model sama dengan bagian 25: lulus 58, 58, 57 (rata-rata
98%; set penuh terakhir sebelumnya #1165, 10 Des: 49/59). Rata-rata 9 detik dan 1,2 panggilan AI per pertanyaan,
sekitar 35-40 ribu token. Kategori klarifikasi, lanjutan, batal, kosong, perbandingan, ranking, tren, master 100% di
ketiga putaran. Goyah: kasus 20 (daftar 5 WO terbaru, 2/3), hanya dicatat. Selalu gagal: kasus 75 (rata-rata harga
jual per unit 2025).

Kasus 75 bukan keacakan model. Model menulis `SUM(hjakhir) / NULLIF(COUNT(nomor), 0)` dengan syarat wajib lengkap;
`wajib_lewat_tanya` menolaknya karena `_bisa_disusun` hanya memeriksa WHERE dan GROUP BY, tidak memeriksa kolom
SELECT. Model lalu memanggil tanya_katalog, yang hanya bisa menyusun omzet dan jumlah unit, sehingga kolom rata-rata
hilang dari jawaban di ketiga putaran. Kelas: pengalih memaksa jalur katalog untuk agregat yang tidak bisa ditulis
penyusun (rasio antar-metrik, AVG, MAX). Ditutup: `_bisa_disusun` mensyaratkan tiap kolom agregat sama dengan satu
metrik katalog utuh (`_bentuk_metrik`, dipakai bersama `isian_dari_sql`); bentuk lain tetap boleh lewat `run_sql`
dengan gerbang tabel sumber dan gerbang makna seperti biasa. Tes lama yang mengharapkan AVG ditolak ikut diubah karena
mengunci perilaku yang salah. Belum diukur hidup.

## 27. Set penuh sesudah perbaikan kasus 75, dan laporan kegagalan yang menghitung jawaban benar (12 Des 2026)

Kasus 75 diukur hidup sendiri lebih dulu (run #1413, sesudah backend dimulai ulang dengan kode bagian 26): lulus, satu
panggilan AI, tanpa tolakan; SQL memuat `SUM(hjakhir) / NULLIF(COUNT(nomor), 0)` dengan syarat batal dan retur
(audit #20759).

Set penuh 59 kasus, `--ulang 3` (run #1414, #1415, #1416), model sama dengan bagian 26: lulus 58, 59, 59 (rata-rata
99%; bagian 26: 58, 58, 57). Kasus 75 lulus di ketiga putaran. 11 dari 12 kategori 100% di ketiga putaran; daftar
67-100%. Rata-rata 9-10 detik dan 1,2 panggilan AI per pertanyaan, 36-39 ribu token, tidak naik dibanding bagian 26.
Goyah: kasus 20 (daftar 5 WO terbaru), 2/3 seperti bagian 26. Di dua kegagalannya (audit #20692 run #1405, #20771 run
#1414) model menulis `srvt_wo` sebagai sumber metrik di request_interpretation sehingga run_sql menolaknya; SQL
akhirnya benar, tetapi eval menilai pelanggaran. Tidak gagal di run #1416; hanya dicatat.

Laporan kegagalan sesudah set penuh menandai lima kelas LAYAK, padahal kasusnya lulus. Sebabnya ada di laporan:
setiap tolakan dihitung sebagai kegagalan, termasuk pintu keluar `di_luar_cakupan` yang sah, yang lalu dijawab benar
lewat run_sql dengan satu panggilan AI tambahan. Laporan seperti itu mendorong penambalan jalur katalog. Diperbaiki
(`kelas_kegagalan.py`, tanpa menyentuh jalur chat):

- run dan permintaan nyata dihitung hanya dari permintaan yang berakhir gagal (status audit bukan success, atau kasus
  eval tidak lulus menurut `eval_runs.detail`); yang ditolak lalu dijawab benar dicatat sebagai `berakhir_benar`;
- status lama diukur dari kegagalan terakhir, bukan kemunculan terakhir: kelas kasus 20 muncul lagi di run #1416
  tetapi berakhir benar, sehingga dengan aturan lama tetap LAYAK walau kegagalannya sudah berhenti.

Sesudahnya (`--hari 1`): tidak ada kelas LAYAK; tiga kelas pintu keluar berstatus catat (semua berakhir benar); kelas
kasus 20 lama (23 kemunculan, 21 berakhir benar). Trafik nyata 30 hari: tidak ada LAYAK.

Uji beban antrean (tanpa model, agen tiruan 10 detik, `VANNA_SEMAPHORE` 5, tenggat 300 detik, satu proses): sampai 100
chat serentak semuanya dijawab (median tunggu 118 detik); kehabisan waktu mulai di sekitar 140 serentak (10 dari
140). Chat keenam dan seterusnya menunggu giliran, tidak gagal. Batas laju provider, database tenant, dan laporan
multi-tab (tiga giliran per permintaan) tidak ikut terukur.

## 28. Arah: model yang memahami pertanyaan, aplikasi yang menjaga; tahap 1 (12 Des 2026)

Pemicu: pertanyaan pengguna yang tidak ada di golden set, "Berapa unit entry WO servis dan mekanik aktif bulan
ini?" (audit #21024, #21079, #21096). Kegagalan 1,6 detik di #21024/#21079 adalah server yang berjalan sejak sebelum
refaktor (ImportError di impor lazy; hilang sesudah server dimulai ulang). #21096 berstatus berhasil tetapi salah:
`COUNT(nomor) FROM untt_penjualan` tanpa filter tanggal.

Yang terukur:

- Model paham "bulan ini" bila tidak diganggu: "Berapa jumlah WO servis bulan ini?" (jalur tunggal) menghasilkan
  `tanggal >= '2026-12-01' AND tanggal < '2027-01-01'`.
- Pemecah kata kunci memotong kalimat di "dan", sehingga keterangan bersama hilang: "penjualan unit dan WO servis
  bulan ini" menjadi tab "penjualan unit dan ; seluruh periode". Tambahan "; seluruh periode" berasal dari aplikasi
  (tidak ada tahun yang dikenali regex), dan ikut dibaca gerbang makna sehingga filter tanggal yang benar akan ditolak.
- Jalur pemecah tidak diukur eval: 0 dari 74 kasus aktif lewat sana; di audit 60 hari 22 pertanyaan unik, dan pada
  akun bernama 10 dari 31 permintaan gagal.
- Mematikan pemecah saja tidak aman (5 pertanyaan audit, model hidup): 3 membaik, 1 benar tetapi dirinci per bulan
  tanpa diminta, 1 salah diam-diam ("kontribusi omzet penjualan unit, servis, dan suku cadang" hanya dijawab
  penjualan). Sebabnya dua aturan aplikasi lain: gerbang memaksa rincian bulanan yang tidak diminta
  (`requested_annual_monthly_contract`, cabang implisit; kena 9 dari 709 pertanyaan unik audit), dan jawaban
  deterministik menutup giliran sesudah satu query lolos sehingga model tidak sempat mengerjakan bagian lain.
- Lapisan penafsir bahasa di aplikasi: 535 pola regex di 20 modul (sekitar 14.700 dari 48.000 baris `app/`).

Arah yang disetujui pengguna: pemahaman bahasa dipindah ke model; aplikasi tetap memegang verifier keamanan,
katalog (definisi angka resmi), dan pilihan tertutup di skema tool. Tiga tahap:

1. Aplikasi berhenti menimpa kata-kata pengguna: tebakan regex yang kosong tidak menjadi perintah.
2. Model menyatakan pemahamannya secara terstruktur (dataset, metrik, periode, dimensi, dan beberapa bagian
   sekaligus dalam satu panggilan `tanya_katalog`); gerbang memeriksa SQL terhadap pernyataan itu, dan pernyataan
   itu ditampilkan ke pengguna. Sesudah ada, pemecah kata kunci dan penutupan giliran dini dilepas.
3. Modul regex penafsir dihapus begitu perannya hilang; batas ratchet diturunkan.

Tahap 1 yang sudah dikerjakan (`vanna_fanout_domain.py`, tes `test_fanout_tidak_menimpa.py`):

- "seluruh periode" (di pertanyaan bentuk tab dan judul tab) hanya dinyatakan bila pengguna menyebutnya. Periode
  yang tidak dikenali dibiarkan; pertanyaan asli tetap sampai utuh ke model.
- Pertanyaan dipecah hanya bila kontrak permintaan juga mengenali dua domain atau lebih. Aturan ini sementara
  (masih dua pembaca kata kunci yang harus sepakat) dan hilang bersama pemecah di tahap 2.

Ukuran tanpa model, 719 pertanyaan (audit 60 hari dan kasus eval): 3 berhenti dipecah ("unit entry WO servis dan
mekanik aktif", "5 salesman dengan omzet tertinggi", "stok parts dan jumlah unit terjual"), 4 tetap dipecah tanpa
klaim "seluruh periode", sisanya identik. Payload model enam pertanyaan acuan identik; korpus gerbang: keputusan
berubah 0. Model hidup: "penjualan unit
dan WO servis bulan ini" kini memfilter Desember 2026 di kedua tab, satu panggilan AI per tab.

Yang belum tertutup (tahap 2):

- Pertanyaan beberapa bagian yang tidak dipecah bisa terjawab sebagian tanpa tanda: "stok parts dan jumlah unit
  terjual tahun 2023" menjalankan dua query yang benar tetapi hanya stok yang ditampilkan; "mekanik aktif" (belum ada
  definisinya di katalog) dilewati diam-diam.
- Tab khusus rincian bulanan tanpa tahun (`service_20k_monthly`, `sales_monthly`) masih memerintahkan "seluruh
  periode yang tersedia".
- Default laporan bulanan implisit di gerbang makna belum diubah: mengubahnya mengganti perilaku "laporan ... tahun
  X" dan sekitar 40 pemeriksaan tes, jadi menunggu keputusan pengguna.
- Golden set disetel bersama lapisan regex; perlu set uji dari pertanyaan yang tidak pernah dipakai menyetel.

## 29. Tahap 2: model menyatakan bagian-bagian pertanyaan, aplikasi menjaga kelengkapannya (14 Des 2026)

Kelas yang ditangani (uji hidup 12 Des, bagian 28): pertanyaan beberapa bagian terjawab sebagian tanpa tanda. Dua
sebabnya ada di aplikasi, bukan di model: giliran ditutup sesudah satu query lolos, dan `agent_results._eligible`
menyembunyikan hasil yang sah bila ada percobaan gagal sesudahnya, walaupun percobaan itu untuk bagian lain.

Mekanisme (`services/bagian_jawaban.py`; tes tanpa model `tests/test_bagian_jawaban.py`):

- Kedua alat data (`run_sql`, `tanya_katalog`) punya dua bidang opsional: `rencana_bagian` (judul pendek semua
  bagian, paling banyak 6) dan `bagian` (nomor 1-6 yang dijawab panggilan itu). Aplikasi tidak membaca kalimat
  pengguna untuk menentukan bagian; tanpa rencana tidak ada yang berubah.
- Selama rencana belum lengkap, jawaban deterministik tidak menutup giliran (`jalan_pintas_ditahan`).
- Rencana lengkap: hasil tiap bagian dipilih berurutan sebagai blok (jalur `block_ids` yang sudah ada sampai ke
  layar), judul dari rencana, tanpa panggilan model untuk memilih hasil.
- Di akhir giliran, bagian yang terjawab tetap tampil dan sisanya ditandai di ringkasan ("Belum terjawab: ...").
- Percobaan gagal hanya menyembunyikan hasil dari bagian yang sama.
- Rencana tidak menimpa keputusan model dan tidak menebak: pilihan eksplisit model (`respond_to_conversation`)
  berlaku; bila rencana belum lengkap dan ada hasil jawaban tanpa nomor bagian (rencana dinyatakan terlambat),
  hasil itu tidak dicocokkan ke bagian mana pun dan perilaku lama berlaku.

Ukuran tanpa model: 4.514 tes lulus; korpus gerbang berubah 0; payload model bertambah sekitar 800 byte (1%) dari
dua bidang skema.

Model hidup (9Router/free-use, deepseek-v4.1-flash; tulis ke core DB dibatalkan):

| Pertanyaan | Sebelum (12 Des) | Sesudah |
| --- | --- | --- |
| Berapa stok parts dan jumlah unit terjual tahun 2023? | 3 panggilan AI, 110 ribu token, hanya stok tampil | 1 panggilan, 36 ribu token, dua blok |
| Berapa unit entry WO servis dan mekanik aktif bulan ini? | mekanik dilewati diam-diam | dua blok: WO Desember 2026 dan mekanik aktif dari `srvm_mechanic`; 3 panggilan, 114 ribu token |
| Kontribusi omzet penjualan unit, servis, dan suku cadang (pemecah dimatikan) | hanya penjualan, tanpa tanda | tiga blok; 4 panggilan, 210 ribu token, 119 detik |

Asap #1544: 15/15; panggilan AI 1,27 -> 1,13 dan token 42 -> 33 ribu per pertanyaan dibanding #1501. Rata-rata 45,8
detik (naik dari 13,3): 92% waktunya di panggilan model, satu panggilan sampai 163 detik, dengan jumlah panggilan dan
token per kasus yang sama; harness menandai kesehatan run "diragukan" karena provider.

Temuan dari uji hidup:

- Percobaan pertama pertanyaan WO/mekanik (sebelum perbaikan aturan pilihan): model menyatakan rencana baru di
  panggilan ketiga lalu memilih tiga hasil sendiri; pilihan rencana menimpanya dan menandai bagian pertama "belum
  terjawab" padahal ada hasilnya. Dari sini aturan "tidak menimpa, tidak menebak" di atas, dengan tesnya.
- Di kasus tiga bagian, 5 dari 6 tolakan adalah "SQL harus mengembalikan dimensi bulan yang diminta", padahal
  pengguna tidak meminta rincian bulanan; query pendukung `COUNT` pun ditolak aturan yang sama. Hasil akhirnya tiga
  tabel 135-138 baris per bulan, bukan perbandingan ringkas. Ini default laporan bulanan implisit di gerbang makna
  (bagian 28); pemicunya pola kata di `requested_annual_monthly_contract`, bukan permintaan pengguna.
- Satu run (tidak terulang, hanya dicatat): model memanggil `tanya_katalog` bersama satu alat lain dalam satu
  respons tanpa menyatakan rencana; giliran ditutup di hasil pertama dan bagian kedua tidak dikerjakan. Tanpa
  pernyataan rencana aplikasi tidak tahu ada bagian lain.

Yang belum:

- Pemecah kata kunci (`_fanout_multi_domain_vanna`, sekitar 2.500 baris bersama `fanout_engine`) masih dipakai untuk
  19 pertanyaan di audit 60 hari. Melepasnya perlu ukuran hidup pada pertanyaan-pertanyaan itu dan keputusan atas
  default bulanan implisit lebih dulu, karena tanpa pemecah aturan itulah yang paling sering menolak.
- Tab khusus pemecah (servis berkala 20.000 KM dan sejenisnya) membawa definisi bisnis di kode; definisi itu
  semestinya pindah ke katalog sebelum pemecah dilepas.

## 30. Rincian bulanan tidak lagi dipaksa; giliran tidak ditutup sebelum model membaca KB (14 Des 2026)

Keputusan pengguna (14 Des 2026): gerbang makna berhenti memaksa rincian per bulan saat pengguna tidak memintanya.

Yang dihapus:

- Default "laporan dirinci per bulan" di `requested_annual_monthly_contract`: pola kata `_REPORT_CUE`,
  `_DISPLAY_REPORT_CUE`, `_BREAKDOWN_CUE`, `_FOLLOWUP_HOW` dan cabang `annual_monthly`. Fungsi itu kini hanya
  mengembalikan `("monthly", tahun)` bila pengguna menyebut bulan ("per bulan", "bulanan", "tiap bulan", "dari
  bulan ke bulan") atau dimensi bulan ada di permintaan.
- Saklar `allow_implicit_report_monthly` di `validate_vanna_result_shape`, `append_result_shape_instruction`,
  `periksa_makna_sql`, `jalankan_satu`, dan `_izinkan_bulanan_implisit` di `vanna_prompt`. Saklar itu ada hanya untuk
  mematikan default tadi pada pertanyaan lanjutan dan fanout.
- Arahan prompt "No output grain was specified... Use a monthly trend as the default".

Yang tetap: bulan yang diminta pengguna tetap wajib (total untuk "penjualan per bulan 2024" ditolak), dan ringkasan
deterministik `jawaban_rincian_bulanan` tetap dipakai, kini hanya untuk rincian bulanan yang diminta.

Penahan giliran (ditemukan saat uji hidup perubahan di atas): tanpa tolakan bulanan, pertanyaan tiga bagian selesai
di satu panggilan model dengan satu bagian saja, karena model memanggil `tanya_katalog` dan `kb_domain_rules` dalam
satu respons dan jalan pintas menutup giliran di hasil pertama. Kelas ini sudah tercatat di bagian 29 (satu run,
pertanyaan lain) dan terulang dua run hari ini. Aturannya: bila alat KB dipanggil dan keluarannya belum dibaca
model, jalan pintas ditahan (`_keluaran_belum_dilihat` di `jalan_pintas_ditahan`). Hanya alat KB; alat yang
jawabannya sudah jadi (`explain_previous_result`, `diagnose_previous_result`, `respond_to_conversation`) tidak
menahan.

Ukuran gratis:

- Tes: 4.528 lulus, 16 dilewati. 20 tes baru (`test_bulanan_tidak_dipaksa.py` 18, `test_bagian_jawaban.py` 2); tes
  kebijakan lama di `test_result_shape_guard.py`, `test_lanjutan_grain.py`, `test_gerbang_penolakan_palsu.py`,
  `test_vanna_demo_config.py`, `test_vanna_sdk_fanout.py` disesuaikan, tidak dihapus. 15 rekaman pipeline kehilangan
  argumen `allow_implicit_report_monthly` (isi lain tidak berubah).
- Ratchet turun: `result_shape_guard.py` 2781 -> 2712 baris dan 81 -> 72 regex; `vanna_agen.py` 2012 -> 2009;
  `vanna_engine.py` 1891 -> 1885.
- Korpus gerbang: keputusan berlabel tidak berubah (benar lolos 1388, penolakan palsu 24, salah ditolak 93, salah
  lolos 200). Tanpa label: 14 SQL yang dulu ditolak kini lolos (audit #17926 x3, #12242, #12066/#12059/#11976/#11930,
  #11810/#11806/#11746/#11705/#11700/#11685); semuanya ditolak hanya karena tidak dirinci per bulan.
- Rencana pemecah atas 710 pertanyaan audit: sama dengan sesudah tahap 1.
- Audit 14 hari: dari 1.786 permintaan yang selesai dengan satu panggilan model, 0 yang responsnya memuat alat KB
  bersama alat data. Jadi penahan giliran tidak menambah panggilan pada trafik yang sudah ada.

Uji hidup (9Router/free-use, deepseek-v4.1-flash), "Bandingkan performa kontribusi omzet antara penjualan unit,
servis, dan suku cadang", pemecah dimatikan:

| | tolakan gerbang | status | blok | panggilan model | token | durasi |
|---|---|---|---|---|---|---|
| sebelum (bagian 29) | 6 (5 bulanan) | PARTIAL | 3, 135-138 baris per bulan | 4 | 210.300 | 119 s |
| bulanan dihapus, tanpa penahan | 0 | OK | 1 dari 3 bagian | 1 | 62.639 | 34 s |
| bulanan dihapus, dengan penahan | 0 | OK | 3, 13 baris per tahun | 5 | 283.021 | 80,5 s |

Yang belum dan yang perlu diketahui:

- Asap 15 kasus belum dijalankan sesudah perubahan gerbang ini (menunggu izin, aturan hemat token).
- Pada run terakhir model mengulang panggilan `tanya_katalog` yang sama tiga kali sebelum membuka `run_sql`
  (283 ribu token). Satu run, hanya dicatat. Dugaan: di jalur katalog sempit model tidak langsung tahu bahwa bagian
  lain harus dibuka lewat `di_luar_cakupan`.
- "Servis" dan "suku cadang" di pertanyaan itu tidak punya definisi katalog; model memakai `srvt_faktur.grandtotal`
  dan `srvt_fakturdetail.subtotal` dengan `jenis = 1`. Angkanya tafsiran model, belum dicocokkan dengan definisi
  bisnis.
- Pemecah kata kunci dan tab khususnya (bagian 29) belum disentuh.
