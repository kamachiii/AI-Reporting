# Rencana perbaikan terpadu

> Disetujui pengguna 2026-12-02 beserta keputusan K1-K6 sesuai kolom usulan. Status per fase ada di
> `STATUS.md`, bukti per item di `PROGRES-IMPLEMENTASI.md` (fase 1 §3gg dan fase 2 §3gh kini di `archive/PROGRES-ARSIP-REVIEW-FASE-1-3.md`).

Sumber digabung tanpa duplikat: **AR** = evaluasi arsitektur, **CR** = code review, **TD** = audit utang teknis, **TS** = strategi testing. Hasilnya 62 item. Effort: S < 1 hari, M 1–5 hari, L > 1 minggu.

## Keputusan (semua usulan disetujui pengguna 2026-12-02)

| # | Keputusan | Usulan saya |
|---|---|---|
| K1 | "Putuskan koneksi" cabang (1.5): soft delete atau hapus permanen dengan konfirmasi? | Soft delete; hapus permanen hanya oleh admin root setelah ekspor |
| K2 | TLS default koneksi tenant (1.13): `verify` bisa memutus koneksi lokal yang belum TLS | `verify` sebagai default, koneksi lokal docker diberi `disable` eksplisit |
| K3 | Fitur training pgvector (2.9) yang tidak dibaca chat | Hapus beserta rutenya, alasan dicatat di snapshot |
| K4 | Role kustom baru default `unrestricted` (3.19) | Default tolak, sampai kategori diberikan |
| K5 | Dependency baru: `pytest-cov` (dev) dan `vitest` + Testing Library (dev frontend) | Setuju keduanya, hanya untuk dev |
| K6 | Redis: dibuang atau dipakai untuk rate limit (3.9)? | Dipertahankan untuk 3.9 |

## Fase 1: critical, keamanan, dan bug (wajib)

| ID | Item (sumber) | Dependensi | Effort | Risiko perbaikan | Verifikasi |
|---|---|---|---|---|---|
| 1.1 | Admin perusahaan bisa reset password atau nonaktifkan akun lintas perusahaan dan delegasi platform (CR-C1) | – | S | Rendah: alur akun multi-perusahaan pindah ke admin platform | Tes berparameter: user A+B, delegasi, root → 403/404. Tes perusahaan lama tetap hijau |
| 1.2 | Bukti putaran sebelumnya dibaca tanpa cek pemilik (CR-H1) | – | S | Rendah | Tes: ID percakapan milik orang lain → `None`. Tanya-lanjut perbandingan milik sendiri tetap jalan |
| 1.3 | Placeholder JWT lolos cek startup (CR-H2) | – | S | Rendah: env berplaceholder sengaja gagal start | Tes config untuk tiap placeholder di repo → galat. `.env` lokal tetap boot |
| 1.4 | Agent memakai `POC_*` (kunci cadangan, model/base_url hardcode) dan `sys.exit` di request (TD-1) | – | S | Rendah: env yang hanya punya kunci di variabel env akan galat, sesuai aturan | Tes kunci kosong → galat provider terstruktur, worker tetap hidup. `grep POC_ app/` kosong kecuali harness |
| 1.5 | Putuskan koneksi cabang menghapus golden set, KB, dan kuota (CR-H3) | K1 | S–M | Sedang: semantik UI berubah | Tes integrasi: putuskan → `eval_cases` dan KB utuh, sambung ulang berfungsi |
| 1.6 | `tenants.db_connection_id` tanpa FK, CASCADE membuang katalog dan izin (CR-H4) | 1.5, 2.1 | M | Sedang: baris yatim lama menggagalkan migrasi, jadi perlu query pra-cek | Migrasi naik/turun. Hapus koneksi yang dipakai tenant atau katalog → ditolak |
| 1.7 | Kuota mengagregasi seluruh riwayat di bawah kunci baris (CR-H6) | – | S | Rendah | EXPLAIN memakai rentang indeks. Angka kuota sebelum dan sesudah sama di data lokal |
| 1.8 | Kolom kode/nomor diformat sebagai angka (CR-H9) | – | S | Rendah | Tes formatter: `"0012345"` di `kode_part` tetap utuh, kolom uang tetap Rp |
| 1.9 | `executeTemplateItem` tanpa abort dan timeout (CR-H11) | – | S | Rendah | Tes: config axios menerima AbortSignal asli dan timeout |
| 1.10 | Galat database saat memuat riwayat ditelan menjadi "tanpa konteks" (CR-M7) | – | S | Rendah | Tes: pool melempar galat → respons kegagalan teknis, bukan topik baru |
| 1.11 | Timeout dalam sama dengan luar: tab parsial hilang, audit tanpa SQL (CR-M8) | – | M | Sedang: perilaku timeout berubah | Tes tab lambat palsu → hasil parsial plus audit memuat SQL terakhir |
| 1.12 | Kunci API dan password tersimpan bisa dikirim ke host atau `base_url` baru (CR-M1) | – | S | Rendah | Tes: ganti `base_url` tanpa kunci baru → 400 |
| 1.13 | TLS tenant default `prefer` (CR-M2) | K2 | S | Sedang: koneksi tanpa TLS putus | Tes opsi `'{}'` → `verify`. Koneksi lokal TST_01 tetap tersambung |
| 1.14 | Login: enumerasi user (tanpa bcrypt untuk user tak dikenal, pesan 403 khusus akun nonaktif) (CR-M3) | – | S | Rendah | Tes: user tak dikenal dan akun nonaktif → 401 yang sama |
| 1.15 | JWT tidak bisa dicabut setelah ganti password (CR-M5) | 2.1 | S–M | Sedang: semua sesi lama logout sekali | Tes: ganti password → token lama 401 |
| 1.16 | Race: katalog (edit, sahkan, hapus), admin terakhir, admin dua tingkat (CR-M11, M12) | 2.1 | S–M | Rendah | Tes integrasi `asyncio.gather` dua penulisan → hasil konsisten, tidak 500 |
| 1.17 | Katalog fase 4: kolom per role salah tempel, filter bisa dilewati lewat tabel fisik, prompt tanpa daftar kolom, alias/quoted, gagal muat diam-diam (CR-H7, H8, M9) | – (wajib sebelum flag dinyalakan) | M | Sedang | Tes per kasus. Bukti angka katalog vs acuan diulang. Gerbang menolak `SUM(hjakhir) FROM untt_penjualan` tanpa filter |
| 1.18 | Docker: Postgres dan Redis terbuka di `0.0.0.0` dengan kredensial default (CR-L) | – | S | Rendah | `docker compose ps` → port bind ke 127.0.0.1, Redis menolak tanpa password |
| 1.19 | Akun Postgres tenant tidak dicek superuser/tulis; identifier f-string di `schema_introspector` (CR-L) | – | S | Rendah | Tes probe: akun superuser → ditolak. Tes nama tabel dengan `"` → di-quote |

## Fase 2: quick wins

| ID | Item (sumber) | Dependensi | Effort | Risiko | Verifikasi |
|---|---|---|---|---|---|
| 2.1 | CI: service Postgres, `-m integration`, `npm test` (TD-3, TS) | – | S | Rendah | Run CI hijau, terlihat tes integrasi dan frontend berjalan |
| 2.2 | Indeks `messages`, `conversations`, `audit_logs` (CR-H5) | 2.1 | S | Rendah | Migrasi naik/turun. EXPLAIN riwayat chat memakai indeks |
| 2.3 | Pool core tanpa timeout, DSN memakai password mentah (CR-M15) | – | S | Rendah | Tes password ber-`@`/`%` tersambung. Query macet dipotong timeout |
| 2.4 | Batas 500 → `MAX_LIMIT` (TD-4, CR-L) | – | S | Rendah | `grep` angka 500 di jalur hasil kosong. Tes penanda "terpotong" tetap jalan |
| 2.5 | Satu helper audit; tindakan istimewa diaudit dalam transaksi (TD-5, CR-L) | 2.1 | S–M | Rendah | Tes: audit gagal → aksi istimewa dibatalkan. 6 salinan `_audit` hilang |
| 2.6 | Konfigurasi: sinkron `settings` dan `.env.example`; `katalog_runtime_enabled` masuk autouse fixture (TD-8, TS) | 1.4 | S | Rendah | Tes: setiap field `settings` ada di `.env.example`. Suite lulus dengan `.env` berflag aktif |
| 2.7 | Requirements dev/prod dipisah, buang `psycopg2` dan `pytest` dari prod, tambah constraints/lock (TD-11) | K6 | S | Rendah | Instal bersih dari lock, suite hijau |
| 2.8 | Rollback migrasi yang hilang (001–004, 034, 035) (TD-7) | 2.1 | S–M | Rendah | CI menjalankan naik → turun → naik |
| 2.9 | Fitur training palsu dan kode mati (TD-12, CR-L) | K3 | S | Rendah: snapshot rute diperbarui dengan alasan | Snapshot dan inventaris hijau. Tidak ada rujukan tersisa |
| 2.10 | Readme dan dokumen basi (SQL Memory, Tier); AGENTS menunjuk ringkasan status, bukan PROGRES 838 KB (TD-13) | – | S | Rendah | `grep` istilah yang sudah dihapus di Readme dan docs aktif kosong |
| 2.11 | Frontend: 401 di stream dan reload ganda, parser SSE, hapus percakapan saat streaming, `encodeURIComponent`, token dibuang dari `user_data` (CR-M17, M21, M18-parsial, L) | – | S per item | Rendah | Tes unit parser (CRLF, multi-baris, frame akhir). Tes 401 → logout sekali |
| 2.12 | Lazy-load recharts dan tab admin (CR-M20) | – | S | Rendah | `npm run build`: chunk awal dan admin mengecil, tanpa galat |
| 2.13 | `/docs` dan `/openapi.json` ditutup di produksi; prompt katalog diberi batas karakter (CR-L) | – | S | Rendah | Tes: `ENV=production` → 404. Tes batas prompt |
| 2.14 | Tes `sleep` nyata diganti jam palsu (TS) | – | S–M | Rendah | 10 run berturut-turut stabil |

## Fase 3: refactor menengah

| ID | Item (sumber) | Dependensi | Effort | Risiko | Verifikasi |
|---|---|---|---|---|---|
| 3.1 | Runner migrasi: splitter yang benar, checksum, skema dasar dalam transaksi (TD-7) | 2.1, 2.8 | M | Sedang: database lama ditandai "applied" | Instalasi baru dari nol lewat `init_db` tanpa langkah manual. Ubah migrasi lama → ditolak |
| 3.2 | Upgrade sqlglot 26 → 30 (TD-9) | 2.1, 3.5 | M | **Tinggi**: semantik verifier | Seluruh regresi verifier izinkan/tolak hijau. Golden set A/B tanpa penurunan |
| 3.3 | Upgrade openai, uvicorn, pydantic, dan lainnya (TD-11) | 2.1, 2.7 | M | Sedang | Suite plus smoke chat hidup |
| 3.4 | Audit 37 galat yang ditelan di luar 1.10 (TD-6) | 1.10 | M | Sedang | Tes per jalur: galat → kegagalan teknis |
| 3.5 | Matriks otorisasi lengkap: aktor × aksi, wajib untuk endpoint baru (TS-L2) | 2.1, 1.1, 1.2 | M | Rendah | Tes gagal bila ada rute tanpa baris matriks |
| 3.6 | Integrasi database nyata untuk SQL router; pool palsu pencocok string diganti bertahap (TS-L1) | 2.1 | M, dicicil | Rendah | Daftar SQL router yang sudah dieksekusi tes integrasi bergerak menuju 100% |
| 3.7 | Eval jadi job latar, hasil disimpan per kasus, kunci per cabang (CR-H12) | 2.1 | M | Sedang | Kuota habis di tengah run → kasus yang selesai tetap tersimpan. Run ganda ditolak |
| 3.8 | `tenant_pool` menutup pool di luar lock global (CR-H13) | – | M | Sedang | Tes: koneksi bocor di satu tenant tidak memblokir `get_pool` tenant lain |
| 3.9 | Rate limit dan konkurensi di Redis, login per IP dan per user, IP proxy tepercaya (CR-M6, M3) | K6 | M | Sedang | Tes dua worker berbagi batas. Lockout tidak bisa dipicu lewat IP proxy |
| 3.10 | Satu formatter angka frontend plus tes render (CR-H10, TD-14) | K5 | M | Sedang | Nilai yang sama identik di tabel, blok, KPI, dan grafik |
| 3.11 | Fokus modal admin (CR-M19) | 3.10 (tes render) | M | Sedang | Tes: Tab terkurung di dialog, fokus kembali ke pemicu |
| 3.12 | Tes dilepas dari patch nama lama dan `poc_vanna` (TD-10) | 2.1 | M | Sedang | Re-ekspor engine bisa dihapus tanpa tes merah |
| 3.13 | Tes pipeline dengan rekaman model (L3) dan angka-cocok katalog (L4) (TS) | 3.12, 1.17, 2.1 | M | Rendah | 10–15 kasus golden set jalan offline secara deterministik |
| 3.14 | Dimensi dataset, dataset servis detail, `hitung_metrik`, label "metrik resmi" vs "analisis bebas" (AR) | 1.17, provider pulih | M | Sedang | Bukti total sebelum dan sesudah join sama. A/B golden set: ranking naik dari 13%, kategori lain tidak turun |
| 3.15 | Exception handler terpusat menggantikan 47 try/except (TD-16) | 3.4 | S–M | Rendah | Bentuk galat seragam, snapshot respons galat |
| 3.16 | `/chat/explain` hanya menerima `query_id` milik sendiri (CR-L) | 1.2 | M | Sedang: kontrak frontend berubah | Tes: `rows` dari klien diabaikan, `query_id` orang lain → 404 |
| 3.17 | Riwayat dan state dimuat sekali; cache katalog per versi (CR-M10) | 3.12 | M | Sedang | Hitungan query core per request turun; respons identik |
| 3.18 | Lease dicek saat `patch_state` (CR-L) | – | S | Rendah | Tes: lease kedaluwarsa → tulis ditolak |
| 3.19 | Role baru default tolak (CR-M4) | K4 | S–M | Sedang: role lama perlu backfill | Tes matriks: role baru tanpa kategori tidak bisa query |
| 3.20 | Golden set minimal 10 kasus per kategori; pemantau latensi model di kesehatan run (AR, TS) | – | M | Rendah | Rentang antar putaran menyempit. Run lambat ditandai "diragukan" |

## Fase 4: refactor besar / ditunda

| ID | Item (sumber) | Dependensi | Effort | Risiko | Verifikasi |
|---|---|---|---|---|---|
| 4.1 | Pecah `_jalankan_mode_vanna_sdk` (960 baris) dan `bangun_agent` (869) per tahap (TD-18) | 3.12, 3.13 | L, satu tahap per sprint | Tinggi | Tes rekaman (3.13) dan golden set identik sebelum dan sesudah |
| 4.2 | Aturan skema DMS dikeluarkan dari 15 modul ke katalog; gerbang makna dipersempit (fase 5 rancangan) (TD-19, AR) | 3.14, 3.13 | L, per domain | Tinggi | A/B per domain tanpa penurunan kategori. Penolakan gerbang `intent` turun |
| 4.3 | Lapisan service dan transaksi untuk router (TD-17) | 3.6 | L, dicicil | Sedang | Router tanpa SQL langsung, tes integrasi hijau |
| 4.4 | Pecah komponen raksasa (`AssistantAnswerCard` 1.717 baris, `RolePerusahaanTab`, `KategoriTab`) | 3.10 | L | Sedang | Tes render setara, tampilan tidak berubah |
| 4.5 | Token di cookie HttpOnly plus CSRF (CR-M18) | 1.15, 3.9 | L | Tinggi: alur auth berubah total | E2E login, logout, kedaluwarsa. Token tidak ada di localStorage |
| 4.6 | Provider AI cadangan (AR) | keputusan bisnis | M–L | Sedang | Simulasi provider mati → chat tetap jalan dengan label |
| 4.7 | Templat katalog lintas sumber (AR) | 3.14 | M | Rendah | Salin katalog ke sumber berskema sama, validasi otomatis lulus |
| 4.8 | PROGRES dipecah menjadi status ringkas plus arsip (TD-13) | 2.10 | M | Rendah | Status di bawah 50 KB |
| 4.9 | Warna hard-coded diganti token tema, dicicil (CR-L) | – | M | Rendah | `grep bg-white`/hex di komponen turun ke nol |

## Urutan eksekusi dan aturan main

1. **Fase 1 tanpa dependensi lebih dulu:** 1.1–1.4, 1.7–1.10, 1.12, 1.14, 1.18, 1.19. Bersamaan dengan 2.1 (CI Postgres), karena 1.6, 1.15, dan 1.16 baru bisa diverifikasi dengan database nyata.
2. **Lalu sisa fase 1:** 1.5 dan 1.13 (setelah K1/K2), 1.6, 1.11, 1.15–1.17.
3. **Fase 2** bisa dicicil di sela fase 1, karena semuanya kecil dan independen kecuali yang bergantung pada 2.1.
4. **Fase 3** mulai setelah CI Postgres stabil. Item yang butuh LLM (3.2 A/B, 3.14) menunggu provider pulih.
5. **Fase 4** dicicil satu potong per sprint bersama fitur. Tidak ada big-bang.

Aturan per item:
- Setiap bug mendapat tes regresi dulu (merah), baru diperbaiki (hijau).
- Tiga gerbang kontrak wajib hijau.
- Perubahan prompt, KB, atau tool wajib A/B golden set.
- Snapshot dan inventaris hanya diubah dengan alasan tertulis.
- Satu commit per item logis, hanya bila Anda minta.
