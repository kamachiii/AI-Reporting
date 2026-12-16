# Log admin dipisah per jenis, saling tertaut

Tanggal: 2026-12-14. Status: dilaksanakan (lihat "Penyimpangan saat pelaksanaan" di bawah).
Catatan 16 Des 2026: kolom turunan 055/056 yang dibahas di sini sudah digantikan kolom kepala dan tabel anak
(`2026-12-15-audit-log-struktur-design.md`) dan dibuang oleh migrasi 061.

## Maksud

Pemilik meminta log tidak lagi menjadi satu daftar. Yang diminta: log aktivitas, log LLM, log SQL,
dan log lain yang diperlukan, dengan tautan dari satu log ke log yang berkaitan.

Alasan (pembacaan saya, belum dikonfirmasi pemilik): tiap jenis log dibaca dengan pertanyaan yang
berbeda, jadi tiap jenis perlu kolom dan filter sendiri, dan penelusuran masalah (pertanyaan -> panggilan
LLM -> percobaan SQL -> insiden) harus bisa diikuti lewat klik, bukan lewat membuka JSON.

## Keadaan sekarang (diperiksa di kode dan di aplikasi hidup)

- Satu tabel `audit_logs` (kolom `ai_json_filter` bertipe JSONB, `generated_sql`, `status`, `execution_time_ms`).
  Halaman "Log Aktivitas" (`AuditLogTab.jsx`, rute `GET /admin/audit-logs`) menampilkan semuanya.
- 29 kategori tercampur (`ai_json_filter->>'category'`). Dari 100 log terbaru: 69 `golden_set_eval`,
  15 pertanyaan pengguna, 13 tindakan admin, sisanya galat/pembatalan. Log nyata tenggelam oleh uji.
- Satu log pertanyaan sudah memuat bahan log SQL dan LLM:
  - `ai_json_filter.sql_attempts[]`: `sql`, `final_sql`, `gate`, `reason`, `ok`, `failure`, `explain`,
    `attempt_id`, `result_role`, `duplicate_rejection`.
  - `ai_json_filter.stage_timing.llm_call_trace[]`: `index`, `phase`, `outcome`, `duration_ms`,
    `finish_reason`, `output_tokens`, `reasoning_tokens`, `provider_model`, `tool_call_count`,
    `prompt_chars{system,messages,tools,...}`, `prior_rejection_gate`; dan `llm_per_call_usage[]`
    (`prompt_tokens`, `completion_tokens`, `cached_tokens`, `total_tokens`) berindeks sama.
  - `ai_json_filter.verifier_trace`: jumlah diperiksa/lolos/ditolak.
  - Isi prompt dan jawaban LLM TIDAK disimpan, hanya jumlah karakter dan token. Desain ini tidak mengubah itu.
- Tindakan admin ditulis `services/admin_audit.py` (`audit_admin`): `category='admin'`, `aksi`,
  `prompt_text='[aksi] target'`. Kategori admin lain: `company_admin_assignment`, `platform_admin_registry`,
  `role_scope_configuration`, `admin_error_incident`.
- `admin_error_incidents.last_audit_id` sudah menautkan insiden ke log (tab Error & Alert).
- Tabel `ai_usage_calls` (token dan biaya per panggilan) punya `request_id`, tetapi log tidak menyimpannya,
  jadi keduanya belum bisa ditautkan.
- Routing admin satu segmen (`/admin/:tabSlug`), daftar tab di `utils/tabAdmin.js`, dan
  `tests/tabSubjek.test.js` menolak dua menu bersubjek sama untuk tingkat admin yang sama.
- Endpoint audit-logs sudah memakai `require_platform_admin` (commit `a2a4e39`, `dfffddc`).

## Tujuan

1. Satu entri menu "Log" berisi tab: **Aktivitas**, **Panggilan LLM**, **Query SQL**, **Tindakan Admin**.
2. Setiap tab punya baris, kolom, filter, dan panel detail yang sesuai jenisnya.
3. Tautan dua arah antar-log (lihat Tautan). Tautan membawa filter lewat URL sehingga bisa dibagikan.
4. Uji eval tidak lagi menutupi trafik nyata di tab Aktivitas, tetapi tetap bisa dilihat lewat filter.
5. Tidak ada perubahan cara log ditulis dan tidak ada migrasi.

## Bukan tujuan

- Tidak menambah penulisan log baru. Log login/auth tidak ada datanya dan tidak termasuk.
- Tidak menautkan token/biaya `ai_usage_calls` ke panggilan LLM (butuh `request_id` di log: tahap berikutnya).
- Tidak menyimpan isi prompt atau jawaban LLM.
- Tidak mengubah retensi, ekspor, atau hak akses (tetap `require_platform_admin`).
- Tab Insiden dan Evaluasi tidak dibuat ulang; hanya diberi tautan ke log terkait.

## Anti-tujuan (dianggap gagal walau tampak jalan)

- Baris LLM/SQL yang jumlahnya tidak cocok dengan isi log induknya.
- Tautan yang membuka daftar kosong karena filternya tidak terbawa.
- Daftar Aktivitas yang tiba-tiba kehilangan log lama karena kategorinya tidak dikenali.
- Pencarian/halaman yang melambat nyata di 20 ribu log.

## Pendekatan yang dipertimbangkan

A. **Turunkan saat dibaca dari JSON `audit_logs` (dipilih).** Baris LLM dan SQL dibuat lewat
   `jsonb_array_elements` pada kueri baca. Tanpa migrasi, tanpa backfill, langsung berlaku untuk 20 ribu
   log lama. Kekurangan: filter/urut pada isi JSON lebih lambat dan tiap kueri bergantung pada bentuk
   JSON yang pernah berubah antar-versi.
B. **Tabel turunan (`log_llm`, `log_sql`) diisi saat log ditulis plus backfill.** Cepat dan bisa
   diindeks, tetapi perlu migrasi, jalur tulis baru, dan skrip backfill; risiko dua sumber kebenaran.
C. **Pipeline menulis langsung ke tabel log terpisah.** Paling bersih untuk jangka panjang, tetapi
   mengubah jalur chat dan tidak punya riwayat untuk log lama.

Dipilih A karena permintaannya soal tampilan dan penelusuran, data sumbernya sudah lengkap, dan A tidak
menyentuh jalur chat. B disiapkan sebagai langkah berikut bila ukur kinerja menunjukkan A terlalu lambat.

## Desain

### Jenis log dan kelas sumber

Satu fungsi di backend memetakan `kategori -> kelas` (mirror ekspresi SQL-nya dalam satu tempat):

| Kelas | Kategori | Tampil di |
|---|---|---|
| `uji` | `golden_set_eval`, `verification_probe`, `instrumented_native_agent_diagnostic` | Aktivitas, hanya bila filter Sumber memuat "Uji" |
| `admin` | `admin`, `company_admin_assignment`, `platform_admin_registry`, `role_scope_configuration`, `admin_error_incident` | Tindakan Admin |
| `pengguna` | semua yang lain, termasuk kategori yang tidak dikenal | Aktivitas |

Kategori tak dikenal jatuh ke `pengguna` agar tidak ada log yang hilang. Daftar di atas adalah titik awal
dan harus dicocokkan dengan data hidup saat implementasi (`GET /admin/audit-logs/options` -> `categories`).

### Tab dan isinya

- **Aktivitas** (`pengguna` + opsional `uji`): daftar sekarang, dengan filter baru **Sumber**
  (Pengguna | Uji | Semua; bawaan Pengguna). Detail memuat ringkasan sekarang ditambah dua tautan:
  "N panggilan LLM" dan "M percobaan SQL".
- **Panggilan LLM**: satu baris per elemen `llm_call_trace`. Kolom: waktu, log induk (#id), pengguna, cabang,
  provider/model, fase, hasil, durasi, token masuk/keluar/cache. Filter: periode, cabang, perusahaan,
  provider/model, fase, hasil, teks. Detail: semua field trace, `prompt_chars`, `finish_reason`,
  `prior_rejection_gate`.
- **Query SQL**: satu baris per elemen `sql_attempts`, termasuk yang bertanda `meta` atau `duplicate_rejection`
  (ditampilkan sebagai tanda, bukan disembunyikan). Definisi ini dipakai di tab, di hitungan "N percobaan SQL"
  pada detail Aktivitas, dan di tes kecocokan jumlah: jumlah = panjang `sql_attempts`.
  Kolom: waktu, log induk, cabang, SQL (dipotong), gerbang, hasil, alasan. Hasil tiga nilai: **lolos** (`ok`),
  **ditolak gerbang** (`ok` salah dan `gate` bukan `eksekusi`), **gagal eksekusi** (`gate='eksekusi'`).
  Tidak ada kolom durasi per percobaan karena datanya tidak ada; durasi total tetap di log induk.
  Filter: periode, cabang, gerbang, hasil, teks SQL.
  Detail: `sql`, `final_sql`, `reason`, `failure`, `explain`, `result_role`. Log lama tanpa `sql_attempts` tetapi
  dengan `generated_sql` menghasilkan satu baris sintetis berlabel "tercatat tunggal".
- **Tindakan Admin**: kelas `admin`. Kolom: waktu, aktor, aksi (`aksi` dalam bahasa Indonesia lewat peta label),
  objek (dari `prompt_text`), cabang, hasil. Detail: `error_message` bila gagal.
- **Insiden** tetap tab Error & Alert; Evaluasi tetap tab Evaluasi.

### Tautan

| Dari | Ke | Cara |
|---|---|---|
| Aktivitas (detail) | LLM / SQL log itu | `?jenis=llm&log=<id>` / `?jenis=sql&log=<id>` |
| Baris LLM / SQL (detail) | Aktivitas induk | membuka detail Aktivitas `log_id=<id>` |
| Baris LLM | SQL dari log induk yang sama | filter `log=<id>` di tab SQL (tidak dipersempit per panggilan: tidak ada field yang mengikat percobaan SQL ke indeks panggilan LLM) |
| Tindakan Admin | objek | tab terkait (tenant, pengguna, perusahaan) bila ada |
| Insiden (Error & Alert) | Aktivitas | `last_audit_id` -> `?period=all&sumber=semua&log_id=` (log insiden bisa berkelas `admin` atau `uji`; panel detail membukanya apa pun kelasnya) |
| Dashboard (tautan ke log, `dashboardLogUrl`) | Aktivitas | tambah `sumber=semua`, karena angka dashboard menghitung semua kelas |
| Aktivitas yang punya insiden | Insiden | tautan "Lihat insiden" bila `last_audit_id` cocok |

Semua filter hidup di query string, seperti `auditScope/auditParams` sekarang.

### Backend

- `GET /admin/audit-logs` tetap; tambah `sumber` (`pengguna` bawaan | `uji` | `semua`). **Perubahan bawaan**:
  tanpa `sumber`, hasil kini hanya kelas `pengguna` (lihat Keputusan saya). Kelas `admin` tidak tampil di sini
  kecuali `sumber=semua`.
- Endpoint baru: `GET /admin/audit-logs/llm`, `GET /admin/audit-logs/sql`, `GET /admin/audit-logs/admin`
  dengan filter, paginasi, dan urutan whitelist yang sama gaya `audit_log_data.cari_log`.
  Endpoint LLM dan SQL memakai parameter `sumber` yang sama dengan bawaan `pengguna` (uji eval juga punya
  `sql_attempts` dan `llm_call_trace`, jadi tanpa ini tab LLM/SQL kebanjiran uji).
  Parameter `log` (id induk) mengalahkan `sumber` dan `category`: bila `log` diberikan, filter keduanya
  diabaikan agar tautan tidak pernah mendarat di daftar kosong.
  Semua `require_platform_admin`; matriks otorisasi diperbarui.
- Panel detail Aktivitas dibuka berdasarkan id lewat `GET /admin/audit-logs/{id}` apa pun kelasnya; `sumber`
  hanya memengaruhi daftar, bukan kemampuan membuka sebuah log.
- Filter `category` yang ada tetap di Aktivitas. Bila `category` dipilih, `sumber` diabaikan (kategori eksplisit
  menang), sehingga `category=golden_set_eval` tidak menghasilkan nol baris karena bertabrakan dengan Sumber.
- SQL di `services/audit_log_data.py` (atau modul pendampingnya), parameter `$n`, tanpa f-string dari input.
  Pembacaan hanya ke core DB; tidak menyentuh database tenant.
- ID baris turunan komposit (`<audit_id>:<indeks>`) hanya untuk kunci tampilan.

### Frontend

- Satu entri menu (`id: 'audit'`, subjek `log-audit`, label "Log"), rute bersarang
  `/admin/audit-log/:jenis?` dengan `aktivitas` bawaan. Subnavigasi tab di dalam halaman.
- Gunakan ulang `AuditFilters`, `AuditList`, `AuditDetailPanel`, `useAuditLogs`, `auditScope/auditParams`;
  parameterkan per jenis, bukan menyalin komponen.
- Format label dan durasi tetap lewat `utils/auditLog.js` dan `formatDuration`.

## Kendala

- Aturan keras `AGENTS.md`: data tenant hanya dibaca; tidak ada SQL baru ke tenant; migrasi tidak diperlukan;
  jangan menghapus tes atau rute.
- Bentuk `ai_json_filter` berubah antar-versi dan kolomnya bisa berupa string pada tes: pembacaan JSON harus
  toleran (kunci hilang = baris dilewati/ditandai), dengan tes bentuk lama dan baru.
- Kinerja: kueri turunan harus memakai batas periode dan indeks `created_at`/`branch_code`; ukur di 20 ribu log
  sebelum dianggap selesai.
- `tabSubjek.test.js`, `test_route_snapshot.py`, `test_contract_inventory.py`, matriks otorisasi, dan e2e
  (`admin.spec.mjs`, `all_pages.spec.mjs`, `qa_admin.spec.mjs`, yang menyebut "Log Aktivitas") ikut disesuaikan.
- `test_kesehatan_kode.py` menahan ukuran modul: modul baru dipecah, bukan menambah `audit_log_data.py` tanpa batas.

## Keputusan saya (bisa dikoreksi)

1. Tab "Aktivitas" bawaan menyembunyikan uji eval (Sumber = Pengguna). Ini mengubah apa yang dilihat orang
   saat membuka halaman, jadi ditandai.
2. Satu menu "Log" dengan subtab, bukan lima menu terpisah, agar menu tidak membengkak dan penjaga
   `tabSubjek` tetap berlaku.
3. Peta kategori -> kelas di atas adalah tebakan terdokumentasi; kategori tak dikenal masuk Aktivitas.
4. Pendekatan A (turunkan saat dibaca); B hanya bila pengukuran menuntut.
5. `sumber` berlaku juga di tab LLM dan SQL (bawaan Pengguna); `log=<id>` mengalahkan `sumber` dan `category`.
6. Tautan LLM -> SQL hanya menyaring per log induk; tidak ada penyaringan per panggilan karena tidak ada
   field penghubungnya dan log tidak boleh diubah cara tulisnya.
7. Satu baris SQL = satu elemen `sql_attempts`; hasil tiga nilai (lolos, ditolak gerbang, gagal eksekusi);
   tanpa kolom durasi per percobaan.
8. Tautan masuk dari Dashboard dan Error & Alert membawa `sumber=semua`; detail log dibuka berdasarkan id
   tanpa memandang kelas.
9. Memilih `category` eksplisit membuat `sumber` diabaikan.

## Diserahkan ke pembangun

- Bentuk URL persisnya, nama kolom, dan peta label Indonesia untuk `aksi` dan `fase`.
- Ekspresi SQL turunan (`LATERAL jsonb_array_elements`) dan indeks tambahan bila pengukuran menuntut.
- Susunan komponen dan pemecahan modul.

## Pengujian

- Backend tanpa model: tes fungsi kelas sumber; tes turunan baris LLM/SQL dari fixture JSON bentuk lama dan baru,
  termasuk log tanpa `sql_attempts`; tes parameter `log`; tes `sumber`; tes ditolak tanpa token/untuk admin perusahaan;
  cocokkan jumlah baris turunan dengan isi log induk.
- Frontend: tes `node:test` untuk `auditScope/auditParams` dengan `jenis`/`log`/`sumber`, label tab, dan tautan;
  `npm test`, `lint`, `build`.
- Cek hidup di browser (akun `admin`): tiap tab termuat; tautan dua arah mendarat di data yang benar;
  nomor di detail Aktivitas sama dengan jumlah baris di tab LLM/SQL.

## Penyimpangan saat pelaksanaan

Hanya yang benar-benar berbeda dari spec di atas; bukti ada di laporan tiap task dan di commit
`78b429e..HEAD` (B1-B5, F1-F6).

1. **Tanpa filter Provider di tab Panggilan LLM.** Spec menyebut filter "provider/model". `provider_model`
   di jejak panggilan berisi nama model yang menjawab (mis. `deepseek-v3.1`), bukan nama provider atau router,
   sedangkan opsi provider berasal dari `ai_json_filter->>'provider'`; hasilnya nol baris. Facet dibuang
   (`0c82fc7`) dan model disaring lewat kotak pencarian `q`, yang mencocokkan `provider_model`. Parameter
   `provider` masih diterima endpoint `/llm` tetapi tidak dijangkau UI. Kolom tabel hanya "Model".
2. **Token per baris LLM hanya bila `llm_per_call_usage` selaras dengan `llm_call_trace`.** Spec mengira
   keduanya berindeks sama. Penulis log hanya menambahkan usage bila ada angka bukan nol, sehingga indeks bisa
   bergeser; token dikosongkan (tampil "Belum tercatat") bila panjang keduanya berbeda, bukan ditebak
   (`d5bf3fe`).
3. **Filter hasil LLM tidak menawarkan `usage_recording_failed`.** Nilainya sah di backend tetapi tidak pernah
   tersimpan di log; opsi filter hanya `response`, `empty`, `error`.
4. **Filter gerbang SQL berupa himpunan tertutup 13 nilai**, bukan teks bebas: arguments, katalog, ambiguity,
   reference, intent, result_completeness, eksekusi, infra, explain, bentuk, whitelist, profil, budget. Tes
   mencocokkannya dengan nilai `gate` yang ditulis kode; nilai lain 422. Baris lama dengan gerbang di luar
   himpunan tetap tampil, tetapi tidak bisa dipakai sebagai filter.
5. **Tindakan Admin: 80 aksi nyata, bukan 35.** Daftar aksi diambil dari semua penulis log admin
   (dekorator `audit_admin`, `catat_admin_wajib`, `catat_admin`), bukan dari hitungan awal. Tujuan tautan
   dipetakan per kunci, bukan per awalan: `company-admin-*` dan `platform-admin-*` menuju Delegasi Admin
   (awalan `company-` akan salah menuju Perusahaan & Cabang); `role-create`, `role-update`,
   `role-source-update` tanpa tujuan karena tidak ada pemanggil UI-nya. Baris kategori `admin_error_incident`
   dan `role_scope_configuration` tidak punya kunci `aksi`, jadi aksinya tampil sebagai kategori mentah.
6. **Endpoint `/admin/audit-logs/admin` tanpa parameter `sumber`.** Kelasnya selalu `admin`; kontrol Sumber
   disembunyikan di tab itu. Filter `aksi` berupa teks bebas terikat parameter di backend, dan UI hanya
   menawarkan aksi yang dikenal; aksi lama di luar daftar dicari lewat `q`.
7. **Tautan antar-log membawa `period=all` dan `sumber=semua`, dan berbentuk subrute.** Tabel Tautan menulis
   `?jenis=llm&log=<id>`; pelaksanaannya `/admin/audit-log/llm?log=<id>&sumber=semua&period=all` (rute
   bersarang seperti bagian Frontend). Backend membiarkan `log` mengalahkan `sumber` dan `category`, tetapi
   tidak rentang tanggal, sehingga tanpa `period=all` log induk yang lebih tua dari periode bawaan mendarat di
   daftar kosong. Satu builder dipakai semua tautan (induk, LLM, SQL); sempat ada tautan LLM tanpa kedua
   parameter itu dan diperbaiki di F6. Pindah antar-jenis lewat subnavigasi hanya membawa `period`,
   `branch_codes`, `company_code`, dan tanggal bila periodenya `custom`.
8. **Detail Aktivitas selalu dimuat ulang dari `GET /admin/audit-logs/{id}`, juga untuk baris yang sudah ada
   di daftar.** Data insiden terkait (`insiden`) hanya ada di endpoint detail (B5), jadi satu request tambahan
   per pembukaan baris; bagian "Log terkait" muncul setelah request itu selesai.
9. **Nama fungsi tautan turunan `auditTautanTurunan`**, bukan `auditTautanLog` seperti di rencana, karena
   `auditTautanLog(logId)` sudah dipakai sebagai tautan ke log induk di Aktivitas.

10. **Log mode fan-out (`vanna_sdk_fanout_*`) tidak punya baris di tab Panggilan LLM dan hanya satu baris
    sintetis di tab Query SQL (batas).** Log multi-bagian menyimpan percobaan dan jejak waktu per bagian di
    `tab_sql_attempts` / `tab_stage_timing`, bukan di `sql_attempts` / `stage_timing` tingkat atas yang dibaca
    penurunan. Penurunan tidak diperluas ke `tab_*`; itu keputusan desain yang menunggu pemilik. Catatan di
    panel detail SQL tidak lagi menyatakan log "tidak mencatat percobaan SQL" (untuk fan-out itu keliru).
11. **Daftar Query SQL tanpa kolom "alasan" dan tanpa kolom log induk.** Alasan penolakan hanya ada di panel
    detail; tautan ke log induk ada di panel detail dan di banner saat daftar disaring per `log`.
12. **Subnavigasi memakai `Link` + `aria-current`**, bukan `NavLink role=tab` seperti di rancangan.
13. **Kinerja pada sekitar 20 ribu log tidak diukur.** SQL turunan (`audit_log_turunan.py`,
    `audit_log_admin.py`) tidak dijalankan di PostgreSQL selama pelaksanaan awal (tidak ada database di
    lingkungan itu). Pada gelombang perbaikan akhir, tes integrasi `test_sql_dinamis_audit_logs_{llm,sql,admin}`
    dijalankan pada core PostgreSQL lokal (transaksi yang di-rollback, data semai kecil dengan bentuk JSON
    aneh); itu membuktikan SQL sah dan baris/total benar untuk bentuk tersebut, bukan kinerjanya. Ukuran waktu
    pada data besar diukur kemudian (butir 14).
14. **Tab Panggilan LLM dan Query SQL membuka periode 7 hari secara bawaan, bukan Semua.** Diukur di core DB
    lokal (20.338 log, hanya SELECT): dengan periode Semua satu halaman butuh 2,7-12 detik (LLM) dan 6,5-18
    detik (SQL) karena JSON seluruh log dibuka tiap permintaan. Periode `7_days` (tujuh hari kalender lokal
    termasuk hari ini; 1.228 log) menurunkannya ke sekitar 0,6-1,7 detik (LLM) dan 0,7-1,9 detik (SQL),
    termasuk halaman terjauh, pencarian `q`, dan urutan durasi. `7_days` ditambahkan ke pola periode semua
    daftar log (`PERIODE_POLA`) dan ke deretan tombol periode (setelah Hari ini). Pilihan Semua tetap ada dan
    masih lambat pada data besar; tautan antar-log membawa `period=all` secara eksplisit, jadi tidak terpotong
    bawaan ini. Aktivitas dan Tindakan Admin tetap Semua. Pengukuran ulang dengan periode Semua tetap perlu
    bila tab itu hendak dibuka tanpa batas.
15. **Kategori log dibaca dari kolom turunan `audit_logs.kategori_log` (migrasi 055).** Filter Sumber (kelas log)
    dan filter/urutan kategori sebelumnya menghitung kategori dari JSON `ai_json_filter` di setiap baris; itu
    menambah sekitar 1 detik pada daftar Aktivitas bawaan di 20 ribu log (35-90 ms tanpa filter kelas, 0,96-1,5
    detik dengan filter). Kolom `GENERATED ALWAYS AS (COALESCE(category, mode, 'data_query')) STORED` menyimpan
    ekspresi yang sama; aturan kelas tetap di `services/audit_kelas.py`. Diukur di core DB lokal dengan migrasi
    diterapkan dalam transaksi yang di-rollback: Aktivitas bawaan 1,0-1,5 detik -> 36 ms; LLM 7 hari ~60-80 ms;
    SQL 7 hari ~100 ms; LLM/SQL periode Semua 1,1-1,3 detik (sebelumnya 2,7-18 detik); Tindakan Admin 15 ms.
    Kode sesudah perubahan ini membutuhkan migrasi 055 sudah diterapkan; rollback `055_..._rollback.sql` tidak
    menghapus data. Tes integrasi menerapkan 055 sendiri di transaksi uji bila core DB belum memilikinya.

16. **Jalur JSON dibaca sekali per baris pada tab LLM dan SQL.** `larik_aman` menulis jalur `sql_attempts` /
    `llm_call_trace` tiga kali, dan tiap penulisan membuka ulang seluruh JSONB baris dari TOAST (log uji bisa
    belasan KB). `larik_sekali` membacanya sekali lewat `LATERAL (SELECT jalur AS j OFFSET 0)`. Diukur di core DB
    lokal, periode Semua: SQL Sumber=Semua 12,9 detik -> sekitar 3 detik, SQL Pengguna 1,0 -> 0,75 detik, LLM
    Semua 4,2 -> 1,5 detik, LLM Pengguna 2,5 -> 0,4 detik; total baris sama. Sisa waktu adalah satu kali
    pembacaan seluruh JSON untuk menghitung total; lebih cepat dari itu butuh kolom turunan jumlah elemen
    (migrasi baru) dan belum dikerjakan.

17. **Total dan halaman tab LLM/SQL memakai kolom jumlah baris (migrasi 056).** `jumlah_baris_llm` dan
    `jumlah_baris_sql` (turunan, STORED) menyimpan berapa baris yang dihasilkan tiap log, dengan aturan yang sama
    dengan kueri tab (hanya elemen objek; baris tunggal dari `generated_sql` bila `sql_attempts` kosong). Total =
    jumlah kolom; halaman memilih `offset + per_page` log terbaru yang punya baris (CTE `kandidat`) lalu membuka JSON
    log itu saja, sah karena tiap log menghasilkan minimal satu baris. Jalur ini hanya dipakai bila tidak ada
    pencarian teks `q`, filter fase/hasil/gerbang/provider, atau urutan selain waktu (semua itu menilai isi elemen)
    dan memakai jalur penuh seperti sebelumnya. Diukur di core DB lokal (migrasi dalam transaksi yang di-rollback),
    halaman 1 periode Semua: SQL Pengguna 0,8 -> 0,02 detik, SQL Semua 2,4 -> 0,02 detik, LLM Semua 1,1 -> 0,02
    detik; halaman 40 sekitar 0,15 (SQL) dan 0,33 detik (LLM). 192 kombinasi (sumber, arah, halaman, ukuran,
    periode) menghasilkan total dan baris identik dengan jalur penuh. Kode ini membutuhkan migrasi 056.

Belum tercatat di dokumen ini: pengecekan semua tab dan tautan di browser dengan data nyata (dilaporkan terpisah oleh pengendali). Unit test backend memakai pool tiruan
(SQL diperiksa bentuknya dan di-parse); eksekusi di PostgreSQL hanya dicakup tes integrasi (butir 13), jadi
perilaku pada data lama yang sebenarnya hanya terbukti lewat pengecekan hidup.
