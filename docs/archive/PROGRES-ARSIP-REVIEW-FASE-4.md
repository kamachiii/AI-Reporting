# Arsip progres rencana perbaikan review fase 4 (§3gv s.d. §3hh)

> Arsip dari `docs/PROGRES-IMPLEMENTASI.md` (dipindah apa adanya pada 2026-12-04, aturan review 4.8).
> Item fase 4 yang selesai: 4.8, 4.9, 4.4, 4.3, 4.5 dari `RENCANA-PERBAIKAN-REVIEW.md`.
> Riwayat, bukan acuan runtime: cocokkan dengan kode aktif sebelum mengikuti isinya.

## 3gv. Perbaikan review fase 4, batch 14: 4.8 PROGRES dipecah menjadi berkas aktif dan arsip (2026-12-03)

Batch 13 di-commit sebagai `bed2146`.

**Masalah (TD-13).** Berkas ini 893 KB dengan 184 bagian. Pembaca, termasuk agen AI, harus mencari di berkas sebesar itu
dan sering membaca bagian lama yang sudah tidak menggambarkan kode aktif.

**Perubahan.**
- Bagian §1 s.d. §3gf (168 bagian, sampai 2026-12-02) dipindah apa adanya ke
  `docs/archive/PROGRES-ARSIP-HISTORIS.md` (828 KB).
- Bagian §3gg s.d. §3gq (fase 1-2 dan batch 1-9 fase 3 rencana review) dipindah ke
  `docs/archive/PROGRES-ARSIP-REVIEW-FASE-1-3.md` (46 KB).
- Berkas ini menyimpan §0, indeks kode bagian per berkas arsip, dan bagian sejak §3gr (22 KB sebelum bagian ini).
  Aturan di kepala berkas: pindahkan bagian lama ke arsip bila berkas melewati sekitar 50 KB.
- Rujukan diperbarui di `AGENTS.md`, `STATUS.md`, `docs/README.md`, `RENCANA-PERBAIKAN-REVIEW.md`, dan
  `RENCANA-ADMIN-DUA-TINGKAT-DAN-KATEGORI-AKSES.md`.
- Rujukan `docs/PROGRES-IMPLEMENTASI.md#3bx` di metadata KB (`kb_context.py`, `kb_corrections.py`,
  `rollback_definisi_laba.json`) tidak diubah. Itu data KB berversi; mengubahnya menggeser sidik KB. Indeks di awal
  berkas ini mengarahkan §3bx ke arsip historis.

**Bukti.** Skrip pemecah memeriksa bahwa teks setiap bagian (184) ada utuh di salah satu dari tiga berkas. Tidak ada
perubahan kode, jadi suite tidak perlu dijalankan ulang untuk batch ini.

**Menunggu (dilaporkan, tidak diputuskan sendiri).**
- 3.14 (dimensi dataset, `hitung_metrik`, A/B lengan B katalog): butuh provider untuk A/B (kredit habis sejak
  2026-12-03) dan definisi dataset servis detail dari pemilik data.
- 4.6 provider cadangan: keputusan bisnis.

## 3gw. Perbaikan review fase 4, batch 15: 4.9 cicilan A, putih hard-coded diganti token (2026-12-03)

Batch 14 di-commit sebagai `e1ec7e9`.

**Masalah (CR-L).** Komponen memakai warna Tailwind mentah (`bg-white` 265 kali, `text-white` 53 kali) dan
`white` di CSS komponen, sehingga permukaan dan label tidak ikut token tema di `src/index.css`.

**Perubahan.** Nilai tetap sama, hanya sumbernya pindah ke token.
- Token baru di `@theme`: `--color-surface: #ffffff` (kartu, panel, input, dialog) dan `--color-on-danger: #ffffff`
  (label di atas isian bahaya/peringatan).
- `bg-white` (termasuk `hover:`, `peer-checked:`, `/70`, `/80`, `/95`) menjadi `bg-surface`.
- `text-white` di atas primary menjadi `text-on-primary`; di atas merah/rose dan tombol `ConfirmationDialog`
  (amber/error/primary) menjadi `text-on-danger`.
- `tenantKb.css` dan `dbConnection.css`: `background:white` menjadi `var(--color-surface)`, `color:white` menjadi
  `var(--color-on-primary)` atau `var(--color-on-danger)` pada `.kb-button-danger`.

**Bukti.** `grep -rn "white" frontend/src` tidak lagi menemukan warna putih (sisa hanya `white-space` dan kata
`whitelist`). CSS hasil build memuat `.bg-surface{background-color:var(--color-surface)}` dengan `--color-surface:#fff`.
`npm test` 450 lulus, `npm run lint` 0 error dan 4 warning lama (`react-hooks/set-state-in-effect`, tidak di baris yang
diubah), `npm run build` sukses. 87 berkas, perubahan hanya nama kelas/variabel.

**Belum.** Cicilan B (palet status amber/red/emerald/rose ke token semantik) dan cicilan C (hex/rgba di JS dan grafik).

## 3gx. Perbaikan review fase 4, batch 16: 4.9 cicilan B, palet status diganti skala token semantik (2026-12-03)

**Masalah.** 159 kelas memakai palet Tailwind mentah (`bg-red-50`, `text-amber-900`, `border-emerald-200`, `bg-slate-950`,
dan seterusnya). Mengganti nuansa status berarti menyisir puluhan berkas.

**Perubahan.**
- `src/index.css`: 37 token skala status di `@theme`. Nama menyatakan peran, angka shade dipertahankan:
  `danger` (red), `alert` (rose, panel galat percakapan dan hapus riwayat), `caution` (amber), `positive` (emerald),
  `info` (blue), `connector` (violet, ikon koneksi DB), `inert` (slate, blok kode dan status belum terhubung).
  Nilai oklch disalin persis dari `tailwindcss/theme.css`, jadi warna yang dirender sama.
- Semua kelas palet mentah di `.jsx`/`.js` diganti, termasuk varian `hover:`, opasitas (`/70`, `/20`) dan ring.
  Hanya token yang dipakai yang dibuat.
- Skrip penggantian: pola regex atas prefiks utilitas (`bg|text|border|ring|...`) dengan batas kata; tidak ada kelas
  yang dibangun dinamis dari nama palet (`bg-${...}` atau string `'red'`), diperiksa dengan grep.

**Bukti.** `grep -rnE "(red|rose|amber|emerald|blue|violet|slate|green|yellow|orange|gray)-[0-9]" frontend/src`
kosong untuk `.jsx`/`.js`. CSS build memuat utilitas baru, misalnya `.bg-caution-50\/70` dengan `color-mix(...
var(--color-caution-50) 70% ...)` dan fallback hex yang sama dengan `bg-amber-50/70`. `npm test` 450 lulus, lint 0 error
dan 4 warning lama, build sukses.

**Belum.** Cicilan C: hex/rgba di JS (grafik, `utils/auditDiagnosis.js`, `utils/evaluasi.js`, `katalog/gaya.js`,
`evaluasi/umum.js`) dan nilai arbitrer `[#...]` di kelas.

## 3gy. Perbaikan review fase 4, batch 17: 4.9 cicilan C, hex/rgba di grafik dan JS diganti token (2026-12-03)

**Masalah.** Grafik Recharts, utils dan beberapa kelas arbitrer masih menanam hex/rgba (`#e6dfd8`, `#636159`,
`#eee9e3`, palet seri 20 warna, palet batang 6 warna, bayangan `rgba(0,0,0,...)`, scrim modal).

**Perubahan.**
- `src/index.css` `@theme`: `--color-scrim` (#000), `--color-chart-*` (grid, coral, sage, stone, ochre, brick,
  faded-fill/line/point), `--color-switch-off(-line)`, `--color-bar-1..6`, `--color-series-1..20`. Nilai sama dengan
  hex lama.
- Komponen memakai `var(--color-...)`: hex yang sama dengan token lama dipetakan ke token itu (`#e6dfd8` hairline,
  `#636159` muted, `#faf9f5` canvas, `#9e4f35` primary, `#2a6f66` accent-teal, `#fff` surface).
  Berkas: `AdminDashboard`, `DashboardCharts`, `RiwayatPemakaian`, `TrenRun`, `DaftarKasus`, `AnalyticsChart`,
  `AssistantAnswerCard`, `PeriodSeriesChart`, `GrafikBlok`, `WorkspaceModal`, `ModalFrame`, `utils/adminDashboard.js`.
- Alfa memakai `color-mix(in srgb, var(--color-...) N%, transparent)`, setara `rgba` lama: bayangan, kursor grafik
  (primary 6%), scrim `ModalFrame` (alfa 0/50% tetap mengikuti `aktif`, transisi warna tetap jalan).
- `tenantKb.css`, `dbConnection.css`: bayangan `rgb(20 20 19 / N%)` menjadi `color-mix` dengan `--color-ink`.
- `tests/animasiModal.test.js`: pola teks sumber scrim disesuaikan ke bentuk token; maksud tes (latar menggelap
  bertahap dari `aktif`) tidak berubah.

**Bukti.** `grep -rnoE "#[0-9a-fA-F]{3,8}\b|rgba?\(" frontend/src --include=*.jsx --include=*.js` kosong;
`bg-white`/`text-white` nol sejak §3gw; CSS komponen tanpa hex/`white`. Di browser lokal, `<rect fill="var(--color-series-3)">`
dihitung `rgb(69, 107, 160)` (= `#456ba0`) dan `color-mix(... var(--color-primary) 6% ...)` menjadi primary alfa 0,06,
jadi atribut SVG Recharts menerima token. `npm test` 450 lulus, lint 0 error dan 4 warning lama, build sukses.

**Batas.** Grafik dashboard admin dan chat tidak dibuka dalam sesi login (hanya halaman login dan pemeriksaan gaya
terhitung). Hex tersisa hanya di `src/index.css` sebagai definisi token. 4.9 selesai.

## 3gz. Perbaikan review fase 4, batch 18: 4.4 cicilan A, AssistantAnswerCard dipecah (2026-12-03)

Batch 15-17 (4.9) di-commit sebagai `d205494`, `567c139`, `2e77d41`.

**Masalah.** `AssistantAnswerCard.jsx` 1.700 baris: pemformat, parser markdown, grafik, KPI, catatan presentasi, tabel
dan komponen utama dalam satu berkas.

**Perubahan.** Kode dipindah apa adanya ke `src/components/User/jawaban/`; berkas utama tinggal 574 baris.
- `formatJawaban.js` (JS murni): `formatDurasi`, `formatHeaderKolom`, `bersihkanRingkasan`, `formatTanggalWaktu`,
  `formatSel`, `formatCompactAxis` beserta kamus label.
- `NarasiMarkdown.jsx`: parser markdown, `MarkdownNarrativeContent`, `FormattedExecutiveAnalysis`.
- `GrafikHasil.jsx`: blok grafik, `SilentChartErrorBoundary`, tooltip, `ChartViewport`, palet batang. Recharts tetap di
  balik `lazy(() => import('../AnalyticsChart'))`; chunk awal tetap 377 KB.
- `KpiMetricBanner.jsx`, `CatatanPresentasi.jsx` (`CatatanFilterBatalRetur`, `KonteksPresentasi`).
- `useTabelHasil.js` (state pencarian/urutan/halaman + turunan) dan `TabelHasil.jsx` (markup tabel, paginasi,
  tombol ekspor/salin). State sengaja tetap dipegang induk lewat hook: kalau dipindah ke `TabelHasil`, beralih ke mode
  grafik akan me-unmount tabel dan mereset pencarian/urutan.
- Satu-satunya perubahan teks: `currentTab.column_metadata || answer.column_metadata` di blok grafik menjadi prop
  `columnMetadata` dengan nilai yang sama.
- Tes sumber-teks diarahkan ke berkas baru: `chartLoading` (batas lazy kini di `GrafikHasil.jsx`, kartu tetap tanpa
  impor recharts), `formatAngka`, `summaryText`; komentar lokasi di tiga tes lain diperbarui.
- `frontend/scripts/renderSetara.mjs`: render SSR (Vite `ssrLoadModule` + `react-dom/static`, tanpa dependency baru)
  kartu jawaban untuk sampel jawaban nyata; dipakai sebelum/sesudah refaktor.

**Bukti.**
- Render setara: 150 jawaban asisten nyata dari `messages` core DB lokal (dibaca read-only, tidak di-commit), dipilih
  beragam (status, multi-tab, blok, parsial, klarifikasi). Markup sebelum (dua kali, stabil) dan sesudah identik byte per
  byte (1.204.313 karakter, 0 galat).
- Interaksi: versi lama (salinan sementara dari HEAD) dan baru dirender berdampingan di dev server untuk 4 jawaban besar
  (38-500 baris). Setelah urut naik, urut turun, halaman 2, pencarian, mode grafik, kembali ke tabel, DOM keduanya sama di
  tiap langkah, dan pencarian bertahan setelah beralih grafik/tabel. Berkas sementara dihapus.
- `npm test` 450 lulus, lint 0 error dan 4 warning lama (berkas baru tanpa warning), build sukses; recharts tetap di
  chunk `BarChart`/`LineChart` terpisah.

**Batas.** Tidak diuji dalam sesi login (tidak ada kredensial uji di repo); tombol jelaskan/ekspor yang memanggil API
tidak diklik. Sampel lokal tidak memuat jawaban multi-tab dengan >25 baris, jadi perpindahan tab domain hanya dicek di
render awal.

## 3ha. Perbaikan review fase 4, batch 19: 4.4 cicilan B, RolePerusahaanTab dipecah (2026-12-03)

**Masalah.** `RolePerusahaanTab.jsx` 1.032 baris dalam satu komponen: daftar role, panel hak kategori, dan tiga modal.

**Perubahan.** JSX dipindah apa adanya ke komponen di direktori yang sama; state, efek, dan handler tetap di induk
(induk kini 598 baris). Props tiap komponen = identifier bebas blok itu (dari `no-undef` ESLint), jadi tidak ada logika
yang berubah tempat.
- `RolePerusahaanDaftar.jsx` (daftar role), `RolePerusahaanHakPanel.jsx` (panel hak kategori; `renderKategoriNode`
  tetap fungsi induk dan diteruskan sebagai prop), `RolePerusahaanSimpanModal.jsx`, `RolePerusahaanBuatModal.jsx`,
  `RolePerusahaanSetelanModal.jsx`.
- `kategori/gayaKategori.js`: `LABEL_BADGE` yang sebelumnya disalin di `RolePerusahaanTab`, `KategoriTab`, dan
  `DelegasiTab` kini satu konstanta.
- `tests/tabSubjek.test.js`: peta tab `perusahaan` memuat berkas baru supaya pemeriksaan endpoint per tab tetap
  mencakup seluruh bagian tab.

**Bukti.**
- Render setara di dev server: versi HEAD (salinan sementara) dan versi baru dirender bergantian dengan objek `api`
  di-mock (perusahaan, pohon kategori 3 tingkat, 3 role, 2 cabang, grant per cabang). Skenario 13 langkah: muat awal,
  pilih role, centang node, buka modal simpan, simpan, buka modal buat role dan isi, batal, cari, buka dan tutup modal
  setelan cakupan, buka pemilih cabang. Di tiap langkah markup tab, markup modal di portal, dan log panggilan API sama
  persis; diulang dua kali dengan urutan berganti, dan versi lama konsisten dengan dirinya sendiri. Berkas sementara
  dihapus.
- `npm test` 450 lulus, lint 0 error dan 4 warning lama, build sukses.

**Batas.** Data mock sintetis, bukan respons backend: membuat token admin lokal untuk menangkap respons nyata ditolak
pengaman sesi, jadi tidak dilakukan. Uji ini membandingkan versi lama dan baru dengan masukan yang sama, bukan
ketepatan data.

## 3hb. Perbaikan review fase 4, batch 20: 4.4 cicilan C, KategoriTab dipecah (2026-12-03)

**Masalah.** `KategoriTab.jsx` 962 baris: katalog pohon, sumber data, pratinjau aktivasi, panel pemetaan, dua modal.

**Perubahan.** Cara yang sama dengan §3ha: JSX dipindah apa adanya, state dan handler tetap di induk (kini 450 baris).
- `KategoriKatalog.jsx` (beserta `NodePohon`, yang hanya dipakai di sana), `KategoriSumberData.jsx`,
  `KategoriPratinjauAktivasi.jsx`, `KategoriPemetaanPanel.jsx`, `KategoriTambahModal.jsx`, `KategoriUbahModal.jsx`.
- `tests/tabSubjek.test.js`: peta tab `kategori` memuat berkas baru.

**Bukti.**
- Render setara di dev server dengan `api` di-mock (pohon 3 tingkat, 2 sumber, katalog 130 objek berhalaman, objek
  terpetakan, pratinjau aktivasi). Skenario 19 langkah: cari dan bersihkan pohon, buka/isi/batal modal tambah, ubah nama
  dan simpan, buka sumber data, kelola pemetaan, pilih 3 objek, halaman berikutnya, cari objek, tab terpetakan, lepas,
  tutup panel, pratinjau aktivasi, hapus node. Markup tab, markup modal, dan log panggilan API sama di setiap langkah;
  run lama/baru diulang bergantian dan versi lama konsisten dengan dirinya sendiri.
- Catatan uji: panel browser tersembunyi menahan `requestAnimationFrame` yang dipakai `ModalFrame`, sehingga snapshot
  modal sempat tidak deterministik (versi lama pun berbeda antar-run). Selama uji, rAF di halaman diganti `setTimeout`
  16 ms untuk kedua versi; setelah itu semua langkah deterministik. Berkas sementara dihapus.
- `npm test` 450 lulus, lint 0 error dan 4 warning lama, build sukses.

**Batas.** Data mock sintetis (lihat §3ha). Alur yang memanggil `notify`/unduh pratinjau tidak dicek isi berkasnya.
4.4 selesai untuk tiga komponen yang disebut rencana; komponen lain di atas 400 baris (`UserWorkspace`,
`GlobalKbManager`, `AIQuotasPage`) belum termasuk.

## 3hc. Perbaikan review fase 4, batch 21: 4.3 cicilan A, SQL delapan router dipindah ke service (2026-12-03)

**Masalah.** Router admin menjalankan SQL dan transaksi sendiri (TD-17): 175 SQL di 21 berkas router, dengan
`HTTPException` dilempar dari dalam transaksi. Aturan data tersebar dan tidak bisa dipakai ulang tanpa lewat HTTP.

**Perubahan.** Delapan router terkecil kini tanpa SQL langsung (45 SQL dipindah apa adanya, termasuk transaksi):
`companies` (19), `db_connections` (10), `users` (5), `errors` (4), `knowledge_base` (3), `kategori` (2),
`db_status` (1), `ai_metrics` (1).
- Pola: router tetap mengambil pool (`get_core_pool` milik router, yang dipatch tes) dan meneruskannya ke service.
  Service menolak dengan galat domain `app/services/galat_domain.py` (`TidakDitemukan` 404, `PermintaanDitolak` 400,
  `Bentrok` 409, `TidakValid` 422). Router memetakannya lewat `app/core/galat_http.galat_http()` menjadi
  `HTTPException` dengan status dan detail yang sama persis. Galat lain tidak disentuh.
- Service baru: `perusahaan_cabang_data.py`, `registry_database_data.py` (juga `merge_connection_source`, diekspor
  ulang router). Fungsi baru di service yang ada: `pengguna_admin` (alur buat/ubah/status/hapus pintu admin sistem),
  `admin_error_incidents` (ringkasan, daftar, ubah status), `knowledge_base` (baca/simpan KB tenant),
  `kategori_grant` (sumber aktif, cek cabang aktif; diekspor `kategori_akses`), `admin_report_scope` (`tenant_ada`).
- Enkripsi password registry tetap di router (tes mengganti `encrypt_credential` milik router); service menerima nilai
  terenkripsi atau None. Audit admin (`audit_admin`, `tulis_audit`) tetap di router.
- `tests/test_sql_router_integrasi.py`: modul tujuan didaftarkan di `SERVICE_PINDAHAN` dan dipindai seperti router,
  jadi SQL yang pindah tetap di-PREPARE (tersusun naik 165 ke 204 karena SQL lama di modul itu ikut terpindai). Dua
  kontrak baru: `SQL_ROUTER_MAKS` (ratchet, jumlah SQL per router hanya boleh turun; router baru harus 0) dan modul
  terdaftar wajib ada dan berisi SQL. `DINAMIS_TERUJI` dikunci ulang: `admin/errors.py` 2 menjadi
  `services/admin_error_incidents.py` 2, plus `services/pengguna_admin.py` 1 dengan tes baru
  `test_sql_dinamis_perbarui_pengguna_semua_kolom` (8 kombinasi email/role/sandi).
- Tes statis yang membaca sumber router diarahkan ke fungsi service (alasan: kodenya pindah, isi pemeriksaan sama):
  `test_role_scope_validation` (current_role selalu diambil di badan transaksi), `test_token_version` (admin terakhir
  dicek dengan `conn` di dalam transaksi), `test_tenant_soft_delete` (registry mengabaikan tenant diputus).
- `tests/test_galat_domain.py`: pemetaan status/detail, galat lain diteruskan, penolakan di dalam transaksi service
  tetap 404 dengan pesan lama dan tidak menulis apa pun.

**Bukti.** `pytest tests/` 3731 lulus (16 skip lama); `-m contract` 816 lulus; snapshot rute dan inventaris kontrak
hijau; integrasi `CORE_DB_NAME=ci_uji` 24 lulus (12 skip: fixture audit gitignored, tenant TST_01 tak terjangkau);
`compileall` bersih. Rute tidak berubah.

**Batas.** Tidak ada uji HTTP langsung ke backend lokal (membuat token admin ditolak, lihat §3ha); bukti lewat tes unit
dengan pool palsu dan PREPARE/eksekusi integrasi di skema core. Sisa 130 SQL di 12 router: `roles` 21, `tenants` 20,
`delegasi` 13, `chat_templates` 13, `ai_configs` 12, `global_kb` 10, `perusahaan` 9, `chat` 9, `audit_logs` 7,
`eval` 7, `ai_quotas` 5, `auth` 4. `pengguna_admin` dan beberapa service lama masih melempar `HTTPException`
langsung; diseragamkan saat routernya dipindah.

## 3hd. Perbaikan review fase 4, batch 22: 4.3 cicilan B, audit_logs dan ai_quotas tanpa SQL langsung (2026-12-03)

**Perubahan.** Pola §3hc untuk dua router dengan SQL dinamis (12 SQL pindah apa adanya):
- `admin/audit_logs` (7) ke `app/services/audit_log_data.py`: `cari_log` (penyusun WHERE/ORDER dari kolom tetap dan
  parameter $n, termasuk penolakan `sort_by` tak dikenal 400), `opsi_log`, `detail_log` (404 lama). Validasi
  tanggal dan status hasil tetap di router.
- `admin/ai_quotas` (5) ke `app/services/kuota_ai_data.py`: `daftar_kuota`, `ubah_kuota` (404/422 lama lewat
  `TidakDitemukan`/`TidakValid`), `reset_kuota`, beserta `_harga_usd_tersedia` dan pembantu format. Penolakan payload
  kosong tetap di router.
- Pemindai: kedua modul masuk `SERVICE_PINDAHAN`; `DINAMIS_TERUJI` dikunci ulang (`admin/audit_logs.py` 2 menjadi
  `services/audit_log_data.py` 2, `admin/ai_quotas.py` 1 menjadi `services/kuota_ai_data.py` 1). Tes integrasi
  `test_sql_dinamis_update_kuota_semua_kolom` kini mengganti `_harga_usd_tersedia` di modul service (alasan: fungsinya
  pindah; tes endpoint audit log tidak berubah karena tetap memanggil router).

**Bukti.** `pytest tests/` 3737 lulus (16 skip lama); `-m contract` 816 lulus; snapshot rute dan inventaris hijau;
integrasi `ci_uji` 24 lulus (12 skip lama); `compileall` bersih. SQL tersusun yang di-PREPARE tetap 204.

**Batas.** Seperti §3hc (tanpa uji HTTP langsung). `admin/eval` ditunda: 602 baris dengan validasi bercampur di dalam
`try` dan tes yang mengganti internal router (`_resolve_tenant_atau_404`, `jalankan_eval`, `_VARIAN_KOLOM_RUN`).
Sisa 118 SQL di 10 router: `roles` 21, `tenants` 20, `delegasi` 13, `chat_templates` 13, `ai_configs` 12,
`global_kb` 10, `perusahaan` 9, `chat` 9, `eval` 7, `auth` 4.

## 3he. Perbaikan review fase 4, batch 23: 4.3 cicilan C, global_kb, perusahaan, eval, dan auth tanpa SQL langsung (2026-12-03)

**Perubahan.** 30 SQL dari empat router dipindah apa adanya:
- `admin/global_kb` (10) ke `app/services/kb_global_data.py` (statistik, daftar berfilter, buat/ambil/ubah/hapus; 404
  dan 422 cakupan global lewat galat domain). Pemeriksaan cakupan saat membuat item tetap di router.
- `admin/perusahaan` (9) ke `app/services/perusahaan_admin_data.py`, `admin/eval` (7) ke `app/services/eval_data.py`,
  `auth` (4) ke `app/services/akun_login_data.py`. Ketiganya modul query tipis: keputusan wewenang (wilayah admin,
  403/404 dan pesannya), validasi kasus golden set, verifier SQL acuan, audit, bcrypt, batas percobaan login, dan
  token tetap di router supaya aturan keamanan terbaca bersama endpoint-nya. Transaksi buat/ubah akun pintu
  perusahaan pindah ke service. Nama lama `_SQL_LINGKUP_AKUN` dan `_KOLOM_CASE` tetap ada sebagai alias.
- Pemindai: empat modul masuk `SERVICE_PINDAHAN`; `DINAMIS_TERUJI` dikunci ulang (`admin/global_kb.py` 2 dan
  `admin/eval.py` 2 menjadi `services/kb_global_data.py` 2 dan `services/eval_data.py` 2). Tes varian kolom run eval
  kini mengganti `eval_data.VARIAN_KOLOM_RUN` (alasan: konstantanya pindah). `test_token_version` memeriksa SQL
  token_version di `akun_login_data` dan bahwa login serta /me memakainya.

**Bukti.** `pytest tests/` 3737 lulus (16 skip lama); `-m contract` 816 lulus; snapshot rute dan inventaris hijau;
integrasi `ci_uji` 24 lulus (12 skip lama); `compileall` bersih. SQL tersusun yang di-PREPARE tetap 204; tes login
(enumerasi, gerbang perusahaan aktif, batas laju, token version) hijau tanpa diubah kecuali yang disebut.

**Batas.** Tanpa uji HTTP langsung (lihat §3hc). Sisa 88 SQL di 6 router: `roles` 21, `tenants` 20, `delegasi` 13,
`chat_templates` 13, `ai_configs` 12, `chat` 9.

## 3hf. Perbaikan review fase 4, batch 24: 4.3 cicilan D, chat_templates, ai_configs, dan delegasi tanpa SQL langsung (2026-12-03)

**Perubahan.** 38 SQL dari tiga router dipindah apa adanya:
- `chat_templates` (13) ke `app/services/template_data.py`. Klaim item eksekusi (baris dikunci FOR UPDATE, status
  `running` sebelum pekerjaan berbayar) pindah utuh dengan galat domain baru `Terlarang` (403) untuk cabang di luar
  penugasan; pesan 404/409 sama. Validasi isian dan pemanggilan chat tetap di router.
- `admin/ai_configs` (12) ke `app/services/ai_config_data.py`, modul query tipis. Enkripsi/dekripsi kunci, aturan
  kunci tersimpan hanya untuk tujuan yang sama (anti-SSRF), satu konfigurasi global, dan pesan HTTP tetap di router.
- `admin/delegasi` (13) ke `app/services/delegasi_admin.py`: pengangkatan/pencabutan admin platform dan perusahaan
  beserta kunci FOR UPDATE dan audit wajib di transaksi yang sama. Pemeriksaan hak root tetap di router.
- Dua query identik digabung (ambil template milik user; ambil username target delegasi), jadi SQL tersusun yang
  di-PREPARE menjadi 202 dengan teks yang sama tetap tercakup.
- Tes: `test_admin_audit_helper` memeriksa audit wajib di fungsi service delegasi (alasan: transaksinya pindah);
  `test_galat_domain` mencakup 403. Pemindai: dua modul baru di `SERVICE_PINDAHAN`, `admin/delegasi.py` 1 dinamis
  menjadi `services/delegasi_admin.py` 1 (masih dijalankan tes endpoint `test_sql_dinamis_errors_delegasi_global_kb`).

**Bukti.** `pytest tests/` 3738 lulus (16 skip lama); `-m contract` 816 lulus; snapshot rute dan inventaris hijau;
integrasi `ci_uji` 24 lulus (12 skip lama); `compileall` bersih.

**Batas.** Tanpa uji HTTP langsung (lihat §3hc). Sisa 50 SQL di 3 router: `roles` 21, `tenants` 20, `chat` 9.

## 3hg. Perbaikan review fase 4, batch 25: 4.3 cicilan E, chat, tenants, dan roles tanpa SQL langsung; 4.3 selesai (2026-12-03)

**Perubahan.** Sisa 50 SQL dari tiga router dipindah apa adanya, sehingga seluruh router di `app/routers` kini tanpa
SQL langsung (ratchet `SQL_ROUTER_MAKS` 0 untuk semua berkas):
- `chat` (9) ke `app/services/percakapan_data.py`: riwayat percakapan (selalu dibatasi `user_id` pemilik) dan daftar
  cabang chat. Pemeriksaan cabang penugasan dan pesan HTTP tetap di router; `_SQL_CABANG_CHAT` tetap sebagai alias.
- `admin/tenants` (20) ke `app/services/tenant_admin_data.py`. Hapus permanen (kunci FOR UPDATE, DELETE, audit wajib
  satu transaksi) pindah utuh dengan galat domain 404/400 berpesan sama; pemeriksaan admin root, validasi lapisan
  akses, introspeksi skema, dan batas waktu 4 detik tetap di router. `_SQL_SAMBUNG_ULANG` tetap sebagai alias.
- `admin/roles` (21) ke `app/services/role_admin_data.py`, modul query tipis (pembuatan role dua INSERT satu
  transaksi ikut pindah). Validasi pola tabel/kolom, katalog skema, dan audit tetap di router.
- Tes yang memeriksa sumber diarahkan ke kode pindahan dengan alasan tertulis: `test_tenant_soft_delete` (filter
  `diputus_pada IS NULL` di `daftar_tenant`/`lapisan_akses`), `test_admin_audit_helper` (audit wajib di
  `tenant_admin_data.hapus_permanen`). Pemindai: tiga modul baru di `SERVICE_PINDAHAN`.

**Bukti.** `pytest tests/` 3738 lulus (16 skip lama); `-m contract` 816 lulus; snapshot rute dan inventaris hijau;
integrasi `ci_uji` 24 lulus (12 skip lama), termasuk PREPARE seluruh SQL pindahan; `compileall` bersih.

**Batas.** Tanpa uji HTTP langsung (lihat §3hc). 4.3 selesai menurut kriteria rencana (router tanpa SQL langsung, tes
integrasi hijau); service masih berupa modul query per router, belum lapisan domain bersama.

## 3hh. Perbaikan review fase 4, batch 26: 4.5 token sesi di cookie HttpOnly plus CSRF (2026-12-03)

**Akar masalah (CR-M18).** Frontend menyimpan JWT di `localStorage` dan mengirimnya lewat header Bearer, jadi
skrip apa pun yang berjalan di halaman (XSS, dependency tercemar) bisa membaca dan membawa token keluar.

**Perubahan.**
- Backend `app/core/security.py`: `oauth2_scheme` kini `_KredensialSesi` (turunan HTTPBearer, jadi OpenAPI dan
  identitas dependency semua guard tetap sama). Urutannya: header Bearer lebih dulu (klien non-browser, skrip,
  tes), lalu cookie `dms_sesi`. Untuk cookie, metode selain GET/HEAD/OPTIONS wajib membawa `X-CSRF-Token` =
  HMAC-SHA256(secret, token sesi). Token CSRF terikat ke sesi: tidak bisa dibuat tanpa secret dan tidak bisa
  ditimpa lewat cookie dari subdomain lain. Tanpa header yang cocok jawabannya 403, bukan 401, jadi tidak memicu
  logout paksa.
- `app/routers/auth.py`: `/auth/login` memasang cookie HttpOnly, SameSite dan Secure dari konfigurasi, Path=/, umur
  sama dengan JWT, dan mengembalikan `csrf_token`. `access_token` tetap di body untuk klien non-browser; frontend
  tidak menyimpannya. `/auth/me` mengembalikan `csrf_token` hanya untuk sesi cookie. Rute baru `POST /auth/logout`
  (publik, hanya menghapus cookie). Pencabutan semua sesi tetap lewat `token_version` (review 1.15).
- Konfigurasi baru `AUTH_COOKIE_SECURE` (bawaan false, wajib true di HTTPS) dan `AUTH_COOKIE_SAMESITE` (bawaan
  lax), tercatat di `.env.example`.
- Frontend:
  - `services/api.js`: `withCredentials`; token CSRF hanya di memori (dari login, atau dimuat ulang sekali dari
    `/auth/me` setelah halaman dimuat ulang) dan dipasang interceptor untuk metode yang mengubah data. Stream chat
    `fetch` memakai `credentials: 'include'` plus header CSRF. Bawaan URL API mengikuti host halaman supaya cookie
    SameSite=Lax tetap satu situs (localhost dengan localhost, 127.0.0.1 dengan 127.0.0.1).
  - `utils/sesi.js`: localStorage hanya profil tampilan; `access_token` lama dibersihkan, `csrf_token` tidak
    disimpan. `App.jsx` memakai `bacaProfilTersimpan`, logout memanggil `/auth/logout`.
- Tes dan snapshot:
  - Tes kontrak baru `tests/test_sesi_cookie_csrf.py`, 13 kasus: cookie untuk GET, CSRF wajib untuk
    POST/PUT/DELETE, CSRF sesi lain/palsu ditolak, Bearer tetap jalan, atribut cookie login, Secure dari
    konfigurasi, logout menghapus cookie, `/auth/me`.
  - `tests/sesi.test.js` diperbarui: tidak ada token di localStorage.
  - Snapshot rute dan matriks otorisasi mendapat `POST /auth/logout publik`. Alasan: rute baru; logout tidak membaca
    atau mengubah data, jadi ditambahkan ke `_PUBLIK_DIIZINKAN`.
  - Inventaris kontrak mendapat modul baru.
- E2E Playwright:
  - Spec mock lama tidak lagi menulis `access_token`, dan mocknya mengizinkan credentials dan header CSRF.
  - `qa_admin` memakai `page.request` (berbagi cookie) plus CSRF dari `/auth/me`.
  - Spec baru `e2e/sesi-cookie.spec.mjs`.

**Bukti.**
- E2E nyata `e2e/sesi-cookie.spec.mjs` terhadap uvicorn 8000 dan Vite 5173 (Edge terpasang, `PW_CHANNEL=msedge`,
  karena browser bawaan Playwright belum diunduh): 5 lulus, diulang setelah backend dijalankan ulang dengan kode
  akhir. Skenario: login (cookie HttpOnly SameSite=Lax, tanpa token di localStorage maupun `document.cookie`,
  bertahan setelah muat ulang); tulis lewat cookie (tanpa CSRF 403, CSRF palsu 403, CSRF benar lolos ke validasi
  422 tanpa membuat data); aksi tulis dari modul API setelah muat ulang membawa CSRF yang dimuat dari `/auth/me`;
  logout (cookie hilang, kembali ke login, `/auth/me` 403); sesi tidak sah (cookie rusak, jalur 401 yang sama
  dengan token kedaluwarsa: kembali ke login dengan pemberitahuan).
- Backend: `pytest tests/` 3751 lulus (16 skip lama); `-m contract` 829 lulus; snapshot rute dan inventaris hijau;
  integrasi `ci_uji` 24 lulus (12 skip lama); `compileall` bersih.
- Frontend: `npm test` 453 lulus; lint tanpa warning baru (4 warning lama); `npm run build` sukses.

**Batas.**
- Token dengan tanda tangan kedaluwarsa tidak dibuat di E2E (membuat JWT lokal tidak diizinkan). Jalur
  `ExpiredSignatureError` tetap 401 di guard yang sama, dan frontend menangani setiap 401 dengan cara yang sama
  seperti cookie rusak di atas.
- Empat spec mock lama (`admin-status-controls`, `admin-kb-navigation`, `company-active-parent-gate`,
  `admin-error-center`) sudah gagal sebelum perubahan ini: diuji dengan kode sebelum perubahan dan hasilnya sama.
  Profil tiruannya tidak memuat flag admin baru, jadi halaman jatuh ke workspace chat. Kegagalan ini dicatat, tidak
  diperbaiki di batch ini.
- Deployment: frontend dan API harus satu situs (SameSite=Lax) dan memakai HTTPS dengan `AUTH_COOKIE_SECURE=true`.
  Bila beda situs, cookie tidak terkirim dan setiap permintaan menjadi 403.

