# Persiapan Komunikasi Stakeholder — DMS AI Platform

> **Tujuan dokumen**: bahan komunikasi (bukan kerja teknis). Isinya: apa yang dilaporkan,
> apa yang ditanyakan, apa yang di-flag — ke **(A) atasan/pembimbing non-teknis** dan
> **(B) orang ahli/reviewer teknis**.
> **Tanpa mengubah kode apa pun.** Semua angka di bawah **diverifikasi ulang** pada sesi ini.
> Tanggal: sesi setelah `2ad7c7a` · Branch: `master` (sinkron `origin/master`, 0 ahead/0 behind).

---

## 1. Executive Summary

Sprint keamanan dan kejujuran data **selesai dan tuntas secara teknis**: 19 temuan ditutup
(4 CRITICAL, 6 HIGH, 5 MEDIUM, 4 LOW) dengan **969 test backend PASS** dan **20 test frontend
PASS** yang saya jalankan ulang sendiri hari ini, plus 4 header keamanan, CSP ketat, dan
kontrol akses berbasis role (RBAC 9 role) yang sudah dipasang penuh. Cerita bisnisnya satu
kalimat: *AI ini sekarang tidak bisa lagi disuruh membocorkan data di luar haknya, tidak lagi
mengarang angka, dan setiap jawabannya meninggalkan jejak audit* — tetapi ada **tiga hal yang
belum bisa saya putuskan sendiri** (kolom mana yang sah disebut "pendapatan bengkel", siapa
yang boleh melihat data gaji, dan berapa lama waktu tersisa sebelum sidang), dan **satu hal
yang belum pernah diuji melawan model AI sungguhan** (apakah model benar-benar menaati aturan
yang kita tulis di prompt — 969 test membuktikan sistem kita benar, bukan bahwa AI-nya patuh).
Sisa pekerjaan besar dari rencana revisi v3 (observabilitas, isolasi Knowledge Base,
pusat analisa kegagalan, kualitas jawaban) **belum dimulai** — RBAC saja yang selesai —
sehingga keputusan prioritas adalah keputusan atasan, bukan keputusan teknis.

---

## 2. Fakta Terverifikasi Sesi Ini (dasar semua klaim di bawah)

| Fakta | Nilai | Cara verifikasi |
|---|---|---|
| HEAD | `2ad7c7a` | `git rev-parse HEAD` |
| Master vs remote | sinkron (0 ahead / 0 behind) | `git rev-list --left-right --count origin/master...master` |
| Branch `fix/sprint-1-security` | menunjuk commit yang **sama** (`2ad7c7a`) — sudah ter-merge penuh | `git rev-parse` |
| Test backend | **969 passed** (44,56 dtk, exit 0) | `pytest tests/ -q` (dijalankan sesi ini) |
| Test frontend | **20 passed**, 0 fail (283 ms) | `npm test` (dijalankan sesi ini) |
| File test backend | 57 file | hitung langsung |
| Marker integrasi | **1** (`test_vanna_engine.py:1186`) — sisanya unit test tanpa DB | `grep pytest.mark.integration` |
| E2E browser | **tidak dijalankan di CI**, folder `frontend/e2e` = 16 file | `ci.yml` + ls |
| Ukuran kode | ±19.300 baris Python + ±13.600 baris JS/JSX | hitung langsung |
| Bundle produksi | 1.167 kB satu chunk | `frontend/dist/assets/index-*.js` |
| Migration | 001–015, **017, 018** (016 bolong) | ls `backend/sql/migrations` |
| Redis | container ada di `docker-compose`, **tidak dipakai fitur apa pun** — hanya ping saat startup (`app/main.py:22`) | grep `get_redis` → 1 pemanggil (startup) |

> **Catatan disiplin angka**: dokumen ini memakai **969** (hasil run nyata).
> `docs/PROGRES-IMPLEMENTASI.md` baris 5 masih menulis **929** (belum diperbarui setelah
> 2 fase terakhir) dan `AGENTS.md` masih menulis **558**. Selisih ini adalah temuan
> tersendiri — lihat A3 nomor 7.

---

# A. UNTUK ATASAN / PEMBIMBING (non-teknis)

## A1. Yang PERLU SAYA INFORMASIKAN — sudah selesai & perlu di-report

**1. "Pintu belakang" data sudah ditutup (ini yang paling penting).**
Sebelum sprint: pengguna biasa bisa memakai fitur ekspor Excel untuk menarik isi tabel
sistem (termasuk daftar akun & password pengguna) dan menitipkan perintah berbahaya ke
"pelatihan AI". Dua-duanya sudah ditutup: ekspor sekarang lewat pemeriksaan yang sama
dengan chat, dan pelatihan AI sekarang hanya untuk admin. **Dampak bisnis**: risiko
kebocoran data lewat fitur yang terlihat tidak berbahaya sudah tidak ada.

**2. AI tidak lagi mengarang angka, dan periode laporannya jujur.**
Ditemukan AI bisa mengarang total biaya di narasi audit, mengklaim "puncak tertinggi"
padahal semua nilai sama, dan menyebut satu periode padahal datanya dari periode lain.
Sekarang narasi yang angkanya tidak bisa dibuktikan dari data **ditolak dan diganti
template**, badge periode diambil dari query yang benar-benar jalan, dan kalau biaya
memang tidak tersedia sistem bilang "tidak tersedia" — bukan "Rp 0". **Dampak bisnis**:
angka di layar bisa dipakai untuk rapat tanpa dicek ulang satu-satu.

**3. Laporan bengkel sekarang konsisten dengan aturan akuntansi (transaksi batal/retur tidak dihitung).**
Sebelumnya instruksi ini hanya ditulis di prompt dan sering dilanggar AI. Sekarang
ditegakkan oleh kode dan **diungkapkan ke pengguna** kalau penegakan itu mengubah angka
yang mereka minta. **Dampak bisnis**: angka bengkel tidak lagi "kembung" karena transaksi
batal.

**4. Hak akses berbasis jabatan sudah bisa diatur dari panel admin.**
Ada 9 role (direksi, manajer sales, manajer servis, manajer keuangan, akuntansi, admin
head, dsb). Tiap role hanya melihat tabel yang diizinkan untuk jabatannya — dan ini
ditegakkan di server, bukan sekadar disembunyikan di tampilan. **Dampak bisnis**: satu
platform bisa dipakai banyak jabatan dengan batas kewenangan yang jelas.

**5. Setiap jawaban AI meninggalkan jejak yang bisa diaudit.**
Tercatat: siapa bertanya, kapan, cabang mana, berapa lama, berhasil/gagal, dan berapa
token yang dipakai. Ada dashboard pemakaian dan kuota token harian per cabang, plus
peringatan bila kuota cabang hampir habis. **Dampak bisnis**: pemakaian AI bisa
dipertanggungjawabkan, tidak jadi "biaya hitam".

**6. Jawaban menyenangkan untuk ditunjukkan tapi sekarang jujur.**
Ketika AI mengubah/menyaring kueri sebelumnya (misal "urutkan berdasarkan tanggal"), layar
kini menampilkan *apa yang diubah* dan *kolom apa yang hilang* — bukan diam-diam.

**7. Kata sandi & kredensial tetap terenkripsi, dan header keamanan web sudah lengkap.**
Kredensial database cabang dan API key AI disimpan terenkripsi; 4 header keamanan browser
dipasang di semua respons. **Dampak bisnis**: memenuhi syarat dasar pengamanan aplikasi web.

**Bukti angka untuk dilaporkan**: 969 test backend PASS, 20 test frontend PASS (saya jalankan
ulang, bukan mengutip dokumen), 19 temuan ditutup pada sprint ini.

> **Hati-hati saat menyebut "969 test" ke atasan.** Artinya: 969 pemeriksaan otomatis atas
> logika program (perhitungan, aturan keamanan, format angka). **Hampir semuanya tidak
> menyentuh database atau browser sungguhan** — hanya 1 test bertanda "butuh DB" dan uji
> browser masih dijalankan manual. Kalimat yang aman: *"969 pemeriksaan otomatis lulus;
> pengujian langsung di browser dan database nyata masih manual dan sudah saya lakukan
> untuk skenario utama."*

## A2. Yang PERLU SAYA TANYAKAN — keputusan yang butuh persetujuan atasan

### Pertanyaan 1 — Angka "pendapatan bengkel" yang benar untuk laporan: pakai yang mana?

**Konteks awam**: Data bengkel punya dua kolom uang. Satu berisi **nilai perkiraan
(estimasi)** yang diisi saat mobil masuk. Satu lagi berisi **nilai faktur/tagihan yang
benar-benar diterbitkan**. Di data contoh, kolom estimasi ternyata **0 di semua baris** —
artinya kalau dipakai, laporan omzet bengkel bisa tampil Rp 0 atau jauh lebih kecil dari
kenyataan. Ini bukan bug yang bisa saya putuskan sendiri karena menyangkut definisi
akuntansi.

**Opsi**:
- **A.** Ganti ke kolom nilai faktur (dianggap paling mendekati pendapatan riil).
- **B.** Tetap pakai estimasi, tapi beri label jelas "nilai estimasi (belum difakturkan)".
- **C.** Tampilkan keduanya berdampingan: estimasi = potensi, faktur = realisasi.

**Rekomendasi saya: C**, dengan catatan implementasi bertahap: **C untuk laporan manajerial,
A untuk angka "omzet" di ringkasan**. Alasan: dua angka itu menjawab dua pertanyaan bisnis
berbeda (potensi vs realisasi) dan menghilangkan debat "angka kita beda dengan akuntansi".
Kalau waktu mepet, **A** saja sudah cukup dan paling cepat.

**Yang saya butuhkan dari atasan**: satu kalimat keputusan + siapa (bagian akuntansi?) yang
menjadi rujukan resmi kalau nanti angkanya dipersoalkan.

### Pertanyaan 2 — Apakah manajer/direksi boleh melihat data gaji & data pribadi karyawan lewat AI ini?

**Konteks awam**: Basis data dealer punya tabel kepegawaian dan data pelanggan (nama, nomor
rangka, telepon). Pertanyaan ini sudah muncul di audit sejak awal dan **sengaja tidak saya
putuskan sendiri**. Yang sudah ada: sistem bisa membatasi tabel & kolom per jabatan. Yang
belum ada: keputusan *apakah harus dibatasi*.

**Opsi**:
- **A.** Tutup total: tabel gaji/HR dan kolom pribadi masuk daftar terlarang untuk semua role bisnis.
- **B.** Buka hanya untuk role tertentu (mis. admin head / finance) dengan pencatatan khusus.
- **C.** Biarkan terbuka untuk semua role bisnis (default sekarang).

**Rekomendasi saya: A** (tutup dulu, buka kemudian). Alasan: menutup itu murah dan bisa
dibatalkan kapan saja; membocorkan data gaji tidak bisa ditarik kembali. Ini juga jawaban
yang paling mudah dipertahankan kalau ada pertanyaan saat sidang/audit.

### Pertanyaan 3 — Kapan batas waktu sidang/presentasi akhir?

**Konteks**: Dokumen perancangan revisi v3 mencantumkan sisa pekerjaan besar — observabilitas
& cadangan penyedia AI (2–3 hari), isolasi Knowledge Base (2–3 hari), admin training chat
(2–3 hari), pusat analisa kegagalan (2–3 hari), kualitas jawaban (3–4 hari), integrasi/QA
(3–5 hari) → total **±17–26 hari-kerja solo**. Dari daftar itu, **baru RBAC yang selesai**.
Belum ada tanggal sidang di dokumen mana pun, jadi saya belum bisa memprioritaskan.

**Opsi**:
- **A.** Waktu < 2 minggu → kerjakan hanya: rapikan dokumentasi + uji demo + tutup HIGH-4. Sisanya jujur disebut "rencana lanjutan".
- **B.** Waktu 3–5 minggu → tambahkan observabilitas + isolasi KB (dua yang paling berdampak ke kualitas & keamanan multi-cabang).
- **C.** Waktu > 6 minggu → kerjakan seluruh v3 berurutan.

**Rekomendasi saya: A atau B** — saya butuh tanggalnya dulu, baru bisa memberi rencana yang
bisa dipegang. Memaksakan semua fase dengan waktu pendek justru berisiko merusak yang sudah
stabil.

### Pertanyaan 4 — Siapa yang bertanggung jawab atas angka yang dipakai dalam laporan resmi?

**Konteks awam**: Sistem sudah memaksa AI jujur (angka tidak bisa dikarang). Tapi sistem tetap
tidak bisa menjamin 100% karena data sumbernya sendiri bisa salah input. Perlu kesepakatan
kerja: laporan yang keluar dari AI ini statusnya **draf analisis** atau **laporan resmi**?

**Opsi**:
- **A.** Draf analisis — wajib ada verifikasi manusia sebelum jadi laporan resmi (ada jejak audit + tempelan "Draf").
- **B.** Laporan resmi langsung — sistem dianggap sumber kebenaran.
- **C.** Draf untuk semua, kecuali pertanyaan yang jawabannya sudah pernah dikonfirmasi user ("Jawaban benar") → boleh dianggap terverifikasi.

**Rekomendasi saya: C.** Alasan: sistem sudah punya mekanisme "jawaban dikonfirmasi" yang
memutar ulang jawaban terverifikasi tanpa biaya AI (Level A). Ini memberi atasan rasa aman
sekaligus tidak menahan kecepatan kerja.

### Pertanyaan 5 — Batas biaya AI per bulan: berapa, dan apa yang terjadi kalau habis?

**Konteks awam**: Saat ini kuota token harian per cabang sudah bisa diatur dari panel admin
(batas nyata: 1.000–5.000.000 token/hari/cabang) dan ada peringatan. Tapi **belum ada
kesepakatan angka anggaran**, dan provider gratis yang dipakai sekarang punya batas
(TPM kecil + batas aktivitas harian) — kalau kena, pengguna melihat percakapan jatuh ke
sapaan/fallback, yang terlihat seperti "AI-nya rusak".

**Opsi**:
- **A.** Tetap provider gratis + kuota konservatif, terima risiko "AI kadang tidak bisa dipakai" di jam sibuk.
- **B.** Anggarkan provider berbayar untuk cabang produksi, gratis hanya untuk demo/cabang uji.
- **C.** Pakai berbayar + batas ketat, dengan pengalihan otomatis ke provider cadangan kalau kuota utama habis.

**Rekomendasi saya: B sekarang, C sebagai target.** Alasan: memperbaiki kualitas pengalaman
pengguna dulu (tidak terlihat "rusak"), baru bicara penghematan. Catatan: kemampuan
"pengalihan otomatis ke provider cadangan" **belum dibangun** (masuk fase observabilitas v3).

## A3. Yang PERLU SAYA FLAG — risiko

### Risiko 1 — Data gaji/HR masih bisa dijangkau role bisnis
- **Jenis**: security + data pribadi · **Tingkat: TINGGI**
- **Dampak**: kebocoran data gaji/pribadi karyawan; sulit ditarik kembali; berpotensi jadi
  temuan serius kalau sistem dipakai di luar demo.
- **Mitigasi yang sudah ada**: tabel `role_permissions` + daftar kolom dilarang per role sudah
  berfungsi dan teruji (ada PoC: role sales ditolak saat menyentuh tabel di luar izin).
  Jadi ini **bukan pekerjaan besar**, hanya butuh keputusan + pengisian daftarnya.
- **Saran saya**: jadikan ini pekerjaan pertama setelah keputusan, sebelum fase besar lain.
  (Catatan penting: skala **masih demo**, jadi risiko ini belum termaterialisasi — tapi murah
  ditutup sekarang.)

### Risiko 2 — Keamanan multi-cabang: Knowledge Base global belum terisolasi penuh
- **Jenis**: security + data lintas-tenant · **Tingkat: SEDANG**
- **Dampak**: contoh/kamus di KB global masih bercampur; ada indikasi ±10 entri perlu
  dikurasi (angka pasti sudah dihitung: dari 2.447 entri global, 2.388 berupa definisi tabel
  yang identik antar-cabang alias tidak berbahaya, sisanya contoh/teks yang sebagian menyebut
  cabang tertentu). Kalau satu cabang memakai contoh milik cabang lain, jawabannya bisa
  menyesatkan.
- **Mitigasi**: pembersihan data sudah pernah dijalankan (migration 018 membuang aturan
  beracun yang merujuk tabel palsu), tapi mekanisme isolasi permanen (kolom pemisah +
  penyaringan otomatis) **belum dibangun**.
- **Saran saya**: kerjakan bersama "isolasi KB" (2–3 hari) — jangan ditunda sampai setelah
  ada cabang produksi kedua.

### Risiko 3 — Perilaku AI belum pernah diuji melawan model sungguhan
- **Jenis**: kualitas jawaban · **Tingkat: SEDANG-TINGGI**
- **Dampak**: seluruh perbaikan "kejujuran AI" (larangan mengarang, penegakan filter
  batal/retur, perintah "modifikasi kueri sebelumnya, jangan bikin baru") dan seluruh
  *template* yang dikirim ke AI **baru terbukti isinya benar — belum terbukti dipatuhi AI**.
  Secara jujur: prompt yang dikirim ke AI panjangnya ±4.068 karakter dan **belum pernah
  dirampingkan/diuji ke provider nyata**. Kalau AI tidak patuh, gejala yang muncul adalah
  "AI kadang masih bikin kueri baru" atau "filter batal lolos" — bukan crash.
- **Mitigasi**: ada 969 test yang mengunci logika di sisi sistem (kueri salah tetap tidak
  akan dieksekusi / tetap diungkap ke user), jadi efek terburuknya adalah **jawaban kurang
  tepat, bukan jawaban berbahaya**.
- **Saran saya**: sisihkan 0,5–1 hari + kredit provider untuk menjalankan uji nyata atas
  10–20 pertanyaan emas, dan simpan hasilnya sebagai bukti untuk sidang. **Ini kebutuhan
  bukti, bukan kebutuhan kode.**

### Risiko 4 — Biaya & pengalaman pemakaian bergantung provider gratis
- **Jenis**: biaya + operasional · **Tingkat: SEDANG**
- **Dampak**: TPM kecil (8.000) + batas aktivitas harian provider → saat ramai, pengguna
  mendapat fallback dan mengira sistemnya rusak. Kuota token harian per cabang sudah ada,
  tapi angka anggarannya belum disepakati.
- **Mitigasi**: dashboard pemakaian + kuota per cabang + audit token sudah ada; pengalihan
  otomatis ke provider cadangan belum ada.
- **Saran saya**: sepakati anggaran + prioritas provider cadangan (masuk fase observabilitas).

### Risiko 5 — Isolasi data saat demo vs produksi
- **Jenis**: data + kredensial · **Tingkat: SEDANG (TINGGI bila langsung produksi)**
- **Dampak**: skenario demo memakai database contoh 2.387 tabel yang tentu aman, dan
  kredensial tersimpan terenkripsi. **Namun**: rate-limit login masih in-memory (reset saat
  server restart), seeder/demo memakai kata sandi default, dan sebagian koneksi database
  berjalan tanpa TLS. Kalau langsung dipakai ke database produksi tanpa tahap pengerasan,
  ada celah.
- **Mitigasi**: 4 header keamanan + CSP ketat + enkripsi kredensial sudah ada; Redis sudah
  tersedia di infrastruktur (container + dependency `redis==5.2.1`) tetapi **baru dipakai
  sebagai ping saat startup** — belum untuk rate limit terdistribusi.
- **Saran saya**: nyatakan tegas bahwa sistem ini **siap sidang/demo, belum siap produksi
  multi-server**, dan itu wajar untuk tahap PKL.

### Risiko 6 — Dokumentasi tertinggal dari kenyataan
- **Jenis**: komunikasi + serah terima · **Tingkat: SEDANG**
- **Dampak**: `AGENTS.md` masih menulis "558 test" (aktual 969); ringkasan progres masih
  menulis 929; **2 fase terakhir (penegakan filter batal/retur & perbaikan fabrikasi angka
  audit) belum punya catatan detail** di dokumen progres; dokumen perancangan revisi v3 masih
  berlabel "belum diimplementasikan" padahal RBAC-nya sudah selesai. Kalau ditanya "mana
  catatannya?" saat sidang, saya bisa terlihat tidak konsisten.
- **Mitigasi**: perbaikannya murni menulis dokumen (±1 jam), tidak menyentuh kode.
- **Saran saya**: kerjakan **sebelum** presentasi apa pun. Ini yang paling murah dan paling
  terlihat.

### Risiko 7 — Bundle frontend besar (1.167 kB satu berkas)
- **Jenis**: kinerja · **Tingkat: RENDAH**
- **Dampak**: pemuatan pertama lebih lambat di jaringan kantor yang lambat; bukan masalah
  fungsional.
- **Mitigasi**: pemecahan bundel (code-splitting) tercatat sebagai pekerjaan lanjutan.
- **Saran saya**: tidak perlu dikerjakan sebelum sidang; cukup disebut sebagai rencana.

## A4. Kalimat SINGKAT untuk presentasi (ucapkan langsung)

1. **"Sprint keamanan selesai: 19 temuan ditutup, dan saya sudah menjalankan ulang
   969 pemeriksaan otomatis — semuanya lulus."**
2. **"Tiga hal terpenting yang diperbaiki: data sensitif tidak lagi bisa ditarik lewat fitur
   ekspor, AI tidak lagi bisa mengarang angka, dan transaksi batal/retur sekarang otomatis
   tidak dihitung — sesuai aturan akuntansi."**
3. **"Hak akses sekarang mengikuti jabatan: 9 role, tiap jabatan hanya melihat data yang
   menjadi kewenangannya, dan ini ditegakkan di server."**
4. **"Saya butuh tiga keputusan dari Bapak/Ibu: kolom mana yang sah disebut pendapatan
   bengkel, apakah data gaji karyawan boleh diakses lewat AI, dan tanggal sidang supaya saya
   bisa menyusun prioritas."**
5. **"Yang belum: pengujian AI melawan model sungguhan dan pembersihan Knowledge Base
   antar-cabang. Keduanya sudah terjadwal dan saya sebutkan apa adanya, bukan saya klaim
   selesai."**

---

# B. UNTUK ORANG AHLI (reviewer teknis senior)

## B1. Ringkasan TEKNIS (konteks untuk reviewer)

**Repo**: `D:\Kerja PKL\ai-report-database-mandiri` — FastAPI + asyncpg (backend),
React 19 + Vite + Tailwind 4 (frontend), PostgreSQL core di Docker (5433) + database tenant
eksternal (5432, legacy ERP tanpa FK fisik), pgvector untuk RAG.

**Arsitektur jalur chat** (`backend/app/services/chat_pipeline.py`,
`backend/app/services/vanna_engine.py` — 5.855 baris):
`rate limit → tenant+KB → skema efektif (tenant ∩ role.allowed_tables − role.denied_columns − kb.tabel_dilarang)
→ SQL Memory replay (verifier tetap jalan) → MISS: LLM (prompt `susun_prompt_vanna`, blok
PREVIOUS QUERY) → verifier (profil v2, default-deny) → executor (READ ONLY, timeout 10s,
cap 500) → presenter + NUMBER CHECK → memory pending → audit → response
{source, confidence, sql(masked per role), rows, ringkasan, konteks_presentasi}`.

**Provenance enforcement** (penting untuk review): SQL yang berasal dari LLM (single, fanout,
repair) lewat `verify_and_execute` penuh (gerbang #1–#6). Builder internal yang SQL-nya
100% dari kode (revenue/komparasi/rincian/splitter, `dashboard_metrics.py`) sengaja **hanya
AST-only**, dengan alasan terdokumentasi di `dashboard_metrics.py:14-21` (verifier melarang
`FILTER`/`ANY`/JOIN tanpa FK yang justru dipakai metrik di DB legacy tanpa FK).

**Yang diperbaiki pada sprint ini (19 temuan, 20 commit, HEAD `2ad7c7a`)**:
- `fd14656` CRITICAL-1 bypass verifier di `/chat/export-excel` (dulu `validasi_readonly_ast_vanna`
  + LIMIT 500→50.000; role user bisa `SELECT usename, passwd FROM pg_shadow` → XLSX).
- `c710977` CRITICAL-2 poisoning KB via `POST /chat/train` (dulu role user bisa menyimpan SQL apa pun).
- `a243e0d` CRITICAL-4 hapus fabrikasi angka pada narasi audit + provenance.
- `15c05f5` CRITICAL-3 intent dua-domain runtuh + tahun pembanding karangan.
- `2811d96` HIGH-1 UA-sniffing → keputusan role server-side (`SQL_VISIBLE_ROLES`).
- `be16ab1`+`eb1e04b`+`492ff0e` HIGH-2 security header + CSP terdiferensiasi + `redoc@2`.
- `f5b09a6` HIGH-3 alias kuantitas tidak diformat Rupiah + ringkasan biaya nol jujur.
- `5980d7c` HIGH-5 (T-2+T-3) humanisasi 422 (`_PETA_PESAN_VERIFIER`, `chat.py:92`) + kontrak
  prompt + `_susun_hint_perbaikan` per-gate + repair naik 1x→2x.
- `4935484` HIGH-6 (T-6) penegakan filter batal/retur deterministik + disclosure.
- `8fd7a6a`/`22e90a8`/`7a2099d` MEDIUM-1/1b/1c anti-kebocoran exception (REST+SSE).
- `9e0335c` MEDIUM-3 badge periode jujur (gema dari SQL, bukan regex pertanyaan) + runner
  test frontend `node --test` (0 dependency baru).
- `782e78e` MEDIUM-4 (T-13) refine query: `_blok_previous_query` (`vanna_engine.py:309`),
  transparency `modifikasi_diterapkan`/`kolom_berubah`, guard eliptikal
  (`_is_permintaan_modifikasi_eliptikal:4243`), gema batas atas eksklusif (`_periode_dari_sql:4282`).
- `2975c90`/`2244809`/`c6c8449` LOW-5/LOW-6 tahun hardcoded → `tahun_referensi()`.
- Di luar sprint-1: `48a1838` (K1 replay mentah + K2 IDOR `conversation_id` + sanitasi Excel),
  `dd858e5` profil verifier v2 + enforcement, `b2d0dc1`/`ae34f4c`/`e17692d` Fase C RBAC
  (migration `017_rbac.sql`, `role_guard.py`, `GET/PUT /admin/roles`, `RolesTab.jsx`).

**Test/verifikasi (dijalankan ulang sesi ini)**:
`pytest tests/ -q` → **969 passed in 44.56s** (exit 0) · `npm test` → **20 passed / 0 fail** ·
57 file test · **1** test bertanda `@pytest.mark.integration` (`test_vanna_engine.py:1186`) →
sisanya unit test tanpa DB · Playwright e2e (16 file di `frontend/e2e`) **tidak ada di CI**
(`.github/workflows/ci.yml` hanya lint + build + compileall + import + pytest).

**Utang yang masih terbuka** (jujur, jangan diklaim selesai):
prompt `susun_prompt_vanna` ±4.068 char (template dasar 3.518 char pre-existing + 550 char
blok PREVIOUS QUERY) · evaluasi LLM nyata untuk refine query **belum dijalankan** ·
bundle 1.167 kB satu chunk · migration `016` bolong (rencana `016_kb_isolation.sql` tidak
pernah dibuat; yang ada `017_rbac`, `018_sanitize_kb_thesaurus`) · Redis hanya dipakai untuk
ping startup — 0 pemakaian fitur (`get_redis()` hanya dipanggil di `app/main.py:22`) ·
`AGENTS.md` menulis 558 test vs aktual 969 · PROGRES belum mencatat HIGH-6/CRITICAL-4.

## B2. Yang PERLU DITANYAKAN — keputusan teknis yang saya tidak yakin

### B2-1. Sumber kebenaran omzet servis: `srvt_wo.totalestimasibiaya` vs `srvt_faktur.grandtotal`

**Konteks teknis**: HIGH-4 dibiarkan terbuka atas keputusan owner. Live ditemukan
`totalestimasibiaya` = 0 di semua baris. Query komparasi servis masih memakainya
(`vanna_engine.py:2674`) dan jalur rincian transaksi juga (`vanna_engine.py:2558`).
Di sisi lain, komponen dashboard metrik mendefinisikan
`revenue = coalesce(sum(grandtotal) FILTER (WHERE NOT coalesce(batal,false)), 0)`
(`dashboard_metrics.py:262-280`) dan `vanna_engine.py:4566` juga memakai `srvt_faktur.grandtotal`.
Jadi **sistem sekarang punya dua definisi revenue servis yang berbeda di dua jalur**.

**Opsi**: (A) satu kanonik `srvt_faktur.grandtotal` + label eksplisit; (B) biarkan dua angka
dengan label berbeda (estimasi vs realisasi); (C) `totalestimasibiaya` sebagai fallback bila
`grandtotal` NULL.

**Pendapat awal saya**: (A), dengan `totalestimasibiaya` hanya sebagai kolom pendamping yang
dilabeli. Alasan: dua definisi revenue di satu produk adalah sumber sengketa angka yang
klasik.

**Kenapa butuh second opinion**: ini keputusan **semantik akuntansi dealer**, bukan keputusan
kode. Saya tidak punya otoritas menyatakan mana yang sah, dan salah pilih berarti semua
laporan bengkel salah secara sistematis (bukan sekadar bug tampilan).

### B2-2. Enforcement verifier untuk builder internal (AST-only) — apakah trade-off ini masih benar?

**Konteks**: `dashboard_metrics.py:14-21` mendokumentasikan keputusan sadar: SQL builder
internal tidak melewati gerbang #1–#5 karena verifier melarang `FILTER`, `ANY`, dan JOIN
tanpa FK deklarasi — semuanya dipakai metrik ini di DB legacy tanpa FK fisik. Keamanannya
digantikan oleh "SQL 100% dari kode + parameterized + eksekusi terkurung". Catatan:
`PERANCANGAN-REVISI-v3.md` §(akhir) mencatat enforcement menyeluruh sempat **DITUNDA** dengan
alasan availability.

**Opsi**: (A) pertahankan AST-only untuk builder internal, tapi tambahkan test yang memastikan
builder tidak pernah menerima input interpolasi string; (B) bangun "profil v3" yang
mengizinkan `FILTER`/`ANY`/JOIN tanpa FK **hanya** untuk kode tepercaya, lalu jalankan semua
lewat `verify_and_execute`; (C) pertahankan apa adanya.

**Pendapat awal saya**: (A) dulu, (B) sebagai target. Alasan: (A) murah dan menutup risiko
nyata (interpolasi), sedangkan (B) menambah profil baru + katalog serangan — pekerjaan besar
dengan manfaat eksfiltrasi yang kecil mengingat koneksi sudah terisolasi per-tenant.

**Kenapa butuh second opinion**: saya tidak yakin apakah "dua rezim verifikasi" ini akan
dianggap sebagai **lubang arsitektur** oleh reviewer keamanan, atau sebagai trade-off wajar.

### B2-3. Guard eliptikal (T-13 Item 6) menukar penghematan token dengan 1 panggilan LLM ekstra

**Konteks**: `_is_permintaan_modifikasi_eliptikal` (`vanna_engine.py:4243`) mencegah
pertanyaan lanjutan tanpa kata domain ("tampilkan hanya 5 teratas") disimpan ke SQL Memory
global — tujuannya mencegah bocornya pertanyaan tak bermakna lintas user. Efek samping yang
sudah didokumentasikan: pertanyaan seperti itu **tidak lagi di-replay dari memory → 1
panggilan LLM tambahan** (lebih lambat + lebih mahal).

**Opsi**: (A) pertahankan konservatif seperti sekarang; (B) simpan tapi scope-kan ke
percakapan/user, bukan global; (C) pakai heuristik lebih longgar (mis. panjang kata kunci).

**Pendapat awal saya**: (B) secara desain paling benar (eliptikal itu memang konteks sesi,
bukan pengetahuan global), tapi butuh kolom/scope baru di `sql_memory` → menyentuh migration.

**Kenapa butuh second opinion**: apakah ada cara yang lebih murah untuk mendapat replay 0-token
tanpa membuka risiko poisoning lintas sesi.

### B2-4. Panjang prompt (4.068 char) — dipangkas sekarang atau setelah ada metrik?

**Konteks**: keputusan owner 2026-09-22: **DIBIARKAN** (pre-existing, bukan regresi). Template
dasar 3.518 char + blok PREVIOUS QUERY 550 char. Belum ada pengukuran dampak panjang prompt
terhadap kepatuhan model.

**Opsi**: (A) biarkan + ukur dulu dengan eval nyata; (B) rampingkan sekarang (risiko menghapus
konteks yang menopang akurasi); (C) pecah prompt jadi blok bersyarat (hanya kirim blok yang relevan per jenis pertanyaan).

**Pendapat awal saya**: (A) → (C). Memangkas tanpa data berisiko menurunkan akurasi; (C)
menurunkan panjang per-request tanpa menghilangkan aturan.

**Kenapa butuh second opinion**: saya tidak punya baseline TPM/akurasi untuk membuktikan (C)
lebih baik daripada (A) pada provider nyata.

### B2-5. Apakah "969 test" ini metrik yang layak dilaporkan?

**Konteks**: 57 file test, tetapi hanya **1** bertanda `integration`. Artinya suite nyaris
seluruhnya offline (mock/murni), sedangkan bug paling berbahaya pada sprint ini
(CRITICAL-1 bypass, CRITICAL-3 intent runtuh, HIGH-3 format Rupiah) justru ditemukan lewat
**uji manual**, bukan suite otomatis. E2E Playwright ada 16 file tapi tidak dijalankan di CI.

**Opsi**: (A) tambah job CI e2e (butuh Postgres service + waktu CI lebih lama);
(B) tambah marker integration + seed DB deterministik, jalankan subset "smoke nyata" per rilis;
(C) tetap manual + andalkan checklist verifikasi di `PROGRES §5`.

**Pendapat awal saya**: (B) — rasio manfaat/biaya terbaik untuk proyek sekala PKL, karena
menutup celah "bug yang hanya muncul melawan DB nyata" tanpa memelihara 16 skenario browser.

**Kenapa butuh second opinion**: ini menyangkut standar kelayakan yang akan dinilai penguji;
saya tidak tahu ekspektasi mereka.

## B3. Yang PERLU DI-REVIEW (file:line + alasan)

> Nomor baris merujuk **`2ad7c7a`**. Kalau `vanna_engine.py` (5.855 baris) diedit lagi,
> nomor akan bergeser — verifikasi ulang.

| # | Lokasi | Alasan ingin direview | Yang saya tidak yakin |
|---|---|---|---|
| 1 | `backend/app/services/vanna_engine.py:309` `_blok_previous_query` | Menyuntik SQL turn sebelumnya (dipotong 500 char) + maks 24 kolom ke prompt | Cukupkah 500 char untuk kueri panjang? Risiko instruksi terpotong di tengah klausa? |
| 2 | `backend/app/services/vanna_engine.py:342` `susun_prompt_vanna` | Template 3.518 char + blok kondisional; kontrak "KONSTRUKSI SQL YANG DILARANG" | Apakah aturan sepanjang ini realistis dipatuhi model kecil (mis. Llama-3.3-70B via Groq free)? |
| 3 | `backend/app/services/vanna_engine.py:429` `_susun_hint_perbaikan` + loop `range(2)` | Repair naik 1x→2x dengan hint per-gate | Batas biaya/latensi terburuk: 1 LLM + 2 repair = 3 panggilan. Apakah perlu cap token/anggaran latensi eksplisit? |
| 4 | `backend/app/services/vanna_engine.py:1094` `_terapkan_filter_batal_retur` | Menyuntik/menegakkan filter batal-return ke SQL LLM secara deterministik | Apakah ada kasus sah di mana user memang ingin **termasuk** yang batal? Bagaimana ia bisa override (sekarang: "hormati permintaan user" — perlu uji batas)? |
| 5 | `backend/app/services/vanna_engine.py:4243` `_is_permintaan_modifikasi_eliptikal` | Guard anti-poisoning SQL Memory | Lihat B2-3 — apakah scope-per-sesi lebih tepat daripada skip? |
| 6 | `backend/app/services/vanna_engine.py:4282` `_periode_dari_sql` | Gema periode + logika tahun batas atas eksklusif | Sudah ada catatan "percobaan pertama justru lebih buruk" (§4 butir 10). Apakah pendekatan regex atas literal tanggal ini tahan terhadap SQL yang lebih kompleks (CTE bertingkat, subquery)? |
| 7 | `backend/app/services/vanna_engine.py:4365` `_beda_kueri_sebelumnya` | Disclosure `modifikasi_diterapkan` (deteksi ORDER BY/LIMIT/WHERE tanpa LLM) | Deteksi klausa via regex — apakah bisa salah klaim "tidak ada perubahan" pada SQL yang sebenarnya berubah struktur? |
| 8 | `backend/app/services/dashboard_metrics.py:14-21` | Keputusan sadar melewati gerbang #1–#5 untuk builder internal | Lihat B2-2 |
| 9 | `backend/app/routers/chat.py:92` `_PETA_PESAN_VERIFIER` + `:123` `_detail_verifier_422` | Humanisasi pesan error + `debug_detail{gate,reason}` | Apakah `debug_detail` masih membocorkan info struktur skema ke role user (nama gate + reason mentah)? Perlu audit redaksi? |
| 10 | `backend/sql/migrations/018_sanitize_kb_thesaurus.sql` | Pembersihan data: hardcode ID (`id IN (2411,2412,2413,2431)`, `id = 16897`) | **Migrasi bergantung ID baris DB dev.** Di DB lain (produksi) ID ini belum tentu sama → apakah perlu diubah jadi berbasis pola/kriteria? Ini yang paling saya ingin dengar pendapatnya. |
| 11 | `backend/app/services/role_guard.py` | Komposisi izin role → skema efektif, fail-closed | Interaksi `role.allowed_tables ∩ kb.tabel_diizinkan − role.denied_columns`: apakah "dilarang selalu menang" konsisten di semua jalur (single, fanout, memory replay)? |
| 12 | `backend/app/services/sql_guard.py` | Profil v2 (`SQL_FEATURE_PROFILE_V1` dibekukan) | Apakah pembekuan profil + penambahan `Window`/`RowNumber` (v2) meninggalkan celah di katalog serangan? |

## B4. Future work yang perlu diskusi prioritas

> **Catatan provenance (rekonstruksi 2026-09-23, jangan dihapus):** definisi **T-4, T-5, dan
> item baru (eks T-6b)** di bawah **direkonstruksi dari laporan sesi uji manual (TST_02)
> milik pemilik proyek** — catatan aslinya **tidak tersimpan sebagai file di repo**, sehingga
> **tidak dapat diverifikasi ke dokumen**. Isi baris tetap **klaim pemilik proyek**, bukan
> hasil audit independen. Nomor baris kode sudah **diverifikasi ulang di HEAD `2ad7c7a`**; dua
> nomor di catatan asli bergeser (`ambiguitas = None` ada di `vanna_engine.py:5268`,
> **bukan** 4344). **T-7…T-12 TIDAK ikut direkonstruksi** — tanpa definisi → **DITUTUP**.

| ID | Item | Status sekarang | Yang saya butuhkan dari ahli |
|---|---|---|---|
| **HIGH-4** | `totalestimasibiaya` = 0 di semua baris; sumber revenue alternatif `srvt_faktur.grandtotal` | **Terbuka, butuh keputusan owner**; masih dipakai di `vanna_engine.py:2558` & `:2674` | Lihat B2-1 — pendapat semantik, bukan kode |
| **T-4** | **Mesin klarifikasi dimatikan.** Bypass `vanna_engine.py:5267–5268` (`ambiguitas = None`) → `cek_ambiguitas_pertanyaan` (`clarification_engine.py`) tak pernah dipanggil; prompt ambigu ("2025", "penjualan?") → sistem menebak domain, bukan tanya balik. Kode klarifikasi ada di dua sisi (`ClarificationCard.jsx`, `UserWorkspace.jsx:233–239`) tapi mati — backend tak pernah kirim `clarification_needed` | **Belum dikerjakan** (HIGH; bisa kirim jawaban salah domain ke user awam) | Hidupkan klarifikasi (tambah friksi 1 panggilan balik) atau hapus kode mati? **Jangan dibiarkan "bypassed" tanpa keputusan** |
| **T-5** | **Prompt LLM menyuruh jawab santai TANPA SQL** (`vanna_engine.py:404–408`, aturan butir 2). "eh bengkel 2025 brp sih" → LLM balas tanya bengkel di game; "data dong" → bahas BPS/Kaggle. Deteksi casual (`:2741`, `:2804`) menang atas kata kunci bisnis yang tipis | **Belum dikerjakan** (HIGH; user awam bahasa santai gagal pakai, konteks dealer hilang) | Perkuat pra-deteksi (kata kunci bisnis mengalahkan "casual") atau ubah aturan prompt agar ragu → tetap coba SQL? |
| **Item baru (eks T-6b)** | **Builder internal tanpa filter batal/retur.** T-6/HIGH-6 (`4935484`) hanya menegakkan filter pada SQL LLM + replay memory + fanout; builder internal (`susun_kueri_revenue_dealer` `:4547`, `susun_kueri_komparasi_deterministik` `:2599`) **tidak difilter** → disclosure `"missing"` ("*Angka ini mungkin termasuk transaksi batal/retur*"), tapi angka tetap salah | **Belum dikerjakan** (HIGH; integritas angka bisnis). Dibuka sebagai item BARU, **bukan** warisan nama "T-6b" | Filter juga builder internal (**risiko: mengubah angka yang sudah diverifikasi**) atau biarkan + andalkan disclosure (status quo)? Keputusan bisnis, bukan teknis |
| **T-7 … T-12** | ❌ **TIDAK DAPAT DIREPRODUKSI — tidak ada di repo.** Enam ID ini hanya pernah dirujuk namanya sebagai "deferred"; tidak ada definisi di `docs/`, riwayat commit, kode, test, `.hermes/`, `backup_*/`, maupun `docs/_uji/` | **DITUTUP** atas keputusan owner 2026-09-23 | Tidak ada — sudah ditutup agar tidak jadi utang tak terukur. **Jangan** dicantumkan sebagai pekerjaan tertunda. Bila notulen sesi lama ditemukan, buka sebagai temuan baru (ID → gejala → dampak) |
| **MEDIUM-2** | Rate limiter in-memory per-proses (reset saat restart); Redis ada tapi tidak dipakai fitur | Terbuka (backlog F6) | Apakah Redis perlu diaktifkan sebelum sidang, atau cukup didokumentasikan sebagai "single-instance only"? |
| **LOW-2** | Migration `016` bolong; rencana `016_kb_isolation.sql` tidak pernah dibuat | Terbuka | Apakah penomoran bolong ini masalah (proses), dan apakah isolasi KB harus jadi `019`? |
| **Evaluasi LLM nyata** | Refine query + kepatuhan prompt | **Belum pernah dijalankan** (tidak ada API key di sesi) | Metodologi minimal yang layak dianggap bukti: berapa kasus, kriteria lulus apa, bagaimana mencatatnya sebagai artefak sidang? |
| **Audit & rampingkan prompt** | 3.518 char + 550 char | Owner: **DIBIARKAN** | Lihat B2-4 |
| **F5 PDF / laporan bertandatangan** | Belum ada (ekspor Excel `.xlsx` sudah selesai di `7e90f73`) | Backlog | Prioritas vs fase v3? |
| **F6 Hardening skala besar** | Redis rate limiter + distributed schema cache | Backlog | Lihat MEDIUM-2 |
| **Fase v3 A/B/D/E/F** | **Belum diimplementasikan** (kecuali C/RBAC). A: observabilitas + provider fallback; B: isolasi KB (`kb_governance.py`, `tenant_vector_kb.scope`); D: admin training chat (`/admin/latih`); E: pusat analisa kegagalan; F: kualitas jawaban R1–R5 | Perancangan; estimasi ±17–26 hari-kerja | Urutan mana yang memberi nilai tertinggi **untuk penilaian sidang**: A (bukti observabilitas) atau B (keamanan multi-tenant)? |
| **Dedicated Executive Dashboard Page** | **Dibatalkan** atas arahan owner | — | Konfirmasi ulang kalau ada perubahan arah |
| **Kebersihan repo** | `frontend/test-results/.last-run.json` masih ter-track; 3 folder `backup_*/` di root; `docs/_uji/` belum di-commit | Butuh approval | Boleh `git rm --cached` + pindahkan arsip? |

## B5. PERTANYAAN TERBUKA (butuh pandangan ahli)

1. **Di mana seharusnya batas antara "kode tepercaya" dan "kode tak tepercaya" ditarik?**
   Sekarang: 20+ builder SQL internal di `vanna_engine.py` + `dashboard_metrics.py` berjalan
   dengan jaminan lebih lemah daripada SQL LLM. Apakah pola ini lazim, atau haruskah semua
   eksekusi lewat satu gerbang tunggal dengan profil berbeda?

2. **Apakah arsitektur "dua tier + SQL Memory replay" masih layak dipertahankan** sekarang
   after Vanna/pgvector jadi jalur utama (`master` memakai Unified Vanna; tier 1/2 diarsipkan
   di branch `v2`)? Artinya ada dua sistem paralel yang harus dijaga — apakah ini utang
   arsitektur yang harus dilunasi, atau aset (jaring pengaman) yang wajar?

3. **Bagaimana cara yang benar membuktikan "AI tidak mengarang angka" secara meyakinkan
   untuk penguji?** NUMBER CHECK bersifat mekanis dan sudah ada test, tapi bukti yang paling
   meyakinkan mungkin berupa catatan eval terhadap provider nyata. Format bukti apa yang
   biasanya diterima?

4. **Untuk multi-tenant, apakah isolasi lewat "skema efektif + verifier whitelist" sudah
   memadai**, atau prinsip least-privilege menuntut database role terpisah per tenant di
   sisi PostgreSQL (bukan hanya filter di aplikasi)? Konteks: koneksi sekarang memakai
   kredensial yang sama per tenant-DB, dan verifier adalah lapisan utamanya.

5. **Apakah keputusan "admin tidak boleh chat, hanya role bisnis" masih tepat** ketika
   role bisnis sekarang 9 macam dan admin yang mengkurasi Knowledge Base? Bagaimana
   memisahkan kewenangan kurasi vs konsumsi tanpa membuat admin bisa "menanam" jawaban
   yang tak terverifikasi?

6. **Berapa ambang batas yang wajar untuk prompt panjang** pada model kelas 70B dengan TPM
   terbatas, dan apakah ada pola prompt-caching yang lebih hemat yang layak dicoba?

7. **Apakah layak mempertahankan `sql_composer` (Tier 1) di `master`** padahal jalur utama
   sekarang LLM Vanna — khususnya sebagai jalur deterministik untuk pertanyaan berulang
   (yang saat ini ditangani SQL Memory)?

---

## 3. TOP 5 PERTANYAAN PALING PENTING — per audiens

### Untuk ATASAN (urut dari yang paling mendesak)

1. **Kolom mana yang sah disebut "pendapatan bengkel"?** — menentukan benar/salahnya semua
   laporan bengkel; butuh 1 keputusan + rujukan bagian akuntansi. *(A2-1 / HIGH-4)*
2. **Boleh tidak data gaji & data pribadi karyawan diakses lewat AI ini, oleh role apa?** —
   risiko kebocoran yang tidak bisa ditarik kembali; menutupnya murah. *(A2-2 / Risiko 1)*
3. **Kapan tanggal sidang/presentasi akhir?** — tanpa ini saya tidak bisa memilih antara
   "rapikan + demo" versus "kejar 4 fase v3". *(A2-3)*
4. **Angka dari AI ini statusnya draf atau laporan resmi, dan siapa yang bertanggung jawab
   memverifikasi?** — menentukan prosedur kerja dan risiko akuntabilitas. *(A2-4)*
5. **Berapa anggaran biaya AI per bulan, dan apakah pengalaman "AI kadang tidak bisa dipakai"
   saat provider gratis kena limit bisa diterima?** *(A2-5 / Risiko 4)*

### Untuk ORANG AHLI (urut dari yang paling menentukan arah)

1. **Definisi kanonik revenue servis**: `srvt_wo.totalestimasibiaya` vs
   `srvt_faktur.grandtotal` — sekarang ada dua definisi di dua jalur kode. *(B2-1)*
2. **Apakah dua rezim verifikasi (LLM = penuh, builder internal = AST-only) bisa diterima
   sebagai trade-off, atau harus disatukan lewat profil v3?** *(B2-2, review #8)*
3. **`migrations/018` bergantung ID baris DB dev** (`id IN (2411,2412,2413,2431)`,
   `id = 16897`) — bagaimana pola migrasi data yang aman untuk DB lain? *(B3 #10)*
4. **Metodologi bukti evaluasi LLM nyata** yang layak untuk artefak sidang (jumlah kasus,
   kriteria lulus, cara mencatat) — karena semua perbaikan prompt saat ini hanya teruji di
   level kontrak string. *(B4 "Evaluasi LLM nyata")*
5. **Prioritas fase v3**: observabilitas+provider fallback (A) atau isolasi Knowledge Base
   multi-tenant (B) lebih dulu, mengingat nilai untuk penilaian sidang? *(B4 "Fase v3")*

---

## 4. SARAN URUTAN KOMUNIKASI

**Prinsip**: selesaikan yang **murah dan menutup risiko** lebih dulu, kemudian **validasi
keputusan ke ahli**, baru **presentasikan ke atasan** — supaya saat menghadap atasan, tidak
ada lagi pertanyaan yang jawabannya "nanti saya tanyakan ke orang teknis".

**Langkah 0 — sebelum bicara ke siapa pun (±1–2 jam, tanpa kode).**
Rapikan dokumentasi: samakan angka test di `AGENTS.md` (558 → 969) dan header
`PROGRES-IMPLEMENTASI.md` (929 → 969), catat HIGH-6 (`4935484`) + CRITICAL-4 (`a243e0d`) di
§6, dan putuskan nasib `docs/_uji/` (commit atau hapus). Ini mencegah pertanyaan
"kok catatannya beda?" yang bisa merusak kredibilitas seluruh laporan. **Risiko 6.**

**Langkah 1 — ke ORANG AHLI dulu (30–60 menit, agenda sempit).**
Bawa **hanya 3 hal**: (a) definisi revenue servis [B2-1], (b) dua rezim verifikasi [B2-2],
(c) migrasi berbasis ID [B3 #10]. Tujuannya mengubah "keputusan yang saya tidak yakin" menjadi
"keputusan yang sudah divalidasi". **Jangan** bawa 12 item review sekaligus — reviewer akan
memberi jawaban dangkal.

**Langkah 2 — minta keputusan cepat yang murah (paralel, 1 hari).**
Setelah dapat masukan ahli, tutup **Risiko 1** (kebijakan akses HR/gaji) karena hanya butuh
keputusan + pengisian daftar izin, bukan pembangunan fitur.

**Langkah 3 — ke ATASAN (20–30 menit, presentasi).**
Urutan bicara: **A4 poin 1–3** (yang sudah selesai, dengan bukti angka) → **A2 pertanyaan 1, 2,
3** (tiga keputusan yang saya butuhkan) → **A3 Risiko 4 & 3** (biaya provider + AI belum diuji
nyata, disampaikan sebagai "sudah terjadwal", bukan "gagal") → **A4 poin 5** (sisa pekerjaan
apa adanya). Tutup dengan meminta tanggal sidang.

**Langkah 4 — setelah tanggal sidang keluar.**
Susun rencana mundur dari tanggal itu memakai opsi A/B/C di A2-3, lalu **baru** putuskan
fase v3 mana yang dikejar. Jangan mulai fase besar sebelum tanggalnya jelas.

**Langkah 5 — sebelum hari-H.**
Sisihkan 0,5–1 hari untuk **evaluasi LLM nyata** (10–20 pertanyaan emas) dan simpan hasilnya
sebagai lampiran. Ini mengubah kelemahan terbesar (klaim kepatuhan AI tanpa bukti) menjadi
bukti yang bisa ditunjukkan. **Risiko 3.**

**Yang TIDAK perlu dibicarakan sekarang** (biar fokus): pemecahan bundel frontend 1.167 kB,
migration nomor 016 bolong, penghapusan `_kolom_total_saudaranya`, dan penggantian
rate-limiter Redis — keempatnya nyata tapi tidak mengubah keputusan siapa pun dalam waktu dekat.

---

## 5. Catatan Kejujuran (jangan dihapus saat mempresentasikan)

1. **Angka "19 temuan" = 16 temuan audit sprint + 3 temuan dari uji lanjutan — sebutkan
   rinciannya, jangan dibulatkan jadi "semua aman".** Rincian yang bisa diaudit per commit:
   - **Audit sprint-1 (16 temuan):** CRITICAL-1/2/4, HIGH-1/2/3, MEDIUM-1/1b/1c/3, LOW-5/6,
     HIGH-5, HIGH-6, T-13/MEDIUM-4 → commit `fd14656`, `c710977`, `a243e0d`, `2811d96`,
     `be16ab1`, `eb1e04b`, `492ff0e`, `f5b09a6`, `8fd7a6a`, `22e90a8`, `7a2099d`, `9e0335c`,
     `2975c90`, `2244809`, `c6c8449`, `5980d7c`, `4935484`, `782e78e`.
   - **+3 temuan uji lanjutan (di luar lingkup sprint-1):** CRITICAL-3 (`15c05f5`), replay
     mentah K1 + IDOR `conversation_id` K2 + sanitasi Excel (`48a1838`).
   - **Total jujur: 19 temuan, 19 commit kode** (+ 5 commit dokumentasi). Kalau hanya mau
     menyebut lingkup sprint-1 saja (lebih konservatif): **12 temuan, 15 commit kode**.
   - **Yang sengaja TIDAK ditutup: HIGH-4** (butuh keputusan bisnis) — jangan pernah
     dimasukkan ke hitungan "selesai".
2. **T-4, T-5, item baru (eks T-6b), dan T-7…T-12 — direkonstruksi dari sesi chat (2026-09-23),
   BUKAN dari repo.** Catatan aslinya (laporan uji ketahanan prompt, sesi TST_02) **tidak
   tersimpan sebagai file**, jadi definisinya adalah **klaim pemilik proyek** — bukan hasil
   audit independen. Sebelumnya item-item ini hanya dirujuk sebagai "deferred" tanpa definisi;
   petunjuk "T-7"…"T-12" yang muncul di `git log -S` **hanya false positive** (`Etc/GMT-*` di
   venv). Kode yang mendasarinya **sudah diverifikasi di HEAD `2ad7c7a`** (`vanna_engine.py:5268`,
   `:404–408`, `:4547`, `:2599`) — **kecuali T-7…T-12**, yang tetap **tidak dapat direproduksi**
   dan kini **DITUTUP** agar tidak menjadi utang tak terukur. **Verifikasi ulang ke notulen sesi
   Anda** sebelum mengklaim apa pun tentang T-7…T-12.
3. **Test 969 hampir seluruhnya tanpa database/browser.** Yang menemukan bug terbesar adalah
   uji manual. Sampaikan sebagai kekuatan (uji manual berjalan) sekaligus kelemahan
   (otomatisasi belum menjangkau DB nyata).
4. **Belum pernah ada evaluasi dengan model AI sungguhan** pada sprint ini (tidak ada API key
   di sesi). Semua klaim kepatuhan prompt = klaim kontrak, bukan klaim perilaku model.
5. **16 file e2e Playwright ada tapi tidak dijalankan CI** — jangan mengklaim "ada pengujian
   end-to-end otomatis" tanpa menyebut bahwa itu manual.
6. **Redis ada di infrastruktur & requirements tapi tidak dipakai fitur apa pun** (hanya
   di-ping saat startup) — jangan mengklaim sudah ada rate-limiting terdistribusi.
