# Struktur ulang `audit_logs` (Fase B)

Tanggal: 15 Des 2026. Status: selesai (16 Des 2026). Lanjutan dari
`2026-12-14-log-terpisah-design.md` (empat tab Log) dan migrasi 055/056.

Status: B1, B2, dan B3 selesai. Migrasi 057 (kepala dan tindakan admin), 059 (tabel anak), dan 061 (rapatkan, nomor
060 dipakai cabang lain) terpasang di core dev; backfill dijalankan pemilik; keempat tab Log dan dashboard membaca kolom
nyata dan tabel anak. Kolom turunan 055/056 sudah dibuang. Rujukan "migrasi 060/B3" di bawah berarti 061.

## 1. Maksud

`audit_logs` sekarang 13 kolom dengan isi sebenarnya di satu kolom JSON (`ai_json_filter`). Setiap kebutuhan baru
(filter Sumber, jumlah baris tab) harus ditambal dengan kolom turunan atau membuka JSON seluruh baris. Fase B memberi
tabel ini bentuk yang benar: kolom nyata untuk apa yang difilter dan diurutkan, tabel anak untuk panggilan LLM dan
percobaan SQL, dan tempat sendiri untuk data khusus tindakan admin. Kolom turunan 055/056 hilang karena tidak
diperlukan lagi.

Bukan soal kecepatan dasar: setelah 055/056 tampilan bawaan sudah cepat. Yang tersisa dan dibereskan di sini:

- filter hasil/gerbang/fase/provider/teks dan urutan durasi di tab LLM dan SQL masih membuka JSON seluruh log
  (1-3 detik di periode Semua);
- kategori log adalah tambalan: disimpan di JSON, diubah setelah log dibuat (`eval_runner.py` menandai log uji
  lewat `UPDATE ... ai_json_filter || {...}`), lalu ditiru kolom turunan;
- log fan-out (`tab_sql_attempts`, `tab_stage_timing`) tidak punya baris di tab LLM dan hanya satu baris sintetis
  di tab SQL (keputusan pemilik yang tertunda sejak rancangan log terpisah).

## 2. Tujuan, bukan tujuan, anti-tujuan

Tujuan

1. Semua kombinasi filter/urutan di empat tab Log memakai indeks, tanpa membuka JSON log lain.
2. Satu sumber kebenaran per fakta: kategori, kelas, provider, model, hasil sebagai kolom yang ditulis aplikasi;
   panggilan LLM dan percobaan SQL sebagai baris.
3. ID log tidak berubah. Tautan `#id`, kunci tab (`log:indeks`), dan `admin_error_incidents.last_audit_id` tetap valid.
4. Setiap tahap (B1, B2, B3) selesai, teruji, dan bisa berhenti di situ.
5. Hasil kueri tab dan dashboard identik dengan sebelumnya, dibuktikan dengan perbandingan pada data nyata.

Bukan tujuan

- Mengganti nama `ai_json_filter` atau memecah `tenants` (Fase C).
- Retensi, arsip, atau partisi `audit_logs`.
- Membersihkan log admin hasil uji di database lokal (sekitar 8.900 baris, banyak berulang).
- Mengubah isi log yang sudah ada selain mengisi kolom/tabel baru dari JSON-nya.
- Menyentuh data tenant (semuanya core DB).

Anti-tujuan (dianggap gagal walau lulus tes)

- Satu ID log berubah atau hilang.
- Angka dashboard (total, sukses, admin, latensi) berbeda dari sebelumnya untuk data yang sama.
- Dua sumber kebenaran yang bisa berbeda tanpa ada yang mendeteksi.

## 3. Keadaan sekarang (diukur di core DB lokal, 20.347 log)

- Satu pintu tulis: `tulis_audit` (`services/chat_pipeline.py`), dipanggil dari 22 tempat; satu `UPDATE` pasca-tulis
  di `eval_runner.py`.
- JSON rata-rata 4,5 KB (log pengguna) dan 13,8 KB (log uji). Terbesar: `stage_timing` 94 MB, `sql_attempts` 22 MB,
  `request_context` 14 MB, `kb_ids` 12 MB dari sekitar 150 MB.
- Isi per kelas: admin 8.948, data_query 5.789, golden_set_eval 4.190, sisanya 25 kategori kecil.
- 9.809 elemen `sql_attempts` (kunci seragam: `sql`, `final_sql`, `ok`, `gate`, `reason`, `meta`, `failure`,
  `explain`, `duplicate_rejection`, ...) dan 15.758 elemen `llm_call_trace` (`index`, `duration_ms`, `phase`,
  `outcome`, `provider_model`, `finish_reason`, ...); token ada di larik sejajar `llm_per_call_usage` yang bisa
  tidak selaras panjangnya.
- Pembaca: empat tab Log (`audit_log_data`, `audit_log_turunan`, `audit_log_admin`, `audit_kelas`), dashboard
  (`admin_dashboard`, `dashboard_banding`, memakai `category = 'admin'` dan `RESULT_STATE_SQL`), `export_snapshot`,
  `vanna_audit` (klasifikasi ulang dari `sql_attempts`), `eval_runner`, `admin_error_incidents.last_audit_id`
  (FK, `ON DELETE SET NULL`; 4 dari 28 insiden berasal dari log admin), empat skrip (`korpus_gerbang`,
  `laporan_kegagalan`, `putar_ulang_audit`, `smoke_chat`), dan 38 berkas tes yang menyebut tabel ini.

## 4. Pendekatan yang dipertimbangkan

- **A. Penuh, bertahap (dipilih pemilik, 15 Des 2026).** Kolom kepala nyata, tabel anak LLM/SQL, detail admin
  terpisah, kolom turunan 055/056 dibuang. Tiga tahap.
- B. Kolom kepala dan detail admin saja; JSON tetap. Lebih kecil, tetapi filter isi elemen tetap membuka JSON.
- C. Berhenti di 055/056. Tidak ada perubahan struktur.

Dua keputusan bentuk yang saya ambil (keputusan saya, bisa dikoreksi):

1. **Satu tabel kepala untuk semua peristiwa.** Log admin tidak pindah ke tabel lain dengan ID baru. `audit_logs`
   tetap induk semua peristiwa (ID, waktu, cabang, status, kelas, kategori); data khusus admin masuk tabel 1:1
   `audit_tindakan_admin`. Alasannya: ID stabil, FK insiden tetap, dashboard tetap membaca satu tabel.
   Alternatif (tabel admin terpisah dengan ID sendiri) memaksa FK polimorfik dan mengubah semua tautan.
2. **Kolom nyata, bukan kolom turunan dari JSON.** Kolom kepala ditulis aplikasi dan menjadi sumber kebenaran;
   JSON hanya menyimpan sisanya. Kolom turunan membuat JSON tetap sumber kebenaran, yaitu masalah yang diperbaiki.

## 5. Rancangan

### 5.1 `audit_logs` (kepala)

Kolom baru, semua ditulis `tulis_audit`:

| Kolom | Tipe | Arti |
|---|---|---|
| `kategori` | text | pengganti `kategori_log`: `category` -> `mode` -> `'data_query'` |
| `kelas` | text, CHECK in (`pengguna`,`uji`,`admin`) | dihitung di Python dari `kategori` lewat `audit_kelas` (satu-satunya aturan) |
| `provider`, `model` | text NULL | dari JSON `provider`, `model` |
| `jalur_jawaban` | text NULL | dari JSON `jalur_jawaban` |
| `hasil` | text, CHECK in (`success`,`partial`,`error`,`rejected`,`other`) | pengganti `RESULT_STATE_SQL`; dihitung di Python oleh `audit_reporting.audit_result_status` |

`kategori`, `kelas`, `hasil` baru menjadi NOT NULL di migrasi penutup (5.6); sampai itu kolomnya NULL supaya kode
lama yang belum mengisinya tetap bisa menulis.

Indeks: `(kelas, created_at DESC)`, `(kategori, created_at DESC)`, `(provider)` parsial. Kolom lama (`ai_json_filter`,
`prompt_text`, `generated_sql`, ...) tidak berubah. `eval_runner` memanggil satu fungsi `tandai_log_uji(audit_id, ...)`
yang mengubah `kategori`, `kelas`, dan JSON `category` bersama-sama (JSON tetap disinkronkan karena pembaca lama
masih membacanya sampai kode baru digabung). `eval_runner` adalah satu-satunya `UPDATE` ke `audit_logs` di `app/`
dan `scripts/`, jadi tidak ada jalur lain yang mengubah kelas.

### 5.2 `audit_tindakan_admin` (1:1, hanya log kelas admin)

`audit_id` PK dan FK ke `audit_logs(id)` ON DELETE CASCADE, `aksi` text NOT NULL, `objek` text NULL. Indeks pada
`aksi`. `objek` menggantikan penguraian `[aksi] objek` dari `prompt_text` (`objek_dari`). `prompt_text` tetap ditulis.
`aksi` = `ai_json_filter.aksi` bila ada dan tidak kosong, selain itu `kategori` (aturan yang dipakai tab sekarang;
berlaku untuk backfill dan penulisan baru, karena kategori admin seperti `company_admin_assignment` tidak membawa `aksi`).

### 5.3 `audit_llm_panggilan` dan `audit_sql_percobaan` (anak, 1:N)

Satu baris per elemen objek di `stage_timing.llm_call_trace[]` / `sql_attempts[]`, plus baris tunggal dari
`generated_sql` bila tidak ada `sql_attempts` (aturan yang sama dengan kueri tab sekarang).

Kunci: `(audit_id, tab, indeks)`, `audit_id` FK ON DELETE CASCADE. Kolom bersama: `tab` text NOT NULL DEFAULT `''`
(`''` untuk larik tingkat log; label tab untuk fan-out), `indeks` int (posisi di larik; untuk fan-out posisi di
dalam larik tab itu, jadi urutan per tab), `elemen` jsonb NOT NULL (elemen utuh, untuk tampilan detail).

Kunci baris di API: untuk `tab = ''` tetap `log_id:indeks` (kompatibel dengan tab sekarang dan frontend); untuk baris
fan-out `log_id:tab:indeks` dengan `tab` di-URL-encode (pembangun memilih penyandian, asal tidak bertabrakan dan
bolak-balik). Log yang punya `sql_attempts` tingkat log sekaligus `tab_sql_attempts` menghasilkan keduanya: baris
`tab = ''` dan baris per tab. `tab_stage_timing[tab].llm_call_trace` diperlakukan sama untuk tabel LLM.

- `audit_llm_panggilan`: `fase`, `hasil`, `provider_model`, `durasi_ms` (numeric NULL), `token_prompt`,
  `token_completion`, `token_cached`, `token_total` (bigint NULL; hanya terisi bila `llm_per_call_usage` selaras,
  aturan yang sama dengan sekarang). Indeks: `(fase)`, `(hasil)`, `(durasi_ms)`, trigram opsional pada `provider_model`.
- `audit_sql_percobaan`: `sql`, `final_sql`, `gate`, `hasil` (`lolos|ditolak_gerbang|gagal_eksekusi`), `alasan`,
  `meta` bool, `duplikat` bool, `tunggal` bool. `hasil` baris biasa diturunkan dari elemen (aturan
  `HASIL_ATTEMPT_SQL` sekarang); `hasil` baris tunggal (`tunggal = true`, dari `generated_sql`) diturunkan dari status
  log saat penulisan (aturan `HASIL_TUNGGAL_SQL`), lalu disimpan, jadi tidak perlu menggabung `audit_logs` untuk itu.
  Indeks: `(hasil)`, `(gate)`, trigram pada `sql` (`pg_trgm` tersedia di server).

Kolom waktu, cabang, pengguna, dan kelas tidak disalin; tab menggabungkan ke `audit_logs` lewat `audit_id`, dan
filter periode/cabang/kelas memakai indeks kepala.

### 5.4 Jalur tulis

`tulis_audit` tetap satu pintu. Ia mengisi kolom kepala, lalu menulis baris anak dari `ai_json_filter` dan, untuk
kelas admin, `audit_tindakan_admin`. Pengurai elemen (aturan "hanya objek", penyelarasan token, penurunan `hasil`,
aturan `aksi`) ada di satu modul yang dipakai juga oleh skrip backfill, supaya backfill dan penulisan baru tidak bisa
berbeda.

- **Transaksi.** INSERT kepala dan penulisan anak berjalan dalam satu transaksi; penulisan anak ada di savepoint.
  Bila anak gagal, savepoint dibatalkan, kepala tetap tersimpan, dan peringatan dicatat. Log kepala dan respons chat
  tidak pernah gagal karena baris anak.
- **Tanpa penanda.** Tidak ada kolom "perlu diisi ulang". Selama JSON masih menyimpan `sql_attempts` dan
  `llm_call_trace` (tetap begitu, lihat B3), log yang anaknya gagal ditulis terdeteksi dengan membandingkan JSON
  dengan tabel anak; skrip backfill yang sama mengisinya (idempoten).
- **ID kepala.** Semua jalur `tulis_audit` memakai `INSERT ... RETURNING id`. Pembacaan ulang
  `ORDER BY id DESC LIMIT 1` (jalur sukses sekarang) dihapus karena bisa mengambil log lain saat ada permintaan
  bersamaan. Kolam tiruan di tes yang tidak mendukung `RETURNING` mempertahankan jalur `execute` lama dan melewati
  penulisan anak; tes tidak dihapus, hanya disesuaikan.

### 5.5 Jalur baca

| Pembaca | Perubahan |
|---|---|
| tab Aktivitas (`audit_log_data`) | filter/urut kategori, provider, kelas dari kolom kepala; daftar opsi provider/kategori dari `SELECT DISTINCT` kolom nyata (tanpa membuka JSON) |
| tab LLM / SQL (`audit_log_turunan`) | kueri biasa atas tabel anak + `audit_logs`; seluruh jalur cepat/penuh dan CTE `kandidat` hilang |
| tab Tindakan Admin (`audit_log_admin`) | `audit_logs` LEFT JOIN `audit_tindakan_admin` (log admin yang baris detailnya gagal tertulis tidak tersembunyi); `aksi = COALESCE(ta.aksi, kategori)`; `objek` kembali ke teks hasil urai `prompt_text` bila NULL |
| dashboard (`admin_dashboard`, `dashboard_banding`) | `is_admin` = `kategori = 'admin'` (hanya kategori `admin`, sama seperti sebelumnya), `result_state` = `hasil`; angka tidak berubah |
| `vanna_audit` (klasifikasi ulang), 3 skrip | membaca `audit_sql_percobaan` bukan JSON (B3) |

Dashboard memakai `kategori = 'admin'`, bukan `kelas = 'admin'`: `kelas = 'admin'` juga menghitung 41 baris dari empat
kategori admin lain (`admin_error_incident`, `company_admin_assignment`, `platform_admin_registry`,
`role_scope_configuration`) dan mengubah angka dashboard. Tab Log memakai `kelas`. Akibatnya ada perbedaan lama yang
sudah ada sebelum B1 dan dibiarkan: "aksi admin" di dashboard hanya menghitung kategori `admin`, sedangkan tab Log
menghitung lima kategori admin. Ini temuan untuk pemilik, tidak diubah.

#### Perbedaan yang diterima (B1)

- Urut menurut provider: satu log nyata dengan provider `''` disimpan sebagai NULL, sehingga posisinya pada
  `sort_by=ai_provider` bisa berbeda.
- `kategori` untuk log dengan kategori NULL dan mode `admin` kini menghasilkan `admin` (tidak ada penulis yang
  mengeluarkannya).
- `aksi` yang bukan string (misalnya angka) kini kembali ke kategori, bukan ke teksnya.
- Di tab Tindakan Admin, `q` juga mencocokkan kategori log yang tidak punya `aksi`.

#### Perbedaan yang diterima (B2, tab LLM dan SQL)

- Elemen JSON `provider_model` (LLM) atau `sql` (SQL) yang bukan string dulu cocok dengan filter provider dan
  pencarian `q` lewat `->>` (teks); kini disimpan sebagai NULL (pengurai hanya menerima string) dan tidak lagi cocok.
- Durasi bulat yang tertulis `12.0` di JSON tampil `12` (kolom `durasi_ms` NUMERIC); nilainya sama, hanya bentuk
  angka JSON respons yang berbeda.
- Nilai token yang bukan bilangan bulat (mis. `1.5`) menjadi null (kolom bigint); bilangan bulat berbentuk float
  (`5.0`) tersimpan `5`.
- Log fan-out (berkunci `tab_*`) kini juga menampilkan baris `tab_*`-nya: kolom `tab` berisi label tab dan id baris
  `log:tab:indeks` (tab disandi persen); baris tingkat log (`tab = ''`) tetap identik dan beridentitas `log:indeks`.
  Total tab untuk periode yang memuat log fan-out bertambah sebesar baris itu.

### 5.6 Tahap dan urutan penerapan

Pola **perluas lalu rapatkan** (expand/contract). Tiap tahap menambah struktur yang kompatibel dengan kode lama:
kolom baru NULL, tabel baru tidak dibaca kode lama, tidak ada yang dibuang atau diwajibkan. Pembuangan dan NOT NULL
hanya ada di migrasi penutup, setelah semua kode baru berjalan dan data lengkap. Akibatnya kode lama dan baru bisa
hidup berdampingan, tidak perlu jendela pemeliharaan, dan tiap tahap bisa dibatalkan dengan rollback tanpa merusak
backend yang sedang berjalan (`uvicorn --reload` melayani `master`).

**Backfill = skrip Python, bukan migrasi.** `init_db.py` hanya menjalankan SQL biasa, sedangkan `kelas`, `hasil`, dan
pengurai elemen adalah aturan Python (5.4). Skrip `scripts/isi_audit_log.py` memakai modul pengurai yang sama dengan
`tulis_audit`, bekerja per kelompok log, idempoten (hanya baris yang belum terisi), boleh diulang, dan memakai
transaksi per kelompok. Pemilik menjalankannya setelah tiap migrasi perluasan; ia mencetak jumlah baris yang diisi dan
yang masih kosong. Migrasi penutup memuat penjaga (`RAISE EXCEPTION` bila masih ada baris kosong atau anak yang
hilang), jadi urutan yang salah gagal dengan pesan jelas dan tidak merusak data.

**B1: kolom kepala + detail admin.** Migrasi 057 (perluas): kolom kepala NULL, `audit_tindakan_admin`, indeks.
Skrip backfill mengisi kolom kepala dan `audit_tindakan_admin` dari JSON. Kode: `tulis_audit` mengisi kolom baru;
`eval_runner` memakai `tandai_log_uji`; tab Aktivitas dan Tindakan Admin, dashboard, dan opsi filter membaca kolom
nyata. `kategori_log` (055) tetap ada sampai B3.

**B2: tabel anak.** Migrasi 059 (perluas): kedua tabel anak dan indeksnya. Skrip backfill mengisi dari JSON lama,
termasuk fan-out. `tulis_audit` menulis baris anak; tab LLM dan SQL pindah membaca tabel anak. `jumlah_baris_*` (056)
tetap ada sampai B3.

**B3: penutup.** `vanna_audit` dan skrip (`korpus_gerbang`, `putar_ulang_audit`) membaca tabel anak. Migrasi 061
(rapatkan), setelah penjaga lolos: `kategori`/`kelas`/`hasil` NOT NULL dan CHECK, buang `kategori_log`,
`jumlah_baris_llm`, `jumlah_baris_sql`. JSON log tetap menyimpan `sql_attempts` dan `llm_call_trace` (tidak
dihapus; menghemat ruang adalah pekerjaan terpisah yang opsional, dan JSON itulah pembanding untuk mendeteksi baris
anak yang gagal ditulis).

Setiap migrasi: berpasangan dengan rollback, diuji naik-turun-naik (`scripts/uji_siklus_migrasi.py`), backup
terverifikasi sebelum diterapkan (`init_db.py`), dan kode tahap itu digabung ke `master` hanya setelah migrasinya
terpasang dan skrip backfill selesai (pola 055/056). Saya tidak menerapkan migrasi atau menjalankan backfill ke database
dev sendiri; pemilik yang menjalankannya.

### 5.7 Bukti kesetaraan

Per tahap, sebelum kode digabung: (a) nilai kolom/baris anak dibandingkan dengan ekspresi/kueri lama pada seluruh
log nyata dan pada kumpulan JSON ganjil (bukan larik, elemen bukan objek, kosong, tipe salah) yang disemai di
transaksi uji; (b) seluruh kombinasi sumber x arah x halaman x ukuran x periode dibandingkan antara kueri lama dan
baru (seperti 192 kombinasi pada 056); (c) angka dashboard lama dan baru dibandingkan pada periode yang sama.

Pengecualian yang diterima: baris fan-out baru di tab LLM dan SQL. Perbandingan (b) dijalankan dua kali: pada log
tanpa kunci `tab_*` harus identik; pada log fan-out, selisihnya harus persis baris `tab <> ''` (baris tingkat log
tetap identik). Dashboard tidak membaca tabel anak, jadi angkanya harus identik tanpa pengecualian. Total tab LLM/SQL
untuk periode yang memuat log fan-out akan lebih besar; itu perubahan yang disengaja.

## 6. Risiko

| Risiko | Penanganan |
|---|---|
| Bentuk JSON lama beragam; backfill salah baca | pengurai tunggal yang toleran, diuji dengan JSON ganjil; hasil backfill dibandingkan dengan kueri lama sebelum migrasi penutup |
| Penulisan anak gagal diam-diam | savepoint + peringatan; deteksi lewat perbandingan JSON dengan tabel anak (skrip backfill/pemeriksa) |
| Kode lama menulis log saat migrasi sudah terpasang | kolom baru NULL; skrip backfill idempoten mengisi sisanya sebelum migrasi penutup; penjaga menolak penutupan bila ada yang kosong |
| 38 berkas tes menyematkan SQL lama | diubah per tahap; tidak ada tes yang dihapus; kontrak inventaris SQL dinamis diperbarui |
| Migrasi menulis ulang tabel 100 MB | migrasi perluasan hanya menambah kolom NULL (tanpa tulis ulang tabel); backfill berjalan per kelompok di luar migrasi |
| Dua sumber kebenaran selama B1-B2 | JSON tetap menyimpan semuanya sampai akhir; pemeriksa kesetaraan dijalankan di tes dan sebagai skrip |
| Pemilik harus menerapkan tiap migrasi dan menjalankan backfill | tahap kecil; tiap langkah punya perintah tunggal dan keluaran yang menyatakan selesai atau belum |

## 7. Diserahkan kepada pembangun

Nama indeks, urutan kolom, penyandian `tab` dalam kunci baris, pemecahan modul bila melewati batas ukuran, bentuk skrip pemeriksa kesetaraan,
dan susunan tes.
