# Panduan akun baca-saja untuk sumber database

Panduan untuk admin aplikasi dan DBA/pemilik database saat menyiapkan akun yang dipakai DMS AI Platform membaca sumber data tenant. **Aplikasi tidak membuat akun database sumber**: akun dibuat pada server masing-masing oleh DBA, lalu kredensialnya didaftarkan admin pada registry aplikasi.

## Prinsip dan batas

- Buat akun khusus aplikasi per database/sumber, bukan akun personal atau akun administrator.
- Berikan hak minimum yang diperlukan: koneksi dan pembacaan objek yang disetujui. Jangan berikan hak tulis, DDL, grant, atau administrasi.
- Hak database adalah pertahanan pertama. Izin role di aplikasi adalah lapisan tambahan, bukan pengganti hak database.
- Jangan gunakan akun superuser/root/sa. Jangan menyalin password ke tiket, chat, dokumen, atau Git.
- Gunakan TLS dengan verifikasi sertifikat pada koneksi non-lokal. Jangan memilih `disable` untuk jaringan produksi.
- Sinkronkan hak baca pada tabel/view yang benar-benar dibutuhkan, termasuk objek baru bila perlu. Jangan memberi akses seluruh katalog bisnis tanpa persetujuan pemilik data.
- Beberapa engine/driver dapat membaca metadata skema. Metadata yang tidak terlihat dapat menyebabkan daftar tabel/relasi tidak lengkap; jangan memperluas hak secara membabi buta.
- Query aplikasi dibatasi baca-saja dan diverifikasi, tetapi akun sumber tetap harus dibatasi haknya.

## Informasi yang harus disepakati sebelum membuat akun

Minta DBA/pemilik sumber mengisi dan mengonfirmasi:

1. Engine dan versinya: PostgreSQL, MySQL, MariaDB, SQL Server, atau ClickHouse.
2. Host, port, nama database/catalog, dan schema yang diperlukan.
3. Lingkungan (development/staging/production), jalur jaringan/firewall, dan kebutuhan TLS/CA.
4. Daftar tabel/view yang boleh dibaca serta pemilik bisnis yang menyetujuinya.
5. Apakah perlu membaca view yang bergantung pada objek lain, metadata foreign key, atau stored view tertentu.
6. Masa berlaku akun, pemilik rotasi password, dan prosedur pencabutan akses.

Jika belum ada persetujuan daftar objek, jangan menganggap izin aplikasi `unrestricted` sebagai persetujuan untuk memberi hak database luas.

## Contoh pembuatan akun

Contoh berikut untuk DBA. Ganti placeholder dengan nilai lokal yang aman; **jangan jalankan sebelum memeriksa server/database/schema sasaran**. Sintaks, kebijakan password, TLS, dan hak katalog dapat berbeda menurut versi serta konfigurasi server. Hindari memasukkan password literal ke riwayat shell; gunakan mekanisme secret manager atau prompt aman.

### PostgreSQL

Jalankan sebagai DBA pada database yang benar. `CONNECT` diberikan pada database target, `USAGE` pada schema, dan `SELECT` hanya pada tabel/view yang disetujui. Contoh memakai role login dan role hak baca terpisah:

```sql
CREATE ROLE dms_reader NOLOGIN;
CREATE ROLE dms_app LOGIN PASSWORD '<isi-melalui-kanal-rahasia>';
GRANT dms_reader TO dms_app;
GRANT CONNECT ON DATABASE <nama_database> TO dms_reader;
GRANT USAGE ON SCHEMA <nama_schema> TO dms_reader;
GRANT SELECT ON TABLE <nama_schema>.<tabel_disetujui> TO dms_reader;
```

Ulangi `GRANT SELECT` untuk tiap objek yang disetujui. Untuk objek baru, DBA dapat menetapkan `ALTER DEFAULT PRIVILEGES` dengan pemilik objek yang tepat; aturan ini tidak otomatis memperbaiki objek lama dan perlu ditinjau agar tidak memberi akses berlebih. Jangan memberi `CREATE` pada schema atau hak tulis. `default_transaction_read_only` dapat menjadi pertahanan tambahan, bukan pengganti pencabutan hak tulis.

### MySQL / MariaDB

Buat akun yang dibatasi ke host/jaringan aplikasi, bukan `%` kecuali memang disetujui dan dikendalikan firewall. Berikan `SELECT` hanya pada tabel yang disetujui:

```sql
CREATE USER '<akun>'@'<host_aplikasi>' IDENTIFIED BY '<isi-melalui-kanal-rahasia>' REQUIRE SSL;
GRANT SELECT ON `<nama_database>`.`<tabel_disetujui>` TO '<akun>'@'<host_aplikasi>';
```

Ulangi grant per tabel. Jika versi/server menggunakan kebijakan TLS berbeda, DBA harus menyesuaikan sintaks serta memastikan koneksi TLS diwajibkan di server dan klien. Jangan memberi `ALL PRIVILEGES`, `FILE`, `PROCESS`, `CREATE`, `INSERT`, `UPDATE`, `DELETE`, atau `GRANT OPTION`.

### SQL Server

Jalankan pada instance dan database yang benar sebagai DBA. Contoh login SQL; domain/Windows login dapat digunakan bila sesuai kebijakan organisasi:

```sql
USE [master];
CREATE LOGIN [dms_reader] WITH PASSWORD = '<isi-melalui-kanal-rahasia>';
GO
USE [<nama_database>];
CREATE USER [dms_reader] FOR LOGIN [dms_reader];
GRANT CONNECT TO [dms_reader];
GRANT SELECT ON OBJECT::[<schema>].[<tabel_disetujui>] TO [dms_reader];
GRANT SHOWPLAN TO [dms_reader];
GO
```

`SHOWPLAN` dibutuhkan jalur verifikasi query SQL Server pada platform ini. Berikan hanya setelah memahami kebijakan organisasi dan uji di database yang tepat; itu bukan izin mengeksekusi DDL. Ulangi `GRANT SELECT` untuk objek yang disetujui. Jangan masukkan user ke `sysadmin`, `db_owner`, `db_datawriter`, atau `db_ddladmin`. Pastikan TLS sertifikat diverifikasi oleh host aplikasi.

### ClickHouse

Sintaks dan kemampuan privilege bergantung versi/server dan kebijakan autentikasi. Pola berikut hanya contoh untuk DBA ClickHouse; sesuaikan host/network restriction dan TLS menurut deployment:

```sql
CREATE USER dms_reader IDENTIFIED WITH sha256_password BY '<isi-melalui-kanal-rahasia>';
GRANT SELECT ON <database>.<tabel_disetujui> TO dms_reader;
```

Ulangi grant per objek yang disetujui. Jangan memberi `ALL`, `CREATE`, `ALTER`, `DROP`, `INSERT`, `FILE`, atau hak administrasi. Pastikan akun tidak memiliki grant tambahan melalui role lain. Verifikasi sintaks terhadap versi ClickHouse yang dipakai sebelum diterapkan.

> Contoh SQL di atas adalah pola awal, bukan skrip provisioning universal. Jalankan dan tinjau sebagai DBA yang berwenang; jangan mengeksekusi seluruh contoh secara otomatis.

## Alur lengkap: dari akun database sampai tenant

Di aplikasi ada dua hal berbeda:

- **Database/Registry** (`db_connections`): satu entri berisi alamat sumber dan satu set kredensial. Dibuat satu kali per endpoint/akun sumber.
- **Tenant** (`tenants`): relasi satu **cabang** ke satu entri registry. Tenant tidak menyimpan password. Satu sumber registry boleh dipakai beberapa cabang, tetapi satu cabang hanya boleh menunjuk ke satu sumber pada satu waktu.

Perusahaan dan cabang adalah data organisasi terpisah. Buat/ pastikan perusahaan dan cabang lebih dahulu; setelah itu hubungkan cabang ke sumber database. Membuat entri registry saja belum membuat database itu dapat digunakan oleh cabang.

### A. Siapkan sumber dan akun pada server database

1. Tentukan engine, host/port yang dapat dijangkau dari **server backend**, nama database/catalog, schema, objek yang boleh dibaca, TLS, dan owner persetujuan.
2. DBA membuat akun khusus baca-saja sesuai bagian engine di atas. Catat username, password di secret manager, host, port, dan cakupan schema; jangan kirim password lewat dokumen/chat.
3. Pastikan firewall menerima koneksi dari host backend. `localhost` di form berarti komputer/container backend itu sendiri, bukan laptop admin yang membuka browser.
- Untuk koneksi TLS `verify`, siapkan CA certificate pada **server backend** dan catat path absolut yang dapat dibaca proses backend. Sertifikat server harus cocok dengan hostname yang dipakai; pada PostgreSQL/MySQL/MariaDB/ClickHouse hostname divalidasi terhadap `Host`. Untuk SQL Server, isi `Nama server pada sertifikat` bila nama pada sertifikat berbeda dari `Host`.

### B. Buat entri Database/Registry di UI

1. Login sebagai admin, buka **Admin → Database & Tenant → Database**, lalu pilih **Daftarkan Database**.
2. Langkah **1. Koneksi**:
   - **Nama**: label yang mudah dikenali admin (misalnya `Dealer Jakarta - PostgreSQL`). Bukan nama akun/password.
   - **Jenis database**: pilih PostgreSQL, MySQL, MariaDB, SQL Server, atau ClickHouse.
   - **Host**: nama DNS/IP yang terlihat dari backend; gunakan `localhost` hanya jika database berjalan di host/network namespace backend yang sama.
   - **Port**: default aplikasi PostgreSQL `5432`, MySQL/MariaDB `3306`, SQL Server `1433`, ClickHouse TLS/HTTPS `8443` (HTTP tanpa TLS `8123`). Isi port listener yang benar-benar aktif di server.
   - **Nama database**: nama database/catalog yang sudah ada. Untuk ClickHouse ini harus menggunakan HTTP/HTTPS interface, bukan native port `9000`.
   - **Skema/cakupan**: PostgreSQL menerima satu atau lebih schema, pisahkan sesuai petunjuk form; SQL Server biasanya `dbo` atau schema yang disetujui. MySQL, MariaDB, dan ClickHouse memakai database yang dipilih sebagai cakupan dan tidak menerima daftar schema terpisah.
3. Langkah **2. Akun & keamanan**:
   - Masukkan username dan password akun baca-saja yang dibuat DBA. Password baru wajib diisi; ketika edit sumber, password kosong berarti mempertahankan password lama.
   - Pilih mode TLS seperti dijelaskan pada bagian **Memahami pilihan keamanan koneksi** di bawah. Mode default untuk koneksi baru adalah `verify`.
   - Klik **Simpan**. Password dienkripsi backend menggunakan Fernet dan tidak ditampilkan kembali oleh API/UI.
4. Pada daftar sumber, jalankan aksi **Test Koneksi**. Hasil `connected` hanya membuktikan koneksi berhasil. Periksa juga `permissions_ready`, `preflight_ready`, dan `vanna_ready`:
   - `permissions_ready`: uji transaksi baca-saja berjalan.
   - `preflight_ready`: pemeriksaan query rencana berhasil; SQL Server juga membutuhkan `SHOWPLAN`.
   - `vanna_ready`: ada snapshot skema tenant yang valid.
   Status koneksi bukan pemeriksaan bahwa akun hanya memiliki hak minimum; verifikasi grants langsung di DBMS.
5. Setelah cabang ditautkan (bagian C), aplikasi mencoba introspeksi skema otomatis. Proses cepat ditunggu sampai 4 detik; jika sumber lambat, introspeksi dilanjutkan di background. Pastikan skema benar-benar tersedia/ter-refresh sebelum menyatakan sumber siap. Koneksi sukses tanpa snapshot skema valid belum cukup untuk chat analitik. Dari tab **Koneksi**, gunakan aksi **Perbarui Skema** pada cabang bila perlu mengulang introspeksi.

### C. Hubungkan sumber ke Tenant/cabang

1. Buka **Admin → Perusahaan & Cabang**. Pastikan perusahaan sudah ada dan aktif. Jika belum ada, buat perusahaan dengan kode unik dan nama yang dikenali.
2. Pastikan cabang/dealer sudah dibuat di bawah perusahaan yang benar, aktif, dan kode cabangnya benar. Cabang nonaktif atau perusahaan induk nonaktif tidak dapat dihubungkan.
3. Buka **Admin → Database & Tenant → Pemetaan cabang**, lalu pilih **Hubungkan Cabang**.
4. Pilih cabang dan entri database registry aktif yang sesuai, lalu simpan. Aplikasi menolak database registry nonaktif atau cabang yang sudah memiliki tenant.
5. Periksa baris tenant: cabang, nama sumber, engine, host/database, status cabang/perusahaan, dan status registry harus cocok dengan yang dimaksud. Jangan menebak kecocokan hanya dari label; cocokkan host/database dengan DBA.
6. Satu entri registry secara model boleh dirujuk beberapa cabang, tetapi **runtime chat saat ini menolak** cabang yang koneksinya dipakai lebih dari satu tenant tanpa aturan isolasi baris yang terverifikasi (`shared_connection_without_verified_row_scope`, HTTP/tenant error dan insiden admin). Untuk sementara, gunakan satu sumber per cabang kecuali isolasi barisnya sudah dibuktikan dan dikonfigurasi. Jangan mengakali penolakan ini dengan menonaktifkan pemeriksaan.
7. Jalankan ulang uji koneksi/status dan pastikan snapshot skema tersedia. Lalu atur role serta izin per sumber secara terpisah. Tenant menghubungkan cabang ke sumber; tenant tidak otomatis menentukan role atau izin tabel.

### D. Pilih sumber per engine

| Engine | Port default | Cakupan pada form | Catatan akun/endpoint |
|---|---:|---|---|
| PostgreSQL | 5432 | Satu atau beberapa schema (sering `public`) | `CONNECT` database, `USAGE` schema, `SELECT` objek yang disetujui. |
| MySQL | 3306 | Database terpilih | `SELECT` per tabel yang disetujui; akun dibatasi host aplikasi. |
| MariaDB | 3306 | Database terpilih | Sama seperti MySQL; pastikan server menerima TLS jika mode TLS dipilih. |
| SQL Server | 1433 | Schema, biasanya `dbo` | SQL Login didukung form saat ini; Windows/AD belum didukung. Perlu `SELECT` dan `SHOWPLAN`. |
| ClickHouse | 8443 TLS / 8123 tanpa TLS | Database terpilih | Gunakan HTTP/HTTPS endpoint; jangan port native 9000. Batasi grants dan execution/resource limits di server. |

## Memahami pilihan keamanan koneksi (TLS)

Bagian **Keamanan koneksi** menentukan bagaimana backend menyambung ke database. Ini pengaturan transport, bukan hak baca akun.

### Siapa mengerjakan apa

| Peran | Tanggung jawab |
|---|---|
| Admin aplikasi | Memilih mode TLS, mengisi host/port, menjalankan **Test Koneksi**, dan mencatat mode yang dipakai. |
| Operator/DevOps backend | Menaruh file CA di server backend, memastikan path dapat dibaca akun service, dan membantu verifikasi. |
| DBA/pemilik database | Menyediakan CA yang menandatangani sertifikat server, memastikan TLS aktif, dan memastikan nama pada sertifikat cocok dengan host. |

**Kapan admin perlu mengurus CA:** mode `verify` memakai CA tepercaya yang sudah tersedia pada server aplikasi. Untuk CA publik, biasanya admin membiarkan kolom **Berkas CA privat (opsional)** kosong. Jika database memakai CA privat yang belum dipercaya server, minta operator memasang file CA di server backend dan memberikan path-nya. Kolom tersebut menerima path file server, bukan upload dan bukan isi sertifikat dari browser. Jangan menempel isi sertifikat ke kolom path.

Contoh permintaan ke operator (sesuaikan nilainya):

> Mohon pasang CA berikut pada server backend di `<path>`, dengan izin baca untuk akun service backend. Sumber: `<host>`, port `<port>`, engine `<engine>`. Sertifikat server diterbitkan oleh `<nama CA>`. Mohon konfirmasi path final dan hasil uji koneksi dari backend.

Jika organisasi melarang menyebut path server, minta operator menetapkan path standar dan memberi tahu admin hanya nama path tersebut. Path bukan rahasia, tetapi tetap jangan menaruh isi kunci/privat key di dokumen ini.

### Sertifikat CA mana yang dipakai

- Gunakan **sertifikat CA penerbit** yang menandatangani sertifikat server database, dalam format PEM. Sertakan root dan intermediate bila rantainya berlapis; satu file boleh berisi beberapa sertifikat.
- Jangan memakai sertifikat server (leaf) sebagai CA, kecuali server memang memakai sertifikat self-signed yang sekaligus menjadi CA-nya.
- Jika sertifikat server diterbitkan CA yang sudah dipercaya server aplikasi, **kosongkan** field CA. Mengosongkan field pada mode `verify` memakai trust store sistem, bukan mematikan verifikasi. Untuk SQL Server, verifikasi selalu memakai trust store OS.
- Nama pada sertifikat harus cocok dengan `Host` yang diisi. Untuk SQL Server, gunakan field **Nama server pada sertifikat** bila nama pada sertifikat berbeda dari `Host`. Sertifikat untuk `db.internal` tidak lolos `verify` jika form diisi alamat IP, kecuali IP itu tercantum di SAN sertifikat.

### Dukungan mode TLS per engine

| Engine | `verify` (Verifikasi sertifikat) | `require` (Enkripsi tanpa verifikasi) | `disable` (Tanpa TLS) | Field yang relevan |
|---|---|---|---|---|
| PostgreSQL | Didukung; memakai CA dari field atau trust store sistem | Didukung; enkripsi tanpa verifikasi sertifikat | Didukung | **Berkas CA privat** hanya pada `verify`; hostname memakai `Host` |
| MySQL/MariaDB | Didukung; memakai CA dari field atau trust store sistem | Didukung; verifikasi sertifikat dimatikan | Didukung | **Berkas CA privat** hanya pada `verify`; hostname memakai `Host` |
| SQL Server | Didukung; `Encrypt=yes` + `TrustServerCertificate=no`, memakai **trust store OS** | Didukung; `Encrypt=yes` + `TrustServerCertificate=yes` | Didukung; `Encrypt=no` | **Nama server pada sertifikat** hanya pada `verify`; field CA tidak dipakai |
| ClickHouse | Didukung; HTTPS dengan verifikasi | Didukung; HTTPS tanpa verifikasi | Didukung; HTTP biasa pada port `8123` | **Berkas CA privat** hanya pada `verify`; hostname memakai `Host` |

Catatan: dukungan TLS bergantung pada konfigurasi server, bukan hanya engine. Jangan menyimpulkan "sumber ini pasti tanpa TLS" hanya dari jenis databasenya. Yang dapat dipastikan adalah konfigurasi yang sedang aktif pada server itu, dan itu perlu dikonfirmasi DBA.

Pada sumber lama yang diedit, UI dapat menampilkan **Pertahankan konfigurasi existing**. Pilih itu untuk membiarkan pengaturan lama apa adanya. Jika mengganti engine, form kembali ke `verify` dan mengosongkan CA/nama sertifikat, jadi tinjau ulang semua opsi sebelum menyimpan. UI hanya menampilkan isian CA saat `verify`; saat memilih `require` atau `disable`, nilai CA dan nama sertifikat dibersihkan dan tidak dikirim. Backend registry menolak kombinasi baru yang tidak konsisten. Baris lama yang belum disentuh tetap dipertahankan demi kompatibilitas. Untuk ClickHouse, pilihan TLS memilih endpoint default: `verify`/`require` memakai HTTPS port `8443`, sedangkan `disable` memakai HTTP port `8123`; pastikan port itu dibuka server.

### Mode mana yang realistis

| Kondisi sumber | Mode yang realistis | Catatan |
|---|---|---|
| Server TLS dengan sertifikat dari CA publik/trust store sistem | `verify` **tanpa** file CA | Paling sederhana; `Host` harus cocok dengan sertifikat. |
| Server TLS dengan CA internal/privat | `verify` **dengan** file CA dari operator | Butuh koordinasi operator, bukan cukup dari panel admin. |
| Sertifikat self-signed dan CA belum dapat dipasang | `require` hanya sebagai pengecualian sementara | Terenkripsi, tetapi identitas server tidak diperiksa. Ini bukan cara memasang atau memakai CA khusus; catat risiko dan rencana perbaikannya. |
| Database lokal/fixture tanpa TLS | `disable` | Hanya lokal atau jaringan uji terisolasi; jangan untuk produksi. |
| Cloud terkelola yang mewajibkan TLS | `verify`, plus CA penyedia bila diminta | Ikuti dokumentasi penyedia dan konfirmasi DBA. |

### Menguji koneksi setelah operator memasang CA

Untuk CA privat, setelah operator memasang file dan memberikan path-nya, admin memilih **Verifikasi sertifikat**, memasukkan path tersebut di **Berkas CA privat**, menyimpan, lalu menjalankan **Test Koneksi**. Path yang tersimpan hanya menunjukkan konfigurasi; itu tidak membuktikan file tersedia atau dapat dibaca. Test Koneksi menjalankan koneksi dari backend dan menjadi pemeriksaan nyata terhadap jaringan, izin baca file, sertifikat, dan konfigurasi aplikasi. UI menyebut **Path CA khusus diatur**, bukan menyatakan CA sudah berfungsi. Untuk SQL Server, operator memasang CA ke trust store sistem backend; admin tidak mengisi field CA. Jika hasil menunjukkan `database_tls_failed`, minta operator/DBA memeriksa rantai CA, hostname/sertifikat, trust store, dan port sebelum mengganti username/password.

### Hal yang sering salah dipahami

- **Field CA privat bukan upload**: field hanya ditampilkan pada mode `verify` untuk engine yang mendukungnya. Isinya path di server backend. Tanpa akses server, minta operator memasang file dan memberikan path; untuk CA yang sudah dipercaya server, biarkan kosong.
- **`verify` tanpa CA bukan berarti tanpa verifikasi**: backend memakai trust store sistem.
- **CA hanya relevan pada mode `verify`**: UI menghapus dan tidak mengirim CA saat mode diganti ke `require` atau `disable`; backend menolak kombinasi yang tidak konsisten. `require` tetap tidak memeriksa identitas server.
- **SQL Server tidak memakai field CA**: CA harus ada di trust store OS server backend.
- **“Enkripsi tanpa verifikasi” bukan berarti aman**: trafik terenkripsi, tetapi backend tidak memastikan sertifikat server itu sah. Gunakan hanya jika risiko MITM sudah diterima secara sadar.
- **Test Koneksi bukan bukti hanya-baca**: hasil `permissions_ready`/`preflight_ready` tidak memeriksa daftar grant. Verifikasi `SELECT`-only di DBMS.
- **Tenant bukan pengganti izin role**: menghubungkan cabang tidak memberi atau membatasi tabel. Izin tabel/kolom diatur terpisah per role dan per sumber.
- **Satu sumber untuk banyak cabang belum aman**: runtime menolak bila tidak ada isolasi baris terverifikasi (lihat bagian C.6).

## Checklist sebelum menyerahkan ke pengguna

- [ ] DBA/pemilik data menyetujui sumber, schema, dan tabel/view yang dibaca.
- [ ] Akun khusus baca-saja, tanpa hak tulis/DDL/administrasi, dan tidak memakai kredensial personal.
- [ ] Uji dilakukan dari **backend** ke host/port yang benar, bukan hanya dari laptop admin.
- [ ] Test Koneksi berhasil dan grants `SELECT`-only diverifikasi langsung di DBMS.
- [ ] Skema/snapshot introspeksi memuat objek yang disetujui; izin aplikasi tidak dijadikan pengganti grants DB.
- [ ] Perusahaan dan cabang aktif, serta cabang terhubung ke sumber yang benar.
- [ ] Satu koneksi per cabang; koneksi bersama tanpa row-scope terverifikasi akan ditolak runtime.
- [ ] Role per sumber disetel dan pemilik data menyetujui tabel/kolom yang bisa dianalisis.
- [ ] Satu pertanyaan yang diizinkan diuji dan hasilnya dibandingkan dengan query acuan; akses di luar izin diuji secara negatif.
- [ ] Pemilik rotasi password, masa berlaku akun, dan prosedur pencabutan diketahui.

## Rotasi, perubahan, dan pencabutan

- Buat/rotasi kredensial di server sumber dahulu, lalu perbarui entri registry. Saat edit, password kosong berarti mempertahankan password tersimpan; jangan mengira password sudah dirotasi jika kolom dibiarkan kosong.
- Perubahan host, database, username/password, engine, schema, atau TLS adalah perubahan sumber yang perlu diuji ulang dan dapat memerlukan refresh skema.
- Menonaktifkan sumber registry menghentikan penggunaannya, tetapi pemetaan cabang tetap tersimpan. Hapus entri registry hanya setelah semua cabang dilepas; API menolak penghapusan sumber yang masih dipakai.
- Saat pencabutan, cabut/nonaktifkan login pada server sumber dan nonaktifkan sumber di registry. Verifikasi tidak ada pemetaan atau kredensial lain yang masih aktif.
- Password terenkripsi bergantung pada `FERNET_KEY`. Jaga key melalui secret management dan backup terpisah yang aman; kehilangan key dapat membuat kredensial tersimpan tidak dapat didekripsi.

## Checklist sebelum menyatakan siap dipakai

- [ ] DBA menyetujui sumber, schema, dan tabel/view yang dibaca.
- [ ] Akun khusus, tanpa hak tulis/DDL/administrasi, tidak berbagi kredensial personal.
- [ ] Host aplikasi dibatasi jaringan dan TLS sesuai kebijakan.
- [ ] Koneksi registry mengarah ke database/schema yang benar; tidak ada rahasia di log atau Git.
- [ ] Uji koneksi dan introspeksi berhasil; daftar objek cocok dengan persetujuan.
- [ ] Pemetaan cabang/perusahaan serta izin role per sumber diperiksa oleh admin.
- [ ] Query positif dan penolakan di luar izin telah diuji tanpa menyentuh data yang tidak diizinkan.
- [ ] Pemilik rotasi, masa berlaku, dan prosedur pencabutan diketahui.

## Referensi implementasi

- `backend/app/routers/admin/db_connections.py`: CRUD registry, enkripsi kredensial, status, uji koneksi.
- `backend/app/services/database_source.py`: engine, port/schema default, dan opsi TLS.
- `backend/app/services/tenant_pool.py`: pintu koneksi tenant dan dekripsi password.
- `backend/app/services/source_probe.py`: pemeriksaan koneksi/sumber.
- `docs/DUKUNGAN-MULTI-DATABASE.md`: status engine dan batas pengujian lintas database; cocokkan dengan kode/progres terbaru.
