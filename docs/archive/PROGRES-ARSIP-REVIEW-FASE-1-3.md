# Arsip progres rencana perbaikan review (§3gg s.d. §3gu)

> Arsip dari `docs/PROGRES-IMPLEMENTASI.md` (dipindah apa adanya pada 2026-12-03, review 4.8).
> Fase 1 dan 2 serta batch 1-13 fase 3 dari `RENCANA-PERBAIKAN-REVIEW.md` (§3gr s.d. §3gu dipindah 2026-12-04).
> Riwayat, bukan acuan runtime: cocokkan dengan kode aktif sebelum mengikuti isinya.

## 3gg. Perbaikan review fase 1: keamanan dan bug (2026-12-02, commit 828dbc6)

Sumber: gabungan temuan `/engineering:architecture`, `code-review`, `tech-debt`, `testing-strategy`. Pengguna
menyetujui seluruh rencana beserta keputusan K1-K6.

**Diperbaiki (akar masalah, lalu perbaikan).**
- 1.1: admin perusahaan bisa mengganti password/email/status akun yang juga admin root, admin platform, atau memegang
  peran di perusahaan lain. `perusahaan.py` kini memeriksa lingkup akun (403).
- 1.2: `_bukti_putaran_sebelumnya` membaca percakapan tanpa memeriksa pemilik (IDOR). Query kini mensyaratkan
  `c.user_id` dan `c.branch_code`.
- 1.3: secret JWT placeholder dari `.env.example`/README lolos validasi. Ditambah `periksa_secret_jwt`: kosong,
  penanda placeholder, kurang dari 32 karakter, atau kurang dari 12 karakter unik ditolak saat startup.
- 1.4: agent memakai cadangan env POC (model/base_url tertanam) dan `sys.exit` bila konfigurasi kurang. Kini
  `konfigurasi_llm` memakai konfigurasi web apa adanya atau melempar `AIConfigError`. Statement timeout satu sumber
  dengan `settings`.
- 1.5 (K1): memutus cabang menjalankan `DELETE FROM tenants`, sehingga KB, kuota, dan langganan hilang. Migrasi 044
  menambah `diputus_pada/diputus_oleh`:
  - putus = soft delete;
  - sambung ulang memulihkan baris lama;
  - `DELETE /admin/tenants/{kode}/permanen` khusus admin root, hanya untuk tenant yang sudah diputus, dan
    mengembalikan ekspor baris;
  - tenant diputus tidak dihitung sebagai pemakai bersama DB (jadi cabang lain tidak ikut diblokir), tidak muncul di
    daftar tenant/kuota, dan tidak bisa diaktifkan lewat toggle status.
  - **Snapshot rute ditambah satu rute** (alasan: hapus permanen tenant).
- 1.6: `tenants.db_connection_id` tanpa FK. Migrasi 046 menambah FK `ON DELETE RESTRICT` beserta indeks. Balapan
  hapus registry dipetakan ke 400.
- 1.7: kueri kuota memindai seluruh riwayat `ai_usage_calls` cabang. WHERE kini dibatasi jendela siklus dan bulan
  (EXPLAIN memakai `ai_usage_branch_day`).
- 1.8: kolom kode/nomor dan string berawalan nol diformat sebagai angka ("001234" menjadi "1.234"). Ditambah
  `utils/kolomKode.js`; kolom agregat dan uang tetap angka.
- 1.9: `executeTemplateItem` men-destrukturisasi `run(signal, timeoutMs)` sebagai objek, sehingga axios tanpa timeout
  dan tanpa signal. Diperbaiki; template berjalan dibatalkan saat komponen ditutup.
- 1.10: riwayat percakapan dan bukti putaran menelan galat DB menjadi "kosong". Galat DB kini naik; hanya JSON lama
  yang rusak yang dilewati.
- 1.11: agent diberi timeout penuh, padahal anggaran luar lebih dulu habis, dan audit timeout tanpa SQL. Ditambah
  `sisa_waktu` dari tenggat permintaan; audit timeout menyimpan `sql_terakhir`. Fanout multi-tab dengan hasil
  parsial **belum** dikerjakan.
- 1.12: kunci AI atau password DB tersimpan bisa diarahkan ke host baru tanpa diisi ulang. Kunci hanya dipakai
  untuk tujuan yang sama. Mengubah host/port/engine wajib mengisi ulang password.
- 1.13 (K2): opsi koneksi kosong membuat asyncpg memakai mode `prefer` (tanpa verifikasi, bisa turun ke plaintext).
  `opsi_ssl_postgres` kini selalu diterapkan dengan default `verify`. Migrasi 045 memberi `disable` eksplisit hanya
  untuk host lokal.
- 1.14: login membocorkan keberadaan akun (urutan cek dan waktu bcrypt). Kini hash tiruan dipakai dan pesan 401
  seragam; status nonaktif baru disebut setelah password benar.
- 1.15: token lama tetap berlaku setelah password diganti. Migrasi 047 menambah `users.token_version` dan klaim `tv`
  di JWT, diperiksa di 4 penjaga plus `/auth/me`. Versi naik saat ganti password atau penonaktifan.
- 1.16, race condition:
  - admin terakhir dikunci `FOR UPDATE` dalam transaksi yang sama dengan perubahan;
  - delegasi dua tingkat mengunci baris user dan kini juga menolak admin root/platform diangkat jadi admin perusahaan
    (arah ini sebelumnya tidak diperiksa);
  - suntingan katalog bersyarat versi lama;
  - pengesahan mengunci metrik + dataset selama validasi.
- 1.18: Postgres dan Redis terbuka di semua antarmuka. Port kini diikat ke 127.0.0.1. Password Redis opt-in lewat
  `REDIS_PASSWORD`.
- 1.19: probe tidak mendeteksi akun superuser atau berizin tulis. Kini dilaporkan (`account_requirement=select_only`).
  Sampel introspeksi mengutip nama tabel dengan escape.

**Migrasi** 044-047 beserta rollback terpisah sudah diterapkan ke core lokal (`dms_pg`) dan dicatat di
`_migrations`. Migrasi 046 diuji dua kali (idempotent), dan FK menolak hapus registry yang masih dipakai.

**Bukti.**
- Backend:
  - compileall exit 0;
  - suite penuh 3326 lulus, 11 skip;
  - `pytest -m contract` 594 lulus;
  - snapshot rute + inventaris 5 lulus.
- Tes baru:
  - `test_wilayah_admin` (tambahan), `test_cross_turn_comparison_summary` (tambahan);
  - `test_secret_jwt`, `test_konfigurasi_llm_agen`, `test_riwayat_gagal_bukan_kosong`, `test_sisa_waktu_agen`;
  - `test_kredensial_tujuan_tetap`, `test_login_tanpa_enumerasi`, `test_kuota_rentang_waktu`;
  - `test_tenant_soft_delete`, `test_tls_default_verify`, `test_probe_hak_akun`, `test_token_version`;
  - `test_katalog_balapan`, `test_admin_dua_tingkat` (tambahan).
- Frontend: `npm test` 424 lulus (termasuk `kolomKode.test.js`). Lint 0 error, 4 warning lama di berkas yang tidak
  disentuh. Build sukses.
- Uji nyata lokal:
  - token akun uji ditolak 401 di `/auth/me` dan `/chat/branches` setelah versinya dinaikkan (versi dipulihkan);
  - pool ke id 17 tetap tersambung dengan `disable`;
  - probe id 17 melaporkan superuser;
  - SQL soft delete, FK, dan kunci katalog divalidasi dalam transaksi yang di-rollback;
  - Redis dengan `REDIS_PASSWORD` menolak tanpa AUTH.

**Batas dan tindak lanjut.**
- **Koneksi remote id 20 dan 23 (opsi kosong) kini wajib verifikasi sertifikat.** Bila servernya tidak punya
  sertifikat tepercaya, chat cabang itu gagal TLS sampai admin memilih Require, atau Verify dengan CA.
- Container Docker belum dibuat ulang, jadi perubahan binding port berlaku setelah `docker compose up -d`.
- Akun DB tenant lokal masih superuser (dilaporkan probe, tidak diubah).
- CI Postgres (2.1) belum dibuat: integrasi diuji ke Postgres lokal, bukan di CI.
- Belum dikerjakan:
  - 1.17 (celah katalog runtime; butuh A/B LLM);
  - fanout parsial 1.11;
  - Fase 2-4.

## 3gh. Perbaikan review fase 2: fondasi CI, migrasi, konfigurasi, frontend, docs (2026-12-02)

Lanjutan rencana yang disetujui (§3gg). Status ringkas kini ada di `docs/STATUS.md`.

**Dikerjakan (akar masalah, lalu perbaikan).**
- 2.1: CI tidak menjalankan tes integrasi maupun `npm test`. Ditambah:
  - job `backend-integration` (service `pgvector/pgvector:pg15`, `init_db` dua kali, `pytest -m integration`);
  - langkah `npm test`;
  - secret JWT acak per run (placeholder lama ditolak `periksa_secret_jwt`);
  - instal dari `requirements-dev.txt -c constraints.txt`.
  `init_db` dari nol gagal di migrasi 036 karena parser memecah titik koma di dalam literal. Diganti `pecah_sql`,
  yang memahami kutip, identifier, komentar, dan dollar quoting. Ditambah `test_init_db_pecah_sql` dan
  `test_fase1_integrasi` (8 tes dalam transaksi yang di-rollback).
- 2.2: riwayat chat dan audit tanpa indeks. Migrasi 048 menambah 5 indeks; EXPLAIN memakai indeks itu.
- 2.3: pool core tanpa timeout, dan DSN rusak bila password memuat `@`/`%`. `opsi_koneksi_core()` kini memakai
  argumen terpisah dengan `CORE_DB_CONNECT_TIMEOUT`/`CORE_DB_COMMAND_TIMEOUT`.
- 2.4: angka 500 tersebar di jalur hasil. Satu sumber: `batas_hasil.MAX_LIMIT = settings.query_row_cap`.
- 2.5: enam salinan `_audit`, dan tindakan istimewa tetap jalan walau audit gagal. Kini `catat_admin` (best-effort)
  dan `catat_admin_wajib` (dalam transaksi, gagal berarti aksi batal) untuk delegasi dan hapus permanen tenant.
- 2.6: `.env.example` tidak sinkron dengan `settings`. Disinkronkan dan dijaga `test_env_example_sinkron`. Flag
  runtime dipatok di fixture autouse.
- 2.7: `pytest` dan `psycopg2` ada di requirements produksi. Dipisah menjadi `requirements.txt`,
  `requirements-dev.txt` (+ pytest-cov), `requirements-poc.txt`, dan `constraints.txt`.
- 2.8: migrasi 001-004, 034, dan 035 tanpa rollback. Rollback ditulis jujur:
  - 001: akun nonaktif kembali bisa login;
  - 002: gagal bila ada log dengan user terhapus;
  - 003: kredensial disalin balik dari registry;
  - 004: bagian data tidak bisa dibalik;
  - 034: tanpa aksi;
  - 035: baris `tolak` dihapus.
  Ditambah `scripts/uji_siklus_migrasi.py` (naik, turun semua, naik; hanya DB lokal yang disebut eksplisit) dan
  `test_migrasi_punya_rollback`. CI menjalankan siklus itu.
- 2.9 (K3): "latih AI" menyimpan vektor ke `tenant_vector_kb`, tetapi tidak ada jalur runtime yang membacanya, dan
  `sentence_transformers` tidak ada di requirements. Dihapus:
  - `vanna_pgvector.py`, `routers/admin/vanna_training.py`, dan `POST /chat/train`;
  - skrip sekali jalan `partition_kb_scope.py` dan `review_kb_examples.py`;
  - langkah vektor di `seed_kb_3s.py`;
  - tes terkait.
  **Snapshot rute berkurang 6 rute** (alasan K3). Prefix `/chat/train` dan `/admin/vanna/` ditambahkan ke daftar
  rute yang tidak boleh kembali. Tabel `tenant_vector_kb` dan migrasi 013 dibiarkan (tidak menghapus data).
- 2.10: Readme masih memuat SQL Memory, latih pgvector, password `admin123`, 10 tabel, dan struktur lama. Bagian
  itu ditulis ulang dari kode. Indeks docs punya 4 tautan ke berkas yang tidak ada; diperbaiki dan dokumen aktif
  yang belum terdaftar ditambahkan. Ditambah `docs/STATUS.md`; AGENTS kini menunjuk ke sana.
- 2.11: frontend:
  - 401 di stream `fetch` tidak mengakhiri sesi (tidak lewat interceptor axios);
  - 401 paralel memuat ulang berkali-kali;
  - parser SSE hanya mengenal LF dan baris `data: ` pertama;
  - path tanpa `encodeURIComponent`;
  - token disalin ke `user_data`;
  - percakapan aktif bisa dihapus saat jawaban masih berjalan.
  Ditambah `utils/sesi.js` (sekali muat ulang) dan `utils/sseParser.js` (CRLF/CR, banyak baris `data`, flush akhir).
  Sesi lama dibersihkan dari salinan token saat aplikasi dimuat. Hapus percakapan aktif atau hapus semua ditolak
  selama memproses.
- 2.12: semua tab admin ikut di chunk `AdminLayout` (684 kB). Tab kini `lazy`; `AdminLayout` 16 kB, dan recharts
  hanya dimuat bersama tab yang memakainya.
- 2.13: `/docs`, `/redoc`, dan `/openapi.json` selalu terbuka. Kini tertutup kecuali `API_DOCS_ENABLED=true`
  (default kode false, `.env.example` true untuk lokal). Prompt katalog diberi batas total
  `MAKS_KARAKTER_PROMPT=12000` dengan catatan jumlah dataset yang tidak dimuat. Di bawah batas, prompt identik
  dengan sebelumnya, dan katalog runtime masih di belakang flag mati, jadi A/B golden set belum diperlukan.
- 2.14: tes gateway tak terjangkau benar-benar menyambung ke port tertutup (~2,6 detik di Windows), dan tes worker
  thread bergantung pada durasi `sleep(0.1)`. Diganti galat koneksi tiruan dan `threading.Event`. 10 run berturut
  tes waktu: 50 lulus setiap kali.

**Migrasi** 048 diterapkan ke `ai-dms` dan `ci_uji`. Siklus naik-turun-naik 47 migrasi lulus dua kali di `ci_uji`.

**Bukti.**
- Backend:
  - compileall exit 0; impor 130 modul;
  - `pytest -m contract` 595 lulus;
  - suite penuh 3423 lulus, 10 skip;
  - integrasi di `ci_uji` 9 lulus, 12 skip (butuh DB tenant).
- Frontend: `npm test` 435 lulus. Lint 0 error, 4 warning lama (`AdminLayout.jsx:85`, `RolePerusahaanTab.jsx`) di
  baris yang tidak disentuh. Build sukses.
- Uji nyata lokal (backend dimulai ulang):
  - `/docs`, `/openapi.json`, `/redoc`, `/chat/train`, `/admin/vanna/items` 404; `/health` 200;
  - login akun uji: `user_data` tanpa `access_token`;
  - token dirusak lalu bertanya: sesi diakhiri dengan pesan "Sesi kamu sudah berakhir". 401 tertangkap di
    `/chat/runtime-config` sebelum stream, jadi penjaga 401 di dalam stream baru terbukti lewat kode.

**Batas dan tindak lanjut.**
- CI baru belum pernah jalan di GitHub (belum di-push).
- `backend/.env` lokal tidak diubah. Swagger lokal perlu `API_DOCS_ENABLED=true`.
- 2.9 hanya menghapus fitur latih; penyisiran kode mati lain belum dilakukan.
- Rollback 002/004 tidak dapat membalik data; rollback 003 menghapus kolom registry tambahan.
- Belum dikerjakan: fase 3 dan 4, serta tertunda dari fase 1 (1.11 fanout parsial, 1.17).

## 3gi. Perbaikan review fase 3, batch 1: 3.18, 3.19, 3.16, 3.8, 3.1 (2026-12-03)

Fase 2 di-commit sebagai `dce5672`. Rencana lengkap disimpan di `RENCANA-PERBAIKAN-REVIEW.md`.

- 3.18 `CoreConversationStore.patch_state`: setelah `acquire_lease`, tulisan hanya diterima bila token lease masih
  milik permintaan ini dan `processing_until > now()` (UPDATE bersyarat). Lease habis atau sudah diambil permintaan
  lain -> `NativeContextConflict`, konteks tidak ditimpa. Store tanpa lease (stream domain, tes) tetap memakai jalur
  lama. Di `_proses_native_chat`, kegagalan mencatat `last_failure` karena lease habis tidak lagi menutupi galat asli.
- 3.19 (K4): role kustom tanpa aturan untuk sumber mode lama default tolak (`source_mapping_missing`), menggantikan
  keputusan 2026-11-05 "belum diatur = semua tabel". Sumber mode kategori tetap memberi akses lewat pemberian
  kategori. Migrasi 049 mengisi aturan eksplisit `unrestricted` untuk setiap pasangan role kustom x sumber yang sudah
  ada (ditandai `diisi_migrasi_049`, rollback hanya menghapus baris itu), jadi akses role lama tidak berubah. Role
  baru dan sumber baru setelah 049 tidak diisi otomatis: admin harus memberi aturan atau kategori. `GET
  /admin/roles/{role}/sources/{id}` melaporkan `is_mapped` dan `permission_mode: null` bila belum diatur. Tes kontrak
  `test_custom_role_wajib_mapping_database_eksplisit` diubah sengaja mengikuti K4 (bukan dihapus).
- 3.16 `/chat/explain`: wajib `query_id` (opsional `conversation_id`, `tab_id`). Pertanyaan, SQL, dan baris diambil
  dari jawaban tersimpan lewat `load_owned_answer` (cek pemilik dan cabang, sama dengan ekspor Excel). `question`,
  `sql`, `rows` dari klien diabaikan. Milik orang lain -> 404 tanpa memanggil model. Frontend mengirim `query_id`.
  Catatan: `allow_explain` selalu false di engine saat ini, jadi tombol tidak tampil; perubahan terutama menutup API.
- 3.8 `tenant_pool`: lock global hanya menjaga dict cache. Pembuatan pool memakai lock per sumber, penutupan pool
  di luar lock dengan batas tunggu 5 detik (lalu diteruskan di latar tanpa memutus query). `close_all` juga dibatasi.
  Dua tes regresi gagal pada kode lama dan lulus pada kode baru.
- 3.1 `init_db.run_migrations`: kolom `_migrations.checksum` (SHA-256, akhir baris dinormalkan). Migrasi yang sudah
  diterapkan lalu diubah -> `MigrasiBerubah` sebelum migrasi lain jalan. Catatan lama tanpa checksum diisi. Skema
  dasar dijalankan dalam satu transaksi.

**Migrasi lokal.** `init_db` di `ai-dms` (backup otomatis di `backend/backups/`) mencatat checksum 43 migrasi lama dan
menerapkan 036, 037, 040, 041 yang ternyata belum pernah diterapkan di core lokal, plus 049. `ci_uji` juga diperbarui.

**Bukti.**
- Backend: compileall exit 0; suite penuh 3440 lulus, 11 skip; `pytest -m contract` 599 lulus; snapshot rute dan
  inventaris kontrak hijau (inventaris: modul kontrak baru `test_chat_explain_milik_sendiri`, hitungan naik saja).
- Integrasi di `ci_uji`: 12 lulus, 12 skip (`tests/test_fase3_integrasi.py`: lease nyata, role default tolak, checksum).
- Database baru dari nol (`ci_baru`, dihapus setelahnya): `init_db` dua kali tanpa langkah manual, 48/48 migrasi
  bercatatan checksum, siklus naik-turun-naik lulus.
- Frontend: `npm test` 435 lulus, lint 0 error (4 warning lama), build sukses.
- Backend lokal boot setelah migrasi: `/health` 200, `/docs` 404, `/chat/explain` tanpa token 403.

**Batas.** Belum ada uji klik di UI untuk 3.16 (tombol tidak tampil) maupun pembuatan role baru lewat UI. Sisa fase 3:
3.3-3.7, 3.9-3.13, 3.15, 3.17, 3.20. Menunggu provider: 3.2 (A/B), 3.13 (butuh 1.17), 3.14.

## 3gj. Perbaikan review fase 3, batch 2: 3.4, 3.5, 3.9 (2026-12-03)

Batch 1 di-commit sebagai `777ab25`.

- 3.4 audit galat yang ditelan. Pemindaian AST: 131 handler `except Exception` tanpa raise, 94 tanpa log. Mayoritas
  adalah fallback parser sqlglot yang sudah fail-closed (verifier/gerbang menolak, atau "bukti tidak tersedia")
  atau kosmetik (ukuran prompt, progres UI). Yang diperbaiki:
  - `source_from_tenant` dan `_sc_berperan`: snapshot skema rusak (JSON tidak valid / bukan objek) dulu menjadi
    galat mentah atau skema kosong diam-diam. Kini `SqlGuardError` "Snapshot skema sumber rusak; refresh skema
    diperlukan", jalur kegagalan teknis yang sama dengan snapshot basi.
  - `pratinjau_aktivasi`: izin lama yang gagal dibaca dulu tampil sebagai "semua tabel". Kini `lama_tidak_terbaca`
    true, jumlah lama 0, dan dicatat di log.
  - Enam pemeriksaan makna `result_shape_guard` yang melewati SQL tak teranalisis kini mencatat peringatan
    (`_lewati`). Putusan tidak berubah (gerbang sintaks/keamanan tetap berwenang), jadi tidak perlu A/B.
  - `chat_pipeline`: dua `pass` (baca ulang ID audit, perbarui waktu percakapan) kini dicatat.
  - Sengaja tidak diubah: fallback parser di `vanna_agen` (cek analitik bulanan fail-closed), `calendar_evidence`
    ("bukti tidak tersedia, bukan izin"), pemeriksa yang mengembalikan pesan tolak saat parse gagal.
- 3.5 matriks otorisasi: `tests/snapshots/matriks_otorisasi.txt` mencatat guard tiap rute (151 rute: 73 admin,
  38 platform, 14 company, 21 user, 1 token, 4 publik). `tests/test_matriks_otorisasi.py` (kontrak) gagal bila rute
  tanpa baris, baris tanpa rute, guard berubah, atau rute publik di luar daftar. 147 rute terlindung dipanggil tanpa
  token dan wajib 401/403 tanpa menyentuh database. Ini matriks tingkat guard; pembatasan cakupan di dalam handler
  (perusahaan/cabang) tetap diuji tes masing-masing.
- 3.9 batas laju (K6): `app/services/batas_laju.py` memakai Redis (INCR+EXPIRE jendela tetap, dibagi antar worker).
  Redis tidak tersedia -> penghitung memori per proses dan peringatan di log, chat/login tetap jalan.
  - Chat: `cek_rate_limit` kini async (empat pemanggil di `chat.py`).
  - Login: tiga penghitung gagal: username+IP 5/60 detik, IP 30/60 detik, username 20/15 menit. Konsekuensi yang
    diterima: penyerang bisa menahan login satu akun paling lama 15 menit.
  - `TRUSTED_PROXY_IPS`: `X-Forwarded-For` hanya dibaca bila koneksi langsung berasal dari proxy tepercaya, dari
    kanan, melewati alamat proxy. Tanpa nilai, header diabaikan (tidak bisa dipalsukan).
  - `RATE_LIMIT_BACKEND` (default redis). `conftest` memaksa memory supaya tes tidak berbagi penghitung dengan Redis lokal.

**Bukti.**
- Backend: compileall exit 0; suite penuh 3600 lulus, 10 skip; `pytest -m contract` 749 lulus; snapshot rute dan
  inventaris hijau (modul kontrak baru `test_matriks_otorisasi`).
- Integrasi `ci_uji` + Redis lokal: 13 lulus, 12 skip (tambah: INCR atomik 10 paralel, dua klien melihat hitungan sama).
- Uji nyata lokal (backend dimulai ulang): 6 login gagal untuk username tak dikenal -> 401 x5 lalu 429; kunci
  `rl:login:*` ada di Redis `dms_redis`.

**Batas.** Frontend tidak berubah di batch ini. 3.7 (eval sebagai job latar) belum: butuh migrasi status run,
API status, dan UI polling, dikerjakan sebagai batch tersendiri.

## 3gk. Perbaikan review fase 3, batch 3: 3.7 eval golden set sebagai job latar (2026-12-03)

Batch 2 di-commit sebagai `125f305`.

**Akar masalah (CR-H12).** `POST /eval-run` menjalankan seluruh kasus di dalam satu permintaan HTTP (frontend
menunggu sampai 20 menit) dan baru menyimpan run di akhir. Kuota token habis, timeout, atau server berhenti di
tengah run membuang semua kasus yang sudah dijawab. Dua admin juga bisa menjalankan run ganda di cabang yang sama.

**Perubahan.**
- Migrasi `050_eval_run_latar.sql` (dan rollback): `eval_runs.status` (`berjalan`/`selesai`/`terhenti`/`gagal`,
  bawaan `selesai` untuk run lama), `rencana_total`, `alasan_berhenti`, `diperbarui_at`, `selesai_at`, dan indeks
  unik parsial `uq_eval_runs_satu_berjalan (tenant_id) WHERE status='berjalan'`, jadi kuncinya berlaku lintas worker.
- `app/services/eval_job.py`:
  - `mulai_run` membebaskan run `berjalan` yang tidak bergerak lebih dari 15 menit (worker mati) menjadi
    `terhenti`/`tidak_sah`, lalu menyisipkan baris `berjalan`. Pelanggaran indeks unik menjadi `RunSedangBerjalan(run_id)`.
  - `jalankan_run_latar` menyimpan tiap kasus lewat hook `saat_kasus` di `eval_runner.jalankan_eval`, lalu menutup run:
    - selesai normal: `selesai`, kesehatan dari `nilai_kesehatan_run`;
    - `KuotaTokenHabis` atau `ChatCleanupError`: `terhenti`;
    - task dibatalkan saat server berhenti: `terhenti` (penutupan di-shield), lalu pembatalan diteruskan;
    - galat lain: `terhenti` bila ada kasus tersimpan, `gagal` bila belum ada. Pesan hanya memuat nama kelas galat.
  - Run `terhenti`/`gagal` selalu berkesehatan `tidak_sah`, jadi tidak pernah terbaca sebagai akurasi.
- `routers/admin/eval.py`: `POST /eval-run` memvalidasi tenant, entitlement, dan penguji secara sinkron, lalu
  menjadwalkan job dan mengembalikan 202 `{run_id, status:'berjalan', ...}`. Run ganda -> 409 `{message, run_id}`.
  Audit "run-start" dicatat saat mulai, audit akhir dicatat oleh job. Daftar dan rincian run memuat `status`,
  `rencana_total`, `alasan_berhenti`, `diperbarui_at` (run sebelum migrasi tetap terbaca sebagai `selesai`).
- Frontend:
  - `api.runEval` kini POST singkat.
  - `EvaluasiTab` memantau run lewat `getEvalRun` tiap 3 detik dan menampilkan "n dari rencana kasus" beserta durasi.
  - Run berjalan yang dimulai dari tab lain atau sebelum muat ulang ikut dipantau. Pada 409, tab memantau run yang
    sedang berjalan.
  - Navigasi tidak lagi ditahan selama run (job tetap jalan di server); form kasus yang terisi tetap menahan.
  - `utils/evaluasi.infoRun`: label Berjalan/Terhenti/Gagal (dengan alasan) menggantikan label kesehatan pada run
    yang belum selesai. Run seperti itu tidak menjadi "run sah terakhir".

**Bukti.**
- Tes unit `test_eval_job.py` (5):
  - kuota habis setelah 2 kasus -> keduanya tersimpan, status `terhenti`;
  - selesai normal dinilai `sah`;
  - galat sebelum kasus pertama -> `gagal`, tanpa pesan internal, audit tetap dicatat;
  - pembatalan -> `terhenti` dengan kasus tersimpan;
  - run kedua -> `RunSedangBerjalan` setelah pembersihan run macet.
- Integrasi `ci_uji` (`test_fase3_integrasi`, DB nyata):
  - indeks unik menolak run kedua;
  - kemajuan tersimpan (total 1, rencana 4, berjalan);
  - run yang tidak bergerak 1 jam dibebaskan menjadi `terhenti`/`tidak_sah` saat run baru diminta.
  - Integrasi fase 3: 5 lulus.
- Migrasi 050 diterapkan lewat init_db ke `ci_uji` dan `ai-dms` lokal (backup `backups/ai-dms_20261203_092209.sql`).
  Siklus naik-turun-naik 49 migrasi lulus di `ci_uji`.
- Uji nyata lokal (backend dimulai ulang, cabang TST_01, penguji user_jkt, `batas=2`, AI hidup):
  - POST 202 dalam 0,49 detik;
  - POST kedua 409 dengan `run_id` run berjalan;
  - polling: `berjalan` 0 -> `berjalan` 1 dari 2 -> `selesai` 2 dari 2, kesehatan `sah`;
  - daftar run menampilkan status yang sama.
- Frontend: `npm test` 438 lulus (tambah 3 untuk status run), lint 0 galat dan 4 peringatan lama, build berhasil.
- Backend: compileall exit 0; suite penuh 3608 lulus, 10 skip; `pytest -m contract` 749 lulus; snapshot rute, inventaris kontrak, dan matriks otorisasi 154 lulus (rute tidak bertambah, hanya kode status menjadi 202).

**Batas.**
- Job berjalan di dalam proses API (asyncio task), tanpa antrean terpisah. Bila worker mati keras, run tertinggal
  `berjalan` sampai 15 menit tanpa kemajuan, lalu dibebaskan saat run berikutnya diminta.
- Run yang terhenti tidak dilanjutkan otomatis; admin menjalankan run baru.
- UI polling belum dilihat langsung di browser: login lokal memakai password bootstrap dari `.env` yang tidak dibuka.
  Alurnya dicakup lint, tes util, dan uji API nyata di atas.

## 3gl. Perbaikan review fase 3, batch 4: 3.15 galat terpusat, 3.11 fokus modal admin (2026-12-03)

Batch 3 di-commit sebagai `8d01278`.

**3.15 galat tak terduga ditangani terpusat (TD-16).**
- Akar masalah:
  - 43 handler router admin membungkus badannya dengan `except Exception: logger.error(f"...{e}"); raise
    HTTPException(500, "Internal server error")`.
  - Lognya tanpa traceback, bentuknya diulang di sembilan berkas, dan handler tanpa `except HTTPException: raise`
    mengubah 404/400 yang dilempar di dalam try menjadi 500.
- `app/core/galat_terpusat.py` (`GalatTerpusatMiddleware`), middleware ASGI murni:
  - galat yang lolos dicatat sekali dengan traceback, metode, dan path;
  - klien menerima 500 `{"detail": "Internal server error"}`, tanpa isi galat;
  - dipasang di dalam `CORSMiddleware`, jadi respons 500 tetap membawa header CORS (handler `Exception` bawaan
    Starlette berjalan di luar CORS, sehingga browser melihat galat CORS);
  - bila respons sudah mulai dikirim (stream SSE), galat diteruskan apa adanya.
- 43 blok dilepas dengan skrip berbasis AST, hanya yang badannya sekadar logger lalu raise 500 dengan detail persis
  itu. `git diff -w` hanya berisi penghapusan (`try:`, `except HTTPException: raise`, handler generik); badan
  handler hanya di-dedent.
  - Berkas: `ai_configs`, `companies`, `db_connections`, `eval`, `global_kb`, `knowledge_base`, `roles`,
    `tenants`, dan `users` di `app/routers/admin/`.
- Sengaja tidak diubah:
  - handler yang bekerja dulu, misalnya memetakan duplikat menjadi 400 atau menulis audit kegagalan (tiga di `eval.py`);
  - handler dengan pesan khusus ("Gagal memuat perusahaan");
  - jalur chat, yang punya payload kegagalan sendiri.
- Dua tes disesuaikan, tanpa mengurangi yang dijaga. Audit gagal tetap menggagalkan aksi; galatnya kini menjadi
  500 seragam lewat middleware (`test_admin_dua_tingkat`) atau diteruskan dari handler (`test_tenant_soft_delete`).
- Tes kontrak baru `test_galat_terpusat.py` (5):
  - 500 seragam dengan header CORS, tanpa isi galat;
  - `HTTPException` tetap milik FastAPI;
  - galat setelah respons mulai tidak ditimpa;
  - urutan middleware di app utama;
  - ratchet AST: pola lama tidak boleh kembali di `app/routers` (terbukti mendeteksi 7 blok di versi lama
    `companies.py`).
- Inventaris kontrak diperbarui karena modul kontrak baru (jumlah naik).

**3.11 fokus modal admin (CR-M19).**
- Akar masalah: `ModalFrame` (dipakai 24 modal admin, termasuk dialog konfirmasi) tidak mengelola fokus. Tab
  keluar ke halaman di belakang dialog, dan setelah ditutup fokus hilang ke body.
- `src/utils/fokusModal.js` berisi logika murni: elemen fokus terlihat, fokus awal (`data-autofocus`/`autofocus`,
  elemen pertama, lalu panel), tujuan Tab/Shift+Tab, dan syarat pengembalian fokus.
- `ModalFrame`:
  - mencatat pemicu saat dibuka;
  - memindahkan fokus ke dialog setelah panel terpasang, tanpa merebut fokus dari anak yang memakai autoFocus;
  - mengurung Tab hanya di modal teratas (pemilih data di atas formulir tetap benar);
  - mengembalikan fokus ke pemicu saat ditutup atau dilepas, bila pemicu masih terpasang dan fokus belum pindah ke
    luar dialog;
  - panel diberi `tabIndex={-1}`.
- Tes `fokusModal.test.js` (5): kurungan Tab dua arah, fokus awal, pengembalian fokus, penyaringan elemen tidak
  terlihat, dan pemasangan di `ModalFrame`.

**Bukti.**
- Backend:
  - compileall exit 0;
  - suite penuh 3613 lulus, 10 skip;
  - `pytest -m contract` 754 lulus (+5);
  - snapshot rute, inventaris kontrak, dan matriks otorisasi 154 lulus (rute tidak berubah).
- Uji nyata lokal (backend dimulai ulang): 14 GET admin yang handlernya di-dedent menjawab 200 (ai-configs,
  branches, branches-with-tenants, companies, db-connections, global-kb items/stats, roles, roles/sources,
  tenants, users, eval-runs, eval-cases, knowledge-base cabang TST_01).
- Frontend: `npm test` 443 lulus (+5), lint 0 galat dan 4 peringatan lama, build berhasil.

**Batas.**
- Respons 500 nyata tidak dipicu di server lokal (butuh merusak dependensi); dicakup tes app dengan CORS sungguhan.
- Fokus modal belum dicoba tangan di browser: login lokal memakai password bootstrap dari `.env` yang tidak dibuka,
  dan memasang token sesi ke browser ditolak izin. Tidak ada jsdom/vitest di frontend, jadi tes fokus menguji logika
  murni dan pemasangannya, bukan perilaku DOM penuh.

## 3gm. Perbaikan review fase 3, batch 5: 3.10 formatter angka, 3.12 impor helper Vanna (2026-12-03)

Batch 4 di-commit sebagai `437bd0d`.

**3.10 satu formatter angka ringkas (CR-H10, TD-14).**
- Akar masalah: tiga rumus angka ringkas di satu kartu jawaban, sehingga nilai yang sama tampil berbeda.
  - Sumbu grafik (`formatCompactAxis`): 1 desimal, "Rp -1,2 jt".
  - Blok/KPI (`uangSingkat`): 2 desimal, "Rp -1,23 jt".
  - Ringkasan otomatis (`smartInsights`): `toFixed` tanpa pemisah ribuan, "-Rp 1,23 Juta".
- `src/utils/formatAngka.js` (`angkaID`, `nominalRingkas`) menjadi satu sumber:
  - bagian angka selalu maksimal 2 desimal format id-ID, minus sebelum "Rp" (sama dengan sel tabel);
  - satuan dipilih dari nilai mentah dan naik satu tingkat bila pembulatan mencapai 1.000 (999.995.000 menjadi
    "1 M", 996.000.000 tetap "996 jt");
  - gaya satuan pendek (jt, M, T) untuk blok, KPI, dan sumbu; panjang (Juta, Miliar, Triliun) untuk kalimat
    ringkasan, sesuai pembersih teks ringkasan yang sudah menulis satuan panjang;
  - "rb" hanya untuk label sumbu.
- Dipakai oleh `formatBlok.uangSingkat`/`angkaID` (re-ekspor agar pemanggil tidak berubah), `smartInsights`,
  sumbu `AssistantAnswerCard`, dan sumbu `GrafikBlok`.
- Sel tabel tetap memakai angka utuh (`exactNumbers.formatNumericCell`) karena sel adalah bukti, bukan label.
- Perubahan tampilan yang disengaja:
  - minus uang di blok/KPI menjadi "-Rp 2,5 jt" (dulu "Rp -2,5 jt");
  - sumbu grafik memakai 2 desimal (dulu 1).
  - Tidak ada perubahan prompt, KB, atau angka data, jadi tidak perlu A/B golden set.
- Tes `formatAngka.test.js` (6):
  - lima nilai uang (termasuk batas 999.995.000 dan triliun): angka identik di blok, ringkasan, dan sumbu;
  - gaya satuan, batas satuan, tanda minus, dan nilai di bawah satu juta;
  - pemeriksaan sumber bahwa ketiga pemakai tidak lagi menyimpan rumus sendiri.

**3.12 tes tidak lagi bergantung pada re-ekspor engine (TD-10).**
- Temuan: dari 30 nama helper yang diimpor engine, 28 dipakai engine sendiri, jadi patch tes pada
  `vanna_engine.<nama>` sah (patch di tempat pemakaian). Tidak ada modul helper yang mencari nama lewat engine saat
  runtime.
  - Masalahnya ada di 34 impor tes `from app.services.vanna_engine import <helper>` untuk memanggil helper langsung,
    dan dua re-ekspor murni (`_satu_nilai`, `_total_seluruh_baris`) yang hanya hidup karena `SIMBOL_INTI`
    inventaris kontrak menunjuk engine.
- Perubahan:
  - impor di 23 berkas tes dipindah ke modul pendefinisinya dengan skrip AST (objek fungsinya sama, perilaku
    tes tidak berubah);
  - dua re-ekspor murni dihapus;
  - komentar "re-ekspor" di engine diganti penjelasan bahwa nama itu dipakai engine;
  - `noqa F401` dilepas karena semua nama terpakai.
- `SIMBOL_INTI` di `test_contract_inventory.py` kini memeriksa `_selisih_antar_putaran`, `_total_seluruh_baris`,
  dan `_bukti_putaran_sebelumnya` di `vanna_perbandingan` (modul pendefinisi). Alasan: gerbang tetap sama ketat
  (simbol wajib ada dan callable) tetapi tidak lagi memaksa engine menyimpan re-ekspor.
- Tes kontrak baru `test_impor_helper_vanna.py` (2):
  - tidak ada impor helper lewat engine di `tests/`, `app/`, maupun `scripts/` (pada `HEAD` sebelumnya terdeteksi 34);
  - engine tidak menyimpan re-ekspor murni.
- `poc_vanna`: impor tes yang tersisa hanya `_gen_kb_context` (generator KB yang memang tinggal di `poc_vanna`)
  dan tes konfigurasi demo, jadi tidak diubah.

**Bukti.**
- Backend: compileall exit 0; suite penuh 3615 lulus, 10 skip; `pytest -m contract` 756 lulus (+2); snapshot rute, inventaris kontrak (modul baru `test_impor_helper_vanna`), dan matriks otorisasi 154 lulus.
- Frontend: `npm test` 449 lulus (+6), lint 0 galat dan 4 peringatan lama, build berhasil.

**Batas.** Tampilan angka belum dilihat langsung di browser (login lokal memakai password bootstrap dari `.env`
yang tidak dibuka). Kesamaan angka dibuktikan tes util atas fungsi yang dipakai komponen.

## 3gn. Perbaikan review fase 3, batch 6: 3.17 riwayat dan state dimuat sekali, cache katalog per versi (2026-12-03)

Batch 5 di-commit sebagai `9ec3f2f`.

**Akar masalah (CR-M10).** Satu permintaan chat native membaca hal yang sama berulang kali:
- kepemilikan percakapan dua kali;
- 12 pesan terakhir dua kali (pembungkus native, lalu jalur SDK);
- `store.load_state()` tiga kali, masing-masing dua query (otorisasi + baris), dengan `patch_state` di antaranya;
- katalog runtime (bila flag aktif) dibaca dan divalidasi ulang dengan sqlglot di setiap permintaan.

**Perubahan.**
- `CoreConversationStore`:
  - selama lease dipegang, state dibaca sekali lalu disimpan di `_state_cache`. Lease menjamin permintaan lain
    tidak menulis stream ini.
  - `patch_state` yang berhasil menerapkan patch ke salinan itu dengan aturan yang sama dengan `state || patch`
    PostgreSQL (gabung tingkat atas, nilai melewati serialisasi JSON yang sama, jadi tanggal menjadi teks seperti
    di DB).
  - Salinan dikembalikan dengan deepcopy. Cache dibuang saat lease diambil, dilepas, atau patch ditolak karena
    lease habis.
  - Tanpa lease, state selalu dibaca dari DB seperti sebelumnya.
- `vanna_engine`:
  - jalur native meneruskan riwayat yang sudah dimuat ke jalur SDK (`riwayat_awal`).
  - `_riwayat_milik` memakainya (salinan, karena jalur SDK menyisipkan entri) hanya bila store memegang lease
    untuk percakapan yang sama; selain itu kepemilikan dan riwayat dibaca dari DB.
  - Belum ada pesan yang ditulis di antara dua titik baca itu (pesan pengguna disimpan kemudian di jalur SDK),
    jadi isinya identik.
- Temuan saat mengerjakan: helper baru sempat tersisip di bawah dekorator `@source_for_chat` sehingga dekorator
  pindah dari `_jalankan_mode_vanna_sdk`. Suite lama tidak menangkapnya. Diperbaiki, dan kini dijaga tes
  `test_helper_riwayat_tidak_mengambil_dekorator_sumber_jalur_sdk`.
- `katalog_runtime.muat_katalog_runtime`:
  - hasil validasi disimpan per (sumber, dialek, sidik skema efektif, tanda versi katalog), LRU 64 entri;
  - tanda versi dibaca tiap permintaan dengan satu query (jumlah dan `updated_at` terakhir dataset/metrik
    sumber itu). Semua UPDATE dataset/metrik di `katalog_data.py` menyetel `updated_at` dan DELETE mengubah
    jumlah, jadi perubahan admin langsung berlaku;
  - skema efektif per role masuk kunci, jadi role berbeda tidak berbagi hasil;
  - galat baca tidak disimpan ke cache.

**Hitungan query core per permintaan chat native** (dihitung dari kode): berkurang 6, yaitu riwayat 1,
kepemilikan 1, dan dua `load_state` x 2 query. Katalog runtime (flag aktif): 3 query + validasi sqlglot menjadi
2 query tanpa validasi saat versi sama, dan 4 query saat katalog berubah.

**Bukti.**
- Tes `test_muat_sekali.py` (11):
  - state dibaca sekali selama lease dan sama dengan hasil serialisasi DB setelah patch (termasuk tanggal);
  - salinan tidak bisa mengubah cache;
  - tanpa lease dan setelah lease dilepas state dibaca ulang;
  - lease habis membuang cache;
  - riwayat native dipakai ulang tanpa query kepemilikan/riwayat;
  - tanpa lease, lease tidak dipegang, atau percakapan berbeda, riwayat dibaca dari DB;
  - percakapan bukan milik pengguna tidak memuat riwayat;
  - jalur native meneruskan riwayat ke jalur SDK;
  - dekorator tetap di jalur SDK.
- `test_katalog_runtime.py` (kontrak, 13 menjadi 18):
  - versi sama dibaca dari cache tanpa query dataset/metrik;
  - perubahan dan penghapusan admin langsung berlaku;
  - skema efektif dan sumber berbeda tidak berbagi;
  - cache dibatasi;
  - galat tanda versi tidak disimpan.
- Integrasi `ci_uji`: setelah beberapa patch (nested, null, tanggal), salinan lokal identik dengan kolom state
  hasil `state || patch` PostgreSQL. Integrasi fase 3: 6 lulus.
- Uji nyata lokal (backend dimulai ulang, user_jkt, TST_01, provider hidup, konteks native aktif):
  - "Berapa jumlah unit terjual tahun 2025?" menjawab 350;
  - lanjutan "kalau tahun 2024?" di percakapan yang sama menjawab 952;
  - SQL audit kedua giliran identik kecuali rentang tahun (`COUNT(DISTINCT nomor)`, batal/retur FALSE);
  - state tersimpan berisi `active_request` periode 2024 dengan metrik unit dan `last_operation` data.
- Backend: compileall exit 0; suite penuh 3632 lulus, 10 skip; `pytest -m contract` 761 lulus (+5); snapshot rute, inventaris kontrak (`test_katalog_runtime` 13 -> 18), dan matriks otorisasi 154 lulus.

**Batas.**
- Pengurangan query dihitung dari kode dan dibuktikan tes palsu, bukan diukur dengan pg_stat_statements.
- Cache katalog bersifat per proses (setiap worker membangun sendiri, tanda versi tetap diperiksa tiap permintaan).

## 3go. Perbaikan review fase 3, batch 7: 3.20 pemantau latensi di kesehatan run eval (2026-12-03)

Batch 6 di-commit sebagai `4bf6d90`.

**Akar masalah (AR, TS).** Status kesehatan run hanya melihat kegagalan teknis dan kegagalan pembuatan jawaban.
Run yang lulus tetapi banyak kasusnya berjalan mendekati batas waktu chat tetap berstatus "sah", padahal provider
yang lambat membuat hasil antar putaran tidak sebanding dan menandakan layanan sedang tidak stabil.

**Perubahan.**
- `eval_runner.py`:
  - `batas_lambat_detik()` = 20% dari `CHAT_REQUEST_TIMEOUT_SECONDS` (60 detik pada budget default 300), jadi
    ambang mengikuti konfigurasi, bukan angka tetap;
  - `nilai_kesehatan_run` menghitung kasus dengan `durasi_s` di atas atau sama dengan ambang. Bila jumlahnya mencapai
    `max(3, ceil(20% total))`, status "sah" atau "perhatian" turun menjadi "diragukan". Status "tidak_sah" tidak
    diubah (sudah lebih berat);
  - hasil penilaian membawa `lambat`, `batas_lambat`, `ambang_lambat_detik`, `median_durasi_s`, dan `penyebab`
    (daftar dari "teknis", "generasi", "latensi").
- `routers/admin/eval.py`: detail run mengembalikan `kesehatan_rincian` (subset penyebab dan angka di atas, dihitung
  ulang dari `detail` run; null bila detail kosong atau rusak). Tidak ada rute baru.
- Frontend: `teksLatensi` di `utils/evaluasi.js`, dan modal detail run menampilkan "Lambat: N kasus berjalan X detik
  atau lebih, median Y detik." hanya bila latensi menjadi penyebab. Arti status "Diragukan" kini menyebut run lambat.

**Ambang dan data nyata.** Run terakhir TST_01 memiliki median 4-8 detik dan maksimum 37,6 detik, jadi aturan ini
tidak mengubah status run lama.

**Bukti.**
- `test_kesehatan_run_eval.py` (29, +5): run lambat menjadi "diragukan" walau semua lulus, beberapa kasus lambat
  di bawah batas tidak menggeser status, "perhatian" turun menjadi "diragukan" sedangkan "tidak_sah" tetap, ambang
  ikut budget chat, kasus tanpa durasi tidak dihitung lambat.
- `test_eval_cases_api.py` (+1): `kesehatan_rincian` di detail run memuat penyebab latensi, jumlah, batas, ambang,
  dan median; detail rusak memberi null.
- Frontend `evaluasi.test.js` (+1): kalimat latensi, tanpa median, penyebab lain, dan rincian kosong.
- Backend: compileall exit 0; suite penuh 3638 lulus, 10 skip; `pytest -m contract` 761 lulus; snapshot rute, inventaris kontrak, dan matriks otorisasi 154 lulus (tidak ada rute baru).
- Frontend: `npm test` 450 lulus (+1), lint 0 galat dan 4 peringatan lama, build berhasil.

**Batas.**
- Separuh pertama 3.20 (golden set minimal 10 kasus per kategori) belum dikerjakan. TST_01 saat ini: angka 16,
  lanjutan 11, kategori lain 1-6 kasus. Kasus baru membutuhkan jawaban acuan yang disahkan pengguna (definisi
  bisnis), jadi tidak ditambahkan sepihak.
- Tampilan modal belum dilihat langsung di browser (login lokal memakai password dari `.env` yang tidak dibuka).

## 3gp. Perbaikan review fase 3, batch 8: 3.3 upgrade dependency, 3.6 SQL router diuji di skema nyata (2026-12-03)

Batch 7 di-commit sebagai `c90f4c5`.

**3.3 upgrade dependency (TD-11).**
- Naik (minor/patch, tanpa perubahan kode aplikasi):
  - openai 3.20.0 -> 3.62.2, anthropic 2.11.0 -> 2.16.0;
  - uvicorn 0.34.0 -> 0.55.0, fastapi 0.162.5 -> 0.165.0 (starlette tetap 1.10.0);
  - pydantic 2.10.6 -> 2.14.4 (pydantic_core 2.50.5), pydantic-settings 2.8.1 -> 2.16.3;
  - httpx 0.28.1 -> 0.29.0, asyncpg 0.30.0 -> 0.32.0, cryptography 50.0.2 -> 51.0.0, bcrypt 5.0.0 -> 5.1.0;
  - pyodbc 5.5.0, clickhouse-connect 1.14.0, email-validator 2.4.0, python-dotenv 1.2.4.
- Ditunda, dengan catatan di `requirements.txt`:
  - sqlglot 26 -> 30 (major): mengubah parser yang dipakai verifier SQL, jadi butuh regresi gerbang tersendiri
    (dan A/B bila hasil verifier berubah);
  - redis 5 -> 8 (major): perlu uji batas laju Redis tersendiri.
- `constraints.txt` dibuat ulang dari `pip freeze`. Selisihnya hanya 15 paket di atas, tanpa paket transitif baru.
  `pip check` bersih.
- Backend lokal sempat mengunci DLL lama (folder `~syncpg`, `~ryptography`, dan lain-lain di site-packages).
  Server dihentikan, folder sisa itu dihapus, versi baru diverifikasi lewat impor.

**3.6 SQL router di skema core nyata (TS-L1), cicilan pertama.**
- Akar masalah: tes router memakai pool palsu pencocok string, jadi kolom/tabel yang salah tetap lulus.
- `tests/test_sql_router_integrasi.py` mengumpulkan SQL `app/routers` lewat AST:
  - literal string;
  - f-string yang sisipannya hanya konstanta string modul (mis. `_KOLOM_CASE`);
  - docstring, potongan f-string, dan status perintah ("UPDATE 0") disaring.
- Tes integrasi: setiap SQL tersusun di-PREPARE pada core PostgreSQL. PostgreSQL mengurai, mencocokkan tabel/kolom,
  dan menyimpulkan tipe parameter tanpa menjalankan query. Transaksi selalu di-rollback.
- Cakupan saat ini: 165 dari 175 SQL router (94%) tersusun dan semuanya lolos di `ci_uji`.
  - Sisa 10 f-string menyisipkan klausa runtime: ai_quotas 1, audit_logs 2, delegasi 1, errors 2, eval 2,
    global_kb 2.
- Tes kontrak (ratchet) mengunci lantai 165 SQL tersusun dan `BATAS_DINAMIS` per berkas. Jumlah dinamis hanya
  boleh turun, dan bila turun batasnya wajib diperketat.
- Sebelum batas dipasang, pemindaian membuktikan pemeriksa menangkap galat nyata: potongan f-string yang belum
  lengkap ditolak PostgreSQL dengan `UndefinedColumnError` atau `PostgresSyntaxError`.

**Bukti.**
- Backend:
  - compileall exit 0;
  - suite penuh 3640 lulus, 10 skip (jumlah warning sama dengan sebelum upgrade, 2004);
  - `pytest -m contract` 762 lulus (+1);
  - snapshot rute, inventaris kontrak (modul baru `test_sql_router_integrasi`), dan matriks otorisasi 154 lulus;
  - integrasi `ci_uji` 16 lulus (+1), 12 skip (fixture audit gitignored dan tenant TST_01 tidak dijangkau dari
    `ci_uji`, sama seperti sebelumnya).
- Uji hidup setelah upgrade (backend dimulai ulang, user_jkt, TST_01, provider hidup):
  - REST dua giliran: "Berapa jumlah unit terjual tahun 2025?" menjawab 350 (10,7 detik), lanjutan
    "kalau tahun 2024?" menjawab 952 (6,1 detik). Hasil identik dengan uji 3.17 sebelum upgrade;
  - state native tersimpan dengan periode 2024, metrik unit;
  - SSE `/chat/query-stream`: 200 `text/event-stream`, data memuat 350.

**Batas.**
- Hanya provider yang dikonfigurasi lokal yang diuji hidup. Jalur `anthropic_llm` dengan SDK 2.16 hanya dibuktikan
  oleh tes unit.
- Konektor MySQL, SQL Server, dan ClickHouse (pyodbc, clickhouse-connect naik) tidak diuji terhadap server nyata
  karena tidak tersedia lokal.
- 3.6 belum mencakup SQL di `app/services` yang dipanggil router, dan 10 f-string dinamis di atas.

## 3gq. Perbaikan review fase 3, batch 9: 3.6 cicilan 2, seluruh SQL router dieksekusi tes integrasi (2026-12-03)

Batch 8 di-commit sebagai `65cb436`.

**Akar masalah.** Setelah cicilan 1, 10 f-string SQL router dengan sisipan runtime belum tercakup. Semuanya
klausa WHERE/SET/ORDER/LIMIT yang disusun dari filter, jadi tidak bisa di-PREPARE tanpa nilai runtime.

**Perubahan (hanya tes, tanpa perubahan kode aplikasi).**
- `tests/test_sql_router_integrasi.py` menjalankan endpoint asli dengan setiap kombinasi klausa pada core
  PostgreSQL, di transaksi yang di-rollback:
  - `get_core_pool` di modul app diganti pool yang meneruskan query ke koneksi uji (termasuk `acquire()`), jadi
    decorator audit admin ikut menulis ke transaksi yang sama;
  - audit_logs: tanpa filter; semua filter sekaligus (status, status hasil, kategori, provider, q, cabang,
    rentang tanggal); perusahaan + daftar cabang + periode bulan; periode custom; periode all; 7 kolom urut x
    naik/turun;
  - errors (4 status), delegasi (dengan dan tanpa perusahaan), global_kb (4 kombinasi kind/q);
  - eval runs: daftar dan rincian untuk setiap varian kolom `_VARIAN_KOLOM_RUN` (4 varian, termasuk jalur
    fallback instalasi lama), dengan run yang benar-benar dibaca kembali;
  - ai_quotas: UPDATE semua 10 kolom (termasuk cast `::numeric` USD; pemeriksa harga di-stub) lalu UPDATE satu
    kolom, nilai dibaca kembali dari tabel.
- Kontrak `test_setiap_sql_router_dinamis_punya_tes_endpoint` menggantikan batas "hanya boleh turun":
  `DINAMIS_TERUJI` harus sama persis dengan f-string dinamis yang ditemukan. SQL dinamis baru di router menggagalkan
  kontrak sampai tes endpointnya ditambahkan.
- Cakupan SQL router: 165 di-PREPARE + 10 dijalankan lewat endpoint = 175 dari 175.

**Bukti.**
- Uji mutasi sementara (dikembalikan dengan `git checkout`, berkas bersih sebelumnya): mengganti kolom urut
  global_kb menjadi `updated_atx` dan kolom urut audit `al.branch_codex` membuat 2 tes gagal dengan
  `UndefinedColumnError`.
- Backend: suite penuh 3647 lulus, 10 skip (termasuk integrasi pada core lokal); `pytest -m contract` 762 lulus;
  snapshot rute, inventaris kontrak (`test_sql_router_integrasi` 2 -> 6), dan matriks otorisasi 154 lulus;
  integrasi `ci_uji` 23 lulus (+7), 12 skip seperti sebelumnya.

**Batas.**
- Router lain yang memanggil SQL di `app/services` belum tercakup (lanjut di 4.3, lapisan service router).
- Endpoint dipanggil langsung sebagai fungsi, jadi validasi Query FastAPI tidak ikut. Hanya SQL yang diuji di
  sini; validasi parameter dicakup tes router yang ada.

## 3gr. Perbaikan review fase 3, batch 10: 1.11 fanout parsial saat tab lambat atau tertahan antrean (2026-12-03)

Batch 9 di-commit sebagai `de8babc`. Ini menutup sisa 1.11 dari fase 1 (§3gg: sisa waktu agen dan SQL terakhir
untuk jalur tunggal sudah dikerjakan; fanout parsial belum).

**Akar masalah (CR-M8), tiga celah di jalur fanout.**
- Tab fanout memakai margin yang sama dengan jalur tunggal (5 detik). Setelah tab terakhir berhenti tepat di
  tenggatnya, hasil semua tab masih harus disusun dan percakapan serta audit ditulis. Bila pembatalan luar menyala
  di tahap itu, tab yang sudah selesai ikut hilang.
- Antrean `VANNA_SEMAPHORE` (5 giliran untuk semua permintaan) tidak dibatasi waktu. Tab yang tidak kebagian giliran
  menahan `asyncio.gather` sampai pembatalan luar, jadi seluruh permintaan gagal walau tab lain sudah punya data.
- `sql_terakhir` di state permintaan ditulis bersama oleh semua tab paralel. Audit timeout luar hanya memuat SQL
  tab yang kebetulan menulis terakhir.

**Perubahan.**
- `chat_deadline.py`:
  - `MARGIN_FANOUT_DETIK = 10` untuk tab fanout (jalur tunggal tetap 5 detik);
  - ContextVar `bagian_permintaan` berisi id tab yang sedang berjalan. Setiap tab berjalan di task sendiri dengan
    salinan konteks, jadi nilainya tidak bocor ke tab lain.
- `vanna_engine._panggil_agent_tab`:
  - antre semaphore memakai `wait_for` dengan sisa tenggat fanout. Bila habis, tab menjadi
    `_tab_timeout_antrean` (status `TIMEOUT_ANTREAN`, failure `request_timeout` tahap `queue`, `sql_executed=False`,
    tanpa SQL), sehingga tab lain tampil sebagai hasil parsial dan audit mencatat jenis `timeout`;
  - timeout agent per tab memakai margin fanout;
  - semaphore dilepas di `finally` (tetap satu acquire/release per panggilan).
- `vanna_agen` (runner SQL): selain `sql_terakhir`, menulis `sql_terakhir_bagian[id_tab]` bila berjalan di tab fanout.
- `routers/chat._with_chat_budget`: audit timeout/batal luar menambah `sql_terakhir_bagian` bila lebih dari satu tab
  menjalankan SQL. `generated_sql` tetap SQL terakhir (kontrak lama tidak berubah).
- Tidak ada perubahan prompt, KB, tool, atau gerbang SQL, jadi tidak perlu A/B golden set.

**Bukti.**
- `test_sisa_waktu_agen.py` (4 -> 8):
  - semaphore satu giliran, tab pertama memegangnya 1,6 detik dengan sisa tenggat 1 detik: tab kedua tidak pernah
    memanggil agent, respons parsial memuat tab pertama (nilai 12), audit mencatat `timeout` untuk tab kedua dengan
    daftar SQL kosong;
  - tab lambat yang mengembalikan TIMEOUT: kedua tab menerima timeout dengan margin fanout, tab lain tampil (350),
    audit memuat SQL terakhir tab lambat;
  - dua task paralel menulis `sql_terakhir_bagian` tanpa saling timpa, dan ContextVar tidak bocor ke pemanggil;
  - audit timeout luar memuat `sql_terakhir_bagian` kedua tab dan `generated_sql` tetap SQL terakhir.
- Uji mutasi: dengan `vanna_engine.py` versi `HEAD`, 3 tes gagal (pemakaian margin, tab antrean, tab lambat). Setelah
  berkas baru dipulihkan semua lulus.
- Backend: compileall exit 0; suite penuh 3651 lulus, 10 skip; `pytest -m contract` 762 lulus; snapshot rute,
  inventaris kontrak, dan matriks otorisasi 154 lulus.
- Uji hidup (backend dimulai ulang, user_jkt, TST_01, provider hidup): "berikan laporan perbandingan servis 20000
  kilometer vs penjualan 2024" menjawab 200 dalam 11,1 detik, dua tab lengkap (servis 20k: 981 kunjungan; penjualan
  2024: 952 unit, sama dengan uji 3.17), tidak parsial. Audit memuat satu percobaan SQL per tab dan antre 0 ms.

**Batas.**
- Jalur timeout dibuktikan dengan agent palsu; timeout provider sungguhan tidak dipicu secara hidup.
- Margin 10 detik adalah perkiraan (penyusunan respons dan penulisan audit lokal jauh di bawah 1 detik), belum diukur
  di bawah beban produksi.

## 3gs. Perbaikan review batch 11: 1.17 celah katalog runtime sebelum flag dinyalakan (2026-12-03)

Batch 10 di-commit sebagai `10a8cd3`. Flag `KATALOG_RUNTIME_ENABLED` tetap default false. Perubahan ini syarat
sebelum flag boleh dinyalakan, dan baru berpengaruh saat katalog dimuat.

**Akar masalah dan perbaikan.**
- **CR-H7, kolom per role salah tempel.**
  - Akar masalah: nama kolom dataset dihitung ulang dari skema role. Bila role tidak melihat `p.kode`, maka `s.kode`
    mendapat nama `kode`, sehingga filter wajib dan metrik menempel ke kolom yang salah tanpa galat.
  - Perbaikan: `muat_katalog_runtime(..., skema_penuh=)` memvalidasi definisi terhadap skema penuh sumber, jadi nama
    kolom stabil untuk semua role. `_batasi_ke_role` lalu memproyeksikan hanya kolom yang terlihat role.
  - Dataset dibuang utuh bila tabel sumbernya, atau kolom yang dipakai definisi (filter wajib, kolom tanggal, dimensi,
    kondisi JOIN), tidak terlihat.
  - Engine mengirim `full_schema` bila role dibatasi. Kunci cache memuat sidik kedua skema.
- **CR-H8, filter wajib bisa dilewati lewat tabel fisik.**
  - Perbaikan: gerbang `periksa_tabel_sumber` dijalankan pada SQL tulisan model (sebelum perluasan) di
    `transform_args`, dengan gate `katalog`. Gerbang menolak bila SQL membaca kolom metrik dataset dari tabel sumbernya
    tanpa semua filter wajib sebagai konjungsi WHERE/ON. Alias tabel diabaikan; nama berskema dan CTE yang membaca
    tabel sumber tetap dihitung.
  - Penulisan filter lain yang setara (mis. `batal = FALSE`, yang membuang NULL) ditolak. Pesan penolakan
    mengarahkan model ke `FROM <kode_dataset>`.
  - Kolom non-metrik dari tabel yang sama (mis. `COUNT(nomor)` bila `nomor` bukan kolom metrik dataset itu) tidak
    ditolak.
- **CR-H8, gagal muat diam-diam.** Status muat (`dimuat`/`kosong`/`gagal_muat` beserta jenis galat, jumlah dataset,
  dan asal cache) disimpan di state permintaan. `tulis_audit` menambahkannya ke setiap audit permintaan itu.
- **CR-M9.**
  - Prompt kini mendaftar kolom dataset (maks 60), termasuk kolom berawalan alias seperti `s_kode`.
  - `perluas_rujukan` mempertahankan node alias utuh, termasuk quote dan daftar kolom `d(a, b)`.
  - Identifier ber-quote (`"penjualan_unit_valid"`) dianggap objek fisik dan tidak diperluas.

Gerbang baru hanya aktif bila katalog dimuat (flag on). Tidak ada perubahan prompt, tool, atau gerbang pada jalur
flag off yang dipakai sekarang. A/B golden set lengan B (flag on) tetap wajib sebelum flag dinyalakan (3.14).

**Bukti.**
- `test_katalog_runtime.py` (kontrak, 18 -> 40), satu tes per kasus:
  - nama kolom stabil saat kolom bentrok tersembunyi;
  - filter pada kolom bentrok yang tersembunyi membuang dataset (dulu menempel ke `s.kode`);
  - kolom JOIN, tanggal, atau dimensi tersembunyi membuang dataset;
  - 5 bentuk bypass ditolak, termasuk `SELECT SUM(hjakhir) FROM untt_penjualan`, nama berskema, CTE, dan
    `batal = FALSE`;
  - 5 bentuk sah diizinkan (lewat dataset, filter lengkap, kolom bukan metrik, tabel lain, SQL rusak diserahkan ke
    verifier);
  - daftar kolom dan batasnya di prompt; alias kolom dan quote alias dipertahankan; identifier ber-quote tidak
    diperluas;
  - status gagal/berhasil/cache tercatat dan masuk audit;
  - agen memanggil gerbang pada SQL model, dan engine mengirim skema penuh.
- Angka katalog vs acuan diulang terhadap tenant lokal TST_01 (sumber 17, transaksi baca-saja, katalog nyata 4 dataset
  dan 9 metrik disahkan). Query acuan ditulis tangan mengikuti `METRIK-RESMI.md`.
  - **9/9 identik**, mis. omzet penjualan 2,61239990E+12, unit terjual 13.093, nilai faktur servis 133.929.093.948,
    WO 138.055, sisa piutang 2.843.312.907.
  - Semua 9 bypass tabel fisik ditolak gerbang, dan versi dengan filter lengkap lolos.
  - Tanpa gerbang angka salah, mis. omzet 2,80232390E+12 (+7%), unit 14.045, sisa piutang 256.658.063.737 (90 kali
    lipat karena piutang lunas ikut terhitung).
- Backend:
  - compileall exit 0; suite penuh 3673 lulus, 10 skip;
  - `pytest -m contract` 784 lulus (+22);
  - snapshot rute, inventaris kontrak (`test_katalog_runtime` 18 -> 40), dan matriks otorisasi 154 lulus.
- Uji hidup setelah restart (flag mengikuti `.env` lokal): dua giliran 350 lalu 952, sama dengan sebelumnya.

**Batas.**
- Lengan B A/B golden set (flag on) belum dijalankan; itu bagian 3.14.
- Gerbang memeriksa kesamaan sintaksis filter, bukan kesetaraan logika. Penulisan setara yang berbeda ditolak (aman,
  tetapi bisa menambah satu putaran model).

## 3gt. Perbaikan review fase 3, batch 12: 3.13 tes pipeline golden set offline (L3/L4) (2026-12-03)

Batch 11 di-commit sebagai `18632b0`. Tidak ada perubahan kode aplikasi, prompt, tool, KB, atau gerbang SQL. Batch ini
hanya menambah alat rekam, rekaman, dan tes.

**Masalah.** Golden set hanya bisa dijalankan lewat provider dan tenant hidup. Perubahan pada jalur SQL, verifier, atau
penyaji jawaban baru ketahuan di run eval manual yang memakan kuota. Tes unit memakai mock yang tidak membuktikan
pipeline utuh.

**Yang ditambahkan.**
- `backend/tests/rekaman_pipeline.py`:
  - serialisasi bertanda tipe (decimal, date, datetime, record, dll.);
  - `PoolRekam`/`PoolPutar` untuk query tenant (fetch/fetchrow/fetchval/execute/prepare), dengan kunci teks SQL
    ternormalisasi dan argumen;
  - `buat_llm_rekam`/`buat_llm_putar` untuk respons model.
  - Saat putar ulang, SQL yang tidak terekam langsung gagal (`QueryTidakTerekam`), dan permintaan model melebihi
    rekaman juga gagal (`ResponsModelHabis`).
- `backend/scripts/rekam_pipeline_golden.py`:
  - merekam kasus lewat jalur eval produksi (`eval_runner._proses_satu_case` -> engine Vanna) dengan provider dan
    tenant lokal;
  - konteks native dimatikan selama merekam;
  - `ai_config` disanitasi (API key diganti penanda), password sumber tidak disimpan;
  - KB runtime disimpan sebagai jumlah dan sha256 saja;
  - skema dipangkas ke tabel yang disebut SQL atau respons model;
  - hasil SQL acuan (`sql_harapan`) dijalankan baca-saja dan disimpan untuk L4.
- `backend/tests/fixtures/rekaman_pipeline/`: 15 kasus TST_01, total 956 KB, isinya hanya nama kolom dan angka.
  - Kategori: angka 8, ranking, batal, kosong, tren, perbandingan, pembelian, master.
  - Status eval saat direkam: 9 semantik, 3 gagal (21, 27, 30), 3 pelanggaran (23, 28, 40).
  - Kasus gagal dan pelanggaran tetap disimpan sebagai regresi perilaku L3.
- `backend/tests/test_pipeline_rekaman.py`:
  - rekaman tersedia (minimal 10) dan bebas kredensial;
  - L3: `vanna_agen.jalankan_satu` asli (prompt, registry tool, verifier, eksekusi, pemilihan hasil, penyaji) diputar
    ulang dengan status, SQL final, kolom, baris, dan hitungan verifier identik, serta semua respons model terpakai;
  - L4: baris hasil setara dengan SQL acuan menurut `eval_runner.hasil_cocok`, untuk 9 kasus yang lulus eval.

**Temuan saat membangun.** Kasus 27 gagal diputar ulang: agent meminta respons model ketiga.
- Akar masalah: respons `data_answer` model merujuk `result_id` (`r_<uuid4>`) yang dibuat acak per eksekusi
  `run_sql`. Saat putar ulang ID itu tidak ada, jawaban ditolak, dan agent meminta model lagi.
- Ini bukan nondeterminisme KB: diuji dengan KB penuh maupun kosong, hasilnya sama.
- Perbaikan pada pemutar (bukan aplikasi): `_petakan_id_hasil` memetakan ID hasil rekaman ke ID hasil putar ulang yang
  terlihat di request, berpasangan menurut urutan kemunculan.

**Bukti.**
- `test_pipeline_rekaman.py`: 25 lulus, 6 skip (L4 untuk 6 kasus yang tidak lulus eval saat direkam), 3,7 detik tanpa
  provider dan database.
- Backend:
  - compileall exit 0;
  - suite penuh 3698 lulus, 16 skip;
  - `pytest -m contract` 784 lulus;
  - snapshot rute, inventaris kontrak, dan matriks otorisasi 154 lulus.

**Batas.**
- Putar ulang memakai KB kosong, jadi rekaman tidak membuktikan isi KB tenant.
- Kasus lanjutan (konteks native) tidak direkam.
- Rekaman membekukan respons model, jadi tes ini menangkap perubahan pipeline, bukan perubahan perilaku model. A/B
  golden set hidup tetap wajib untuk perubahan prompt/tool/KB.
- Perubahan disengaja pada SQL atau penyaji jawaban mengharuskan rekam ulang dengan skrip, dan selisihnya dijelaskan
  di PROGRES.

## 3gu. Perbaikan review fase 3, batch 13: 3.2 upgrade sqlglot 26.3.0 -> 30.36.0 (2026-12-03)

Batch 12 di-commit sebagai `8bdb431`. sqlglot dipakai verifier SQL (gerbang keamanan), bukti ringkasan, metadata
kolom, dan katalog. Upgrade ini menargetkan perilaku yang sama persis dengan sqlglot 26, bukan perilaku baru.

**Temuan: perbedaan sqlglot 30 yang menggeser makna tanpa galat.** Setelah `pip install`, 480 tes gagal. Hampir
semua jalur memakai try/except, jadi tanpa tes perubahan ini akan lolos diam-diam (metadata hilang, ringkasan
ditolak, atau gerbang melonggar).
1. **Kunci argumen AST berganti nama:** `from` -> `from_`, `with` -> `with_` (`sql_guard`, `katalog_definisi`,
   `previous_result_context`, `jawaban_agen`, `result_shape_guard`).
2. **`Scope.union_scopes` menjadi `set_operation_scopes`** (5 modul bukti).
3. **`lineage()` mewajibkan `schema`.** Selain itu, tanpa skema ia menolak GROUP BY/ORDER BY/HAVING yang merujuk
   alias proyeksi, dan dengan `sources=` daun lineage menjadi `Placeholder` alih-alih tabel fisik. Nama node juga
   mempertahankan quote sumber (`models."nama"`).
   - Semua pemanggil kini lewat `app/services/sqlglot_kompat.lineage`, yang memulihkan perilaku 26:
     - `schema=None`;
     - ulang dengan rujukan alias diperluas;
     - `sources` dipasang sebagai CTE;
     - nama node tanpa quote yang tidak perlu.
4. **Negasi predikat (temuan keamanan makna).** `a IS NOT NULL`, `a NOT LIKE`, `a NOT ILIKE` kini di-parse sebagai
   node positif dengan `negate=True`, bukan `Not(...)`.
   - Terbukti: tanpa normalisasi, `d.nama_tasklist NOT ILIKE '%20K%'` diterima gerbang bentuk sebagai pembatas paket
     20K.
   - Perbaikan: parser sqlglot dibungkus sekali (`pasang_normalisasi_parser`, dipasang di `app/__init__.py`, paket
     baru), supaya setiap parse menghasilkan bentuk `Not(...)` lama. Generator pun mencetak SQL final yang sama
     (`NOT x IS NULL`).
5. **Fungsi peringkat dan fungsi bernama.**
   - RANK/DENSE_RANK/REPLACE kini kelas sendiri. Profil menilainya dengan nama yang sama seperti sebelumnya:
     `_nama_fungsi_bertipe` di `sql_guard`, `fungsi_peringkat` di bukti ringkasan. Aturan `RANK()` tanpa argumen
     tetap berlaku.
   - sqlglot 30 juga memetakan nama yang dulu Anonymous ke kelas yang sudah diizinkan profil. Daftarnya dibangkitkan
     dengan membandingkan `Parser.FUNCTIONS` kedua versi:
     - Postgres: MAKE_DATE, BTRIM;
     - MySQL: CURDATE, CURTIME, MID;
     - T-SQL: DATEDIFF_BIG;
     - ClickHouse: toStartOf*, trim*, `and()`/`or()`.
   - Menerimanya berarti membuka kosakata tanpa revisi profil, dan untuk ClickHouse merender `toStartOfMonth` menjadi
     `dateTrunc`. Dialek platform (`native_sql_dialect`: `PlatformPostgres`, `PlatformMySQL`,
     `PlatformClickHouse`, plus `PlatformTSQL` yang sudah ada) membuang pemetaan itu. Nama tetap Anonymous dengan
     ejaan asli dan dinilai profil seperti sebelumnya.

**Diferensial verifier (bukti utama).** 2606 SQL sukses unik dari `audit_logs` (6 cabang: Postgres, SQL Server,
ClickHouse) diverifikasi dua kali secara offline:
- kode `8bdb431` + sqlglot 26.3.0, lewat git worktree sementara yang sudah dihapus;
- kode kerja + sqlglot 30.36.0.

Hasil:
- **Putusan identik 2606/2606** (2514 lolos, 92 tolak, alasan tolak sama).
- **SQL final identik 2598/2606.** 8 berbeda hanya karena Postgres `ROUND(AVG(x), n)` kini dirender
  `ROUND(CAST(AVG(x) AS DECIMAL), n)`. Kedelapan pasangan dijalankan baca-saja di TST_01 dan **barisnya identik 8/8**
  (12-43 baris per query).
- Sebelum perbaikan dialek, diferensial menemukan 1 putusan berubah (`make_date` dulu ditolak, menjadi lolos). Kini
  ditolak lagi.

**Tes baru dan bukti.**
- `tests/test_sqlglot_kompat.py` (kontrak, 30 tes): versi major dikunci; bentuk negasi dan render-nya; NOT ILIKE
  tasklist ditolak; lineage alias/sources/quote; fungsi peringkat; setiap nama di `FUNGSI_TETAP_ANONIM` tetap
  Anonymous; ejaan ClickHouse; kosakata profil (rank/dense_rank/replace/btrim lolos, `rank(x)`/make_date/ntile/
  pg_sleep ditolak); ROUND CAST.
- Rekaman pipeline 3.13 menangkap perubahan render `NOT x IS NULL` pada kasus 23 sebelum normalisasi. Setelah
  normalisasi, 15/15 rekaman diputar identik tanpa mengubah fixture.
- `requirements.txt`/`constraints.txt` sqlglot 30.36.0. Konstanta versi POC `02d` dan `VANNA-DEMO-GUIDE` diperbarui.
- Backend:
  - compileall exit 0; suite penuh 3728 lulus, 16 skip;
  - `pytest -m contract` 814 lulus (+30);
  - snapshot rute, inventaris (modul kontrak baru `test_sqlglot_kompat`, alasan: penjaga upgrade 3.2), dan matriks
    otorisasi 154 lulus;
  - integrasi `ci_uji` 23 lulus.
- Uji hidup setelah restart backend: dua giliran 350 lalu 952, sama dengan sebelumnya.

**A/B golden set (TST_01, 59 kasus, penguji tester01).**

| Lengan | Run | Lulus | Pelanggaran verifier |
|---|---|---|---|
| A: sqlglot 26, kode 2026-12-02 | #140, #142, #143 | 51, 53, 50 | 3, 3, 3 |
| B: sqlglot 30, kode batch 13 | #369, #370 | 52, 53 | 3, 4 |

- Lengan B berada dalam rentang A. Tidak ada kategori di bawah minimum A.
- Tidak ada kasus yang selalu lulus di A tetapi gagal di B. Kasus gagal B (1, 26, 27, 28, 38, 53, 54, 81, 82, 84)
  adalah subset kasus gagal A.
- Pelanggaran tambahan #370 adalah kasus 27 (ranking).
  - Percobaan pertama model tanpa `LIMIT 1` ditolak gerbang `intent:ranking_limit_not_applied`. Ulangan dengan
    `LIMIT 1` lolos dan dijawab.
  - Penolakan yang sama tercatat 15 kali di audit 2026-11-27 s.d. 2026-12-02 (sqlglot 26), jadi ini variasi model,
    bukan perubahan gerbang.
  - Kasus 27 juga gagal di semua run A.
- Putaran ketiga lengan B berhenti karena kredit provider habis (HTTP 402/429 "Insufficient credits") sejak kasus
  pertamanya. Tidak tersimpan sebagai run dan tidak dihitung.

**Batas.**
- Lengan B hanya 2 run, bukan 3, karena kredit provider habis.
- Diferensial audit hanya mencakup bentuk SQL yang pernah dihasilkan. Cabang MySQL/MariaDB tidak punya skema tenant
  lokal sehingga tidak tercakup; dialeknya dijaga tes unit di `test_sqlglot_kompat.py`.
- Normalisasi parser bersifat global di proses (`Parser.parse` sqlglot dibungkus). Pustaka lain yang memakai sqlglot
  di proses yang sama ikut menerima bentuk `Not(...)`; saat ini tidak ada pemakai lain.

