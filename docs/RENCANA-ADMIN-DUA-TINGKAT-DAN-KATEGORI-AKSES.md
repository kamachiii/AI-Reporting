# Rencana admin dua tingkat dan akses berbasis kategori

**Status:** sudah diimplementasikan (migrasi 033, 035, 036). Dokumen ini rancangan awal; perilaku aktual ada di `TINGKAT-ADMIN.md` dan kode.

**Diperbarui:** 2026-11-06

## 1. Tujuan

Membangun administrasi dengan dua tingkat kewenangan dan akses data yang dapat
dipahami tanpa mengharuskan admin perusahaan mempelajari ribuan nama tabel:

1. **Admin platform** (perusahaan pemilik platform) menguasai konfigurasi
   lintas perusahaan: mendaftarkan perusahaan, mengangkat atau mencabut admin
   perusahaan, mengelola katalog kategori, memetakan objek database ke kategori,
   dan menetapkan batas maksimum kategori yang boleh diberikan kepada tiap
   perusahaan/role.
2. **Admin perusahaan** mengelola pengguna, role perusahaan, dan kategori yang
   boleh dipakai role dalam perusahaannya, tetapi hanya di dalam batas yang
   ditentukan admin platform.
3. **Pengguna** hanya dapat meminta data pada tenant, koneksi, perusahaan, cabang,
   dan cakupan data yang memang ditugaskan kepadanya. AI bukan sumber otorisasi.

Model batas akses yang dituju:

```text
izin efektif = batas platform
             ∩ kategori yang diberikan ke role perusahaan
             ∩ sumber database dan tenant aktif
             ∩ perusahaan/cabang yang ditugaskan ke pengguna
```

Semua irisan harus ditegakkan backend pada setiap permintaan. Pemilihan kategori
oleh admin bukan pengganti pemeriksaan tenant atau perusahaan/cabang.

## 2. Fakta kondisi sekarang

Hasil pemeriksaan kode dan progres pada 2026-11-06:

- `require_admin_role` di `backend/app/core/security.py` hanya menerima akun
  dengan `users.role = 'admin'`. Guard ini digunakan banyak endpoint admin;
  belum ada guard admin perusahaan yang membatasi kuasa per perusahaan.
- `user_company_roles` dan `user_company_role_settings` (migrasi 029) sudah
  mendukung assignment role bisnis per perusahaan dan daftar cabang. Resolver
  `backend/app/services/user_company_scope.py` membentuk role efektif per
  cabang. Ini adalah assignment akses pengguna, **bukan** delegasi hak
  administratif.
- `role_registry`, `role_permissions`, dan `role_source_permissions` (migrasi
  017, 027, 030) mengatur role serta izin tabel/kolom global atau per sumber.
  `backend/app/services/role_guard.py` menggabungkan izin role dengan konteks
  KB untuk menyusun skema efektif. Pembatasan role lama masih aktif; belum ada
  pohon kategori atau assignment kategori ke role perusahaan.
- Guard chat tetap menolak role `admin`; admin dipakai untuk pengelolaan sistem,
  bukan otomatis pengguna chat.
- Tidak ada perubahan data tenant, assignment, atau database yang dilakukan
  sebagai bagian dari penulisan rencana ini.

Rujukan implementasi: `backend/app/core/security.py`,
`backend/app/services/user_company_scope.py`,
`backend/app/services/role_guard.py`, `backend/app/routers/admin/roles.py`,
dan migrasi 017, 027, 029, 030. Cocokkan kembali kode dan skema database sebelum
membuat migrasi implementasi.

## 3. Model kewenangan yang diusulkan

### 3.1 Admin platform

Admin platform menjadi otoritas tertinggi. Admin ini dapat:

- membuat dan mengelola perusahaan serta konfigurasi tenant/koneksi;
- menunjuk, menurunkan, menonaktifkan, atau mencabut admin perusahaan;
- membuat kategori dan subkategori, memindahkan atau mengarsipkannya;
- memetakan tabel, view, dan kolom ke kategori pada sumber database tertentu;
- menetapkan kategori maksimum yang dapat diberikan pada suatu perusahaan
  (dan, bila dibutuhkan, batas tambahan per role);
- melihat audit perubahan serta status objek yang belum dipetakan.

Admin platform tidak boleh mengubah data bisnis tenant melalui fitur pengelolaan
akses. Penggunaan chat oleh admin tetap keputusan terpisah; rancangan ini tidak
memberikan hak chat secara implisit.

### 3.2 Admin perusahaan

Admin perusahaan mendapat kuasa eksplisit yang tercatat untuk satu atau lebih
perusahaan tertentu. Ia dapat, hanya dalam perusahaan yang ditugaskan:

- membuat, mengubah, menonaktifkan pengguna dan mengatur penugasan role/cabang
  sesuai aturan platform;
- mengatur kategori yang diizinkan bagi role perusahaan;
- melihat katalog, nama/uraian kategori, dan objek yang memang boleh dilihatnya
  untuk keperluan administrasi.

Ia tidak dapat:

- mengangkat dirinya atau orang lain menjadi admin platform;
- mengelola perusahaan lain, tenant/koneksi global, atau identitas platform;
- menambah/mengubah/menghapus kategori atau pemetaan objek database;
- memberi role kategori di luar batas platform, mengubah batas maksimum,
  melewati isolasi cabang, atau memakai koneksi/sumber yang tidak ditugaskan.

Admin perusahaan tidak otomatis memiliki akses ke semua data. Hak administrasi
pengguna dan hak membaca data harus dipisahkan dan diaudit terpisah.

### 3.3 Pengguna dan role perusahaan

Role tetap menjadi kumpulan kebijakan yang dapat diberi ke banyak pengguna.
Penugasan role dan cabang menentukan siapa yang memakai kebijakan itu. Rancangan
menggunakan role per perusahaan, sekalipun kode/label role sama di perusahaan
berbeda, sehingga pengaturan perusahaan A tidak mengubah role perusahaan B.

Jangan menganggap nama role seperti `finance_manager` atau `admin_head` punya
arti/izin universal. Definisi akses berasal dari kategori yang dipilih dan
batas platform, bukan dari dugaan atas nama role.

## 4. Taksonomi dan pemetaan objek

Kategori berbentuk pohon dengan kedalaman yang dapat berkembang, misalnya:

```text
Operasional
└── Bengkel
    ├── Perintah kerja
    │   ├── Ringkasan pekerjaan
    │   └── Rincian pekerjaan
    └── Persediaan
        ├── Pergerakan stok
        └── Harga pokok
```

Contoh ini hanya ilustrasi, bukan definisi domain yang telah disahkan.

Prinsip rancangan:

- Kategori milik platform dan dipakai ulang; katalog dapat memiliki versi/status
  aktif agar perubahan dapat ditinjau dan tidak merusak assignment lama.
- Pemetaan adalah **per sumber database** dan merujuk identitas objek yang stabil
  dalam koneksi tersebut: schema, tabel/view, dan kolom. Nama yang sama pada
  sumber berbeda tidak dianggap objek yang sama.
- Objek boleh ditempatkan ke beberapa kategori hanya bila perilaku gabungan
  aksesnya didefinisikan dan diuji. Hindari duplikasi yang hasil izinnya ambigu.
- View diperlakukan sebagai objek yang perlu dipetakan dan diperiksa seperti
  tabel. Keamanan internal view (misalnya hak DB dan definisi view) tetap perlu
  diperiksa terpisah.
- Perubahan nama, penghapusan, atau objek baru menghasilkan status perlu ditinjau;
  jangan otomatis memindahkan izin ke objek lain yang kebetulan mirip namanya.
- Objek belum dipetakan **tidak diberikan otomatis**. Admin platform harus
  mengategorikan atau secara eksplisit menetapkan status tidak tersedia.
- Kategori induk yang diberikan mencakup turunannya yang aktif pada saat evaluasi.
  Perubahan struktur yang memperluas turunan harus menampilkan dampak dan
  memerlukan konfirmasi/audit sebelum berlaku.
- Uraian kategori membantu manusia dan AI memahami istilah, tetapi tidak pernah
  menjadi kontrol akses atau bukti arti bisnis yang cukup dengan sendirinya.

## 5. Aturan izin efektif dan keselamatan query

1. API autentikasi memilih role perusahaan/cabang yang berlaku dari assignment
   pengguna dan konteks tenant yang tervalidasi.
2. Backend mengambil batas kategori platform, assignment kategori role pada
   perusahaan, serta pemetaan objek untuk koneksi database yang benar.
3. Backend menyusun himpunan tabel/view/kolom efektif secara deterministik.
   Himpunan ini disediakan ke AI sebagai konteks yang telah dibatasi, tetapi
   pemeriksaan SQL tetap dilakukan backend terhadap himpunan yang sama.
4. Setelah SQL dibuat, parser/verifier menolak referensi objek atau kolom yang
   tidak diizinkan. Eksekusi tidak boleh berlangsung menggunakan skema penuh
   lalu hasilnya hanya disamarkan di UI.
5. Database tetap memakai akun baca-saja, tenant pool, batas baris/timeout,
   parameterisasi query aplikasi, dan perlindungan existing. Pengaturan DB
   berfungsi sebagai defense-in-depth, bukan pengganti otorisasi aplikasi.
6. Izin dihitung ulang atau cache-nya divalidasi terhadap versi konfigurasi pada
   tiap request; perubahan pencabutan akses tidak boleh tertahan oleh token lama
   atau cache yang belum invalidasi.
7. Jika izin, role, perusahaan, tenant, pemetaan, atau versi konfigurasi tidak
   bisa diverifikasi, hentikan query secara fail-closed dan catat insiden yang
   aman untuk admin. Jangan menurunkan kegagalan menjadi skema tanpa batas.

### 5.1 Query yang mencampur kategori

Jika pertanyaan memerlukan beberapa kategori, query hanya boleh berjalan jika
semua objek yang benar-benar dirujuk diizinkan. Sistem tidak boleh diam-diam
menghapus join/filter, mengganti tabel, atau menghitung ulang dengan subset data
karena itu bisa menghasilkan angka yang salah.

Jika akses tidak cukup, hentikan query dan jelaskan secara wajar bahwa bagian
data yang diperlukan tidak tersedia untuk role tersebut. Bila ada cara hitung
resmi yang hanya memakai data yang diizinkan, itu harus dimodelkan dan diuji
secara eksplisit; jangan menyimpulkan bahwa masking hasil menjaga angka tetap
aman atau benar. Kebijakan agregasi, nilai ambang, dan masking bukan bagian yang
sudah diputuskan dalam rencana ini.

## 6. Audit dan pengalaman admin

Setiap perubahan sensitif menyimpan pelaku, waktu, perusahaan/sumber/role target,
aksi, versi sebelum/sesudah, hasil, dan alasan perubahan. Audit tidak menyimpan
kredensial, token, atau rahasia koneksi.

UI yang direncanakan:

- **Platform: Katalog kategori** — pohon kategori, deskripsi, status, versi,
  serta indikator dampak perubahan turunan.
- **Platform: Pemetaan sumber** — pilih koneksi/sumber; telusuri schema, tabel,
  view, dan kolom; tandai objek belum dipetakan; pratinjau dampak sebelum simpan.
- **Platform: Batas perusahaan** — pilih kategori maksimum dan role perusahaan
  yang boleh menggunakannya; daftar admin perusahaan yang ditunjuk.
- **Perusahaan: Pengguna dan role** — kelola akun, assignment perusahaan/cabang,
  dan kategori role hanya dari pilihan yang telah diizinkan platform.
- **Kedua tingkat** — ringkasan izin efektif dan audit; UI harus menunjukkan
  sumber keputusan dan menolak submit yang melampaui kewenangan server.

Validasi server adalah otoritas. Menyembunyikan tombol atau pilihan di frontend
bukan kontrol keamanan.

## 7. Tahapan implementasi yang disarankan

### Fase 0 — Kunci batas dan inventaris

- Petakan semua endpoint admin dan tindakan yang berpotensi lintas perusahaan;
  klasifikasikan mana platform-only dan mana dapat didelegasikan.
- Cocokkan skema/migrasi aktif, struktur registry perusahaan/cabang/sumber,
  audit admin, pengaturan izin role, dan semua jalur chat/export/dashboard/eval.
- Tetapkan identitas perusahaan dari relasi database, bukan dari data bebas
  kiriman browser/token tanpa verifikasi.
- Rekam baseline regresi akses lintas perusahaan/cabang, termasuk chat, riwayat,
  export, dashboard, evaluasi, dan endpoint admin.
- Jangan melonggarkan pembatasan tabel/kolom yang aktif sebelum enforcement
  pengganti dan uji negatif tersedia. Perubahan model izin dilakukan sebagai
  transisi terkendali, bukan mematikan satu lapisan lebih dulu.

### Fase 1 — Fondasi otorisasi admin

- Buat model delegasi admin perusahaan dengan lingkup perusahaan eksplisit,
  status aktif, masa berlaku/pencabutan bila diperlukan, dan audit.
- Tambahkan guard platform-admin dan guard admin-perusahaan; terapkan guard pada
  tiap endpoint, bukan hanya navigasi UI.
- Batasi operasi pengguna, role, dan assignment dengan kondisi perusahaan di
  query/mutasi database dan transaksi yang konsisten.
- Uji eskalasi diri, akses lintas perusahaan, akun nonaktif, token lama, dan
  konflik assignment. Endpoint global yang belum aman tetap platform-only.

### Fase 2 — Katalog kategori dan pemetaan

- Rancang skema kategori hierarkis, versi/status, pemetaan sumber-objek, dan
  riwayat perubahan dengan kunci unik yang tahan perubahan display name.
- Implementasikan UI platform untuk kategori dan pemetaan, termasuk objek baru,
  objek hilang/rename, pratinjau dampak, serta ekspor laporan pemetaan.
- Mulai sebagai katalog/preview saja; belum mengubah query produksi atau
  memperluas izin otomatis.

### Fase 3 — Batas platform dan konfigurasi role perusahaan

- Simpan batas kategori per perusahaan (dan batas opsional per role) dengan
  validasi server agar assignment kategori selalu merupakan subset batas.
- Buat UI perusahaan untuk mengatur role, kategori, pengguna, dan cabang dalam
  lingkupnya.
- Putuskan aturan migrasi role lama: setiap mapping lama ditinjau dan disetujui,
  bukan ditebak dari label role. Sediakan laporan selisih sebelum aktivasi.
- Pertahankan satu sumber keputusan yang jelas selama transisi. Jangan
  menggabungkan kategori dan daftar tabel lama dengan urutan yang tidak
  didefinisikan.

### Fase 4 — Enforcement kategori pada semua jalur data

- Terapkan resolver izin versi kategori pada skema efektif, pemeriksaan SQL, dan
  semua endpoint yang membaca/mengekspor data.
- Gunakan satu implementasi policy resolver bersama; jangan membuat setiap
  endpoint menghitung izin sendiri.
- Catat keputusan allow/deny dan konfigurasi efektif secara aman agar penolakan
  dapat dijelaskan tanpa membocorkan objek/isi yang tidak boleh dilihat user.
- Jalankan tes kontrak dan regresi untuk setiap konsumen role dan sumber.

### Fase 5 — Migrasi dan cutover terkendali

- Terapkan migrasi idempotent dengan rollback terpisah; backup dan uji pemulihan
  pada clone terlebih dahulu.
- Jalankan mode perbandingan/audit pada data uji untuk membandingkan izin lama
  dengan kategori baru. Mode bayangan tidak mengeksekusi query yang dilarang.
- Buat daftar semua perbedaan (akses yang menyempit dan meluas) untuk persetujuan
  admin platform. Perluasan tidak boleh berlaku otomatis.
- Aktifkan per perusahaan/sumber setelah checklist lulus; pertahankan jalur
  rollback yang tidak kehilangan assignment maupun audit.
- Hapus mekanisme izin lama hanya pada fase terpisah setelah tidak ada konsumen
  aktif dan bukti regresi mendukung penghapusan.

### Fase 6 — Operasional dan pemeliharaan

- Pantau objek belum dipetakan, penolakan, kesalahan konfigurasi, dan perubahan
  kategori; beri admin platform alat untuk menginvestigasi dan memperbaiki.
- Dokumentasikan backup/restore, rotasi admin, pencabutan akses, dan prosedur
  perubahan skema database tenant.
- Lakukan uji berkala tenant isolation dan review audit. Tidak ada klaim siap
  produksi hanya berdasarkan tes unit atau migrasi berhasil.

## 8. Kriteria penerimaan minimum

Sebelum kategori menggantikan izin lama, seluruh poin berikut harus dibuktikan:

- Admin perusahaan A tidak dapat melihat atau mengubah pengguna, role, kategori,
  sumber, audit terlarang, atau data perusahaan B melalui API langsung.
- Admin perusahaan tidak dapat mengangkat admin platform atau memberi kategori
  di luar batas maksimum platform, termasuk melalui request API yang dimanipulasi.
- Pengguna di cabang A tidak memperoleh data cabang B atau tenant lain melalui
  chat, follow-up, riwayat, export, dashboard, evaluasi, maupun hasil/cache.
- Tabel, view, dan kolom yang tidak diizinkan ditolak sebelum eksekusi, termasuk
  saat diminta lewat alias, join, subquery, CTE, fungsi, dan kueri multi-turn.
- Objek belum dipetakan, role/perusahaan nonaktif, policy hilang, atau resolver
  gagal menghasilkan penolakan fail-closed yang dapat diaudit.
- Query valid yang memerlukan kategori terlarang tidak menghasilkan angka parsial
  yang disajikan seolah lengkap.
- Perubahan dan pencabutan kategori berlaku sesuai jaminan invalidasi/cache yang
  diuji; audit perubahan dapat ditelusuri dan tidak memuat rahasia.
- Migrasi diuji pada clone beserta backup/restore dan rollback; suite backend,
  frontend, integrasi API dan E2E akses relevan lulus.
- Pengujian menggunakan akun/tenant fixture lokal atau environment yang secara
  eksplisit diizinkan. Tidak mengubah data tenant/prod tanpa persetujuan.

## 9. Keputusan yang masih perlu disahkan

1. Apakah seorang admin perusahaan boleh mengelola lebih dari satu perusahaan,
   atau delegasi selalu satu admin untuk satu perusahaan? Rekomendasi awal:
   dukung banyak hanya lewat assignment eksplisit per perusahaan.
2. Apakah kategori induk otomatis mencakup semua anak baru? Rekomendasi:
   perubahan turunan yang memperluas akses memerlukan pratinjau dan konfirmasi,
   dengan audit.
3. Siapa yang boleh membuat role perusahaan dan apakah role bawaan dapat diubah?
   Rekomendasi: platform menyediakan template, perusahaan membuat/menamai role
   lokal; batas akses tetap dikendalikan platform.
4. Apa kebijakan objek belum dipetakan? Rekomendasi: tidak dapat diakses sampai
   admin platform memetakan secara eksplisit.
5. Apakah kategori diberi per sumber, per perusahaan, atau keduanya?
   Rekomendasi: mapping objek per sumber; batas kategori dan assignment role per
   perusahaan, supaya skema dua tenant yang berbeda tidak tercampur.
6. Apakah dibutuhkan masking kolom atau agregasi aman? Belum ditentukan. Ini
   memerlukan kebijakan bisnis tersendiri karena data tersembunyi masih dapat
   memengaruhi join, filter, ranking, atau angka agregat.
7. Perusahaan mana yang menjadi perusahaan internal/platform dalam model data
   sekarang, dan bagaimana akun platform-admin dibedakan secara eksplisit dari
   admin perusahaan?
8. Apa strategi transisi akses role lama? Rekomendasi: mapping eksplisit dengan
   review admin platform; tidak mempertahankan akses lama yang melampaui batas
   baru secara diam-diam.

Keputusan tersebut perlu dikunci sebelum desain migrasi final. Rekomendasi di
atas adalah titik awal untuk dibahas, bukan keputusan yang sudah tersimpan di
runtime.

## 10. Batas scope: SQL KB dan SQL Memory

Contoh SQL KB ditahan dari konteks chat oleh perubahan terpisah yang tercatat di
`archive/PROGRES-ARSIP-HISTORIS.md` §3dt. Data contoh, fitur admin, dan alur training tidak
dihapus oleh perubahan tersebut. SQL Memory otomatis tetap nonaktif sesuai
konfigurasi/kebijakan yang sudah tercatat; SQL KB dan SQL Memory adalah dua
mekanisme berbeda.

Dokumen ini tidak mengaktifkan kembali contoh SQL, tidak mengubah retrieval KB,
dan tidak mengusulkan agar contoh SQL menjadi sumber otorisasi. Aturan bisnis,
glossarium, serta konteks skema yang masih aktif perlu tetap dipisahkan dari
contoh SQL saat perubahan sistem akses dirancang.

## 11. Status dan langkah berikutnya

Diperbarui 2026-11-13: fondasi Fase 1–4 sudah diimplementasikan bertahap
(migrasi 033, servis kategori, guard admin dua tingkat, router admin, impor
7.380 pemetaan objek/kolom keluarga Otobitz, panel frontend, tes). Catatan
rinci ada di `docs/archive/PROGRES-ARSIP-HISTORIS.md` §3dw.

Yang belum: pengelolaan pengguna oleh admin perusahaan, jalur ekspor,
pengujian beban, dan cutover produksi. Seluruh sumber masih ber-mode `lama`;
aktivasi `kategori` dilakukan manual per sumber setelah pratinjau dampak.
Keputusan §9 yang belum disahkan tetap menjadi prasyarat cutover.
