# Progres Implementasi — DMS AI Platform

> Dokumen kontinuitas. Ringkasan satu halaman ada di `STATUS.md`; berkas ini memuat bagian progres terbaru.
> Tambahkan bagian baru di akhir setiap selesai satu fase. Bila berkas ini melewati sekitar 50 KB, pindahkan
> bagian lama apa adanya ke `archive/` dan perbarui indeks di bawah (review 4.8).

## 0. Cara cepat paham konteks (5 menit)

Pada branch `master`, chat platform dan evaluasi golden-set memakai Vanna.
Desain dua-tier dan SQL Memory replay pada catatan fase lama adalah sejarah,
bukan routing aktif. SQL Memory replay otomatis nonaktif.

1. Baca `AGENTS.md` untuk urutan sumber kebenaran dan batas keselamatan.
2. Cocokkan perilaku runtime dengan kode aktif, terutama `backend/app/routers/chat.py`,
   `backend/app/services/vanna_engine.py`, serta router admin yang terkait.
4. Baca bagian progres yang relevan: §3dh untuk status akses perusahaan/cabang,
   registry dan pemetaan; §3do untuk mode izin tabel dan skema sumber besar;
   §3db untuk evaluasi golden-set melalui Vanna.
4. Baca `docs/KB-GLOBAL-DAN-TENANT.md` untuk pemisahan KB dan
   `docs/PERTANYAAN-KONFIRMASI-DEFINISI-DMS.md` untuk definisi bisnis yang belum disahkan.
5. Bagian §1–§3 lama, handbook dan desain pipeline dua-tier adalah riwayat.
   Gunakan sebagai konteks, bukan sebagai status implementasi atau instruksi runtime.

## Indeks bagian di arsip

Rujukan lama seperti `PROGRES §3cm` atau `PROGRES-IMPLEMENTASI.md#3bx` (juga di metadata KB) menunjuk ke bagian
yang kini ada di berkas arsip berikut. Cari judul `## <kode>.` di berkas itu.

- `archive/PROGRES-ARSIP-HISTORIS.md`: §1; §2; §3; §3b; §3c; §3d; §3e; §3f; §3g; §3h; §3i; §3j; §3k; §3t; §3u; §3x; §3y; §3aa; §3al; §3am; §4; §5; §6; §7; Catatan POC Vanna — transparansi cakupan; Catatan POC Vanna — timing provider dan ; Catatan POC Vanna — lewati finalisasi LL; Catatan POC Vanna — UI presentasi dan ve; Catatan integrasi Agent Vanna SDK ke Cha; Verifikasi lanjutan Vanna untuk pengguna; Koreksi KB Vanna untuk analitik servis (; Validasi fanout TST_01 dan isolasi laten; Pemahaman perbandingan lintas-domain dan; Guard semantik servis 20K dan batas iter; Review jalur tool dan observabilitas pro; Cakupan perbandingan beberapa paket serv; E2E ulang fanout TST_01 dan regresi temp; Validasi ulang fanout dan latency provid; Koreksi kebijakan verifier dan audit pen; Jawaban analitik berbasis rincian dan pe; §3ao; §3aq; §3ar; §3as; §3ba; §3bp; §3bq; §3br; §3bs; §3bt; §3bu — Ketepatan Vanna, KB cabang dan kl; §3bv — Cakupan, sumber metrik dan SQL se; §3bw — Nama dan tipe unduhan Excel (2026; §3bx — Audit fakta KB Global, tenant dan; §3by — Koreksi sumber panduan dan teks K; §3bz — Koreksi KB, salinan vector dan su; §3ca — Audit KB fisik TST_02 dan TST_03 ; §3cb — KB Global portable dan dokumen te; §3cc — Ketepatan Vanna setelah pemisahan; §3cd — Pertanyaan pemilik DMS dan eksplo; §3ce — Diagnosis refresh dan Dinamika Tr; §3cf; §3cg; §3ch; §3ci; §3cj; §3ck; §3cl; §3cm; §3cn; §3co; §3cp; §3cq; §3cr; §3cs; §3ct; §3cu; §3cv; §3cw; §3cx; §3cy; §3cz; §3da; §3db; §3dc; §3dd; §3de; §3df; §3dg; §3dh; §3di; §3dj; §3dk; §3dl; §3dm; §3dn; §3do; §3dp; §3dq; §3dr; §3ds; §3dt; §3du; §3dv; §3dw; §3dx; §3dy; §3dz; §3ea; §3eb; §3ec; §3ed; §3ee; §3ef; §3eg; §3eh; §3ei; §3ej; 3dz+. Kolom sensitif menyatu ke kategori; §3ea; §3ek; §3el; §3em; §3en; §3eo; §3ep; §3eq; §3er; §3es; §3et; §3eu; §3ev; §3ew; §3ex; §3ey; §3ez; §3fa; §3fb; §3fc; §3fd; §3fe; §3ff; §3fg; §3fh; §3fi; §3fj; §3fk; §3fl; §3fm; §3fn; §3fo; §3fp; §3fq; §3fr; §3fs; §3ft; §3fu; §3fv; §3fw; §3fx; §3fy; §3fz; §3ga; §3gb; §3gc; §3gd; §3ge; §3gf
- `archive/PROGRES-ARSIP-REVIEW-FASE-1-3.md`: §3gg; §3gh; §3gi; §3gj; §3gk; §3gl; §3gm; §3gn; §3go; §3gp; §3gq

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

## 3hi. Perbaikan review fase 4, batch 27: 4.1 tahap 1, dua tahap keluar dari `_jalankan_mode_vanna_sdk` (2026-12-03)

**Arah 4.1 (TD-18).** `_jalankan_mode_vanna_sdk` (969 baris) dan `bangun_agent` (867 baris) dipecah per tahap,
satu cicilan kecil per batch, tanpa mengubah perilaku. Kode dipindah apa adanya ke fungsi privat di modul yang
sama, supaya nama global yang ditambal tes (`previous_result_context`, `simpan_pesan`, `tulis_audit`, dan
lainnya) tetap dicari di `vanna_engine`.

**Perubahan.**
- `_hidrasi_riwayat` berisi riwayat milik user, frame semantik aktif dari pesan asisten terakhir (permintaan,
  bukti hasil, klarifikasi tertunda, rujukan query_id), dan pemulihan permintaan aktif konteks native. Fungsi ini
  mengembalikan `(owned_id, history)`.
- `_jawab_dimensi_mekanik_kosong` berisi jawaban preflight tanpa Agent saat data mekanik kosong: respons, simpan
  percakapan, audit, dan event `selesai`. Variabel penampung galat (`sql`, `verifier_trace`) tetap diisi di fungsi
  utama sebelum pemanggilan, supaya audit kegagalan membawa nilai yang sama.
- Kesetaraan jalur galat diperiksa: bila tahap hidrasi gagal di tengah, `owned_id` fungsi utama kini tetap None.
  Satu-satunya pemakainya di penangan galat adalah `_simpan_konteks_gagal_vanna`, yang langsung berhenti saat
  `request_spec` belum ada (kondisi pada tahap itu). Hasilnya identik.
- `_jalankan_mode_vanna_sdk` turun dari 969 ke 886 baris. Tes pemeriksa sumber tidak diubah.

**Bukti.**
- Tes rekaman pipeline (3.13): 25 lulus, 6 skip disengaja (kasus yang gagal saat direkam).
- `pytest tests/` 3751 lulus (16 skip lama); `-m contract` 829 lulus; snapshot rute dan inventaris hijau;
  integrasi `ci_uji` 24 lulus (12 skip lama); `compileall` bersih.

**Batas.** Belum ada A/B golden set dengan provider hidup (saldo provider masih menahan 3.14 dan 4.6). Buktinya
hanya rekaman offline dan suite. Tahap berikutnya: penyusunan `request_spec` (pewarisan native, cakupan
templat, rujukan hasil), lalu fanout per tab, lalu `bangun_agent`.

## 3hj. Perbaikan review fase 4, batch 28: 4.1 tahap 2, penyusunan `request_spec` keluar dari `_jalankan_mode_vanna_sdk` (2026-12-03)

**Perubahan.**
- `_susun_permintaan` berisi kontrak permintaan v2, dipindah dengan urutan yang sama: intent dari riwayat, cakupan
  formulir templat, pewarisan permintaan aktif native (cakupan templat diterapkan sekali lagi), diskusi hasil
  sebelumnya, lalu rujukan `query_id`/tab hasil sebelumnya. Keluarannya `intent_question`, `request_spec`, dan
  `prior_result` (tidak ada variabel tahap lain yang dipakai sesudahnya).
- Jalur galat dijaga identik. Penangan galat fungsi utama memakai `request_spec` yang sudah tersusun (audit
  `request_context` dan `_simpan_konteks_gagal_vanna`). Karena itu tahap ini mengisi penampung
  `_PermintaanTersusun` bertahap, dan fungsi utama menyalin `request_spec` di blok `finally`. Bila
  `native_store.load_state()` gagal, permintaan yang sudah tersusun tetap tercatat seperti sebelumnya.
- `prior_evidence` (`_bukti_putaran_sebelumnya`) tetap di fungsi utama karena dijaga tes pemeriksa sumber.
- `_jalankan_mode_vanna_sdk` turun dari 886 ke 864 baris (969 sebelum 4.1).
- Tes baru `tests/test_vanna_tahap_engine.py` (4 kasus): tahap 2 gagal tetap meninggalkan permintaan tersusun;
  tanpa native, hasilnya sama dengan `request_context` langsung; urutan `finally` di fungsi utama; hidrasi tanpa
  percakapan menghasilkan kosong.

**Bukti.** Tes rekaman pipeline 25 lulus (6 skip disengaja); `pytest tests/` 3755 lulus (16 skip lama); `-m contract` 829 lulus;
snapshot rute dan inventaris hijau; integrasi `ci_uji` 24 lulus (12 skip lama); `compileall` bersih.

**Batas.** Seperti §3hi: belum ada A/B golden set dengan provider hidup. Tahap berikutnya: muatan KB runtime dan
katalog (perlu memindah satu tes pemeriksa sumber `test_katalog_runtime` dengan alasan tertulis), lalu fanout per tab.

## 3hk. Perbaikan review fase 4, batch 29: 4.1 tahap 3, muatan KB runtime dan katalog keluar dari `_jalankan_mode_vanna_sdk` (2026-12-03)

**Perubahan.**
- `_muat_konteks_runtime` berisi KB runtime tenant (`runtime_kb_items`), peta kategori untuk AI
  (`item_kategori_untuk_ai`, dibatasi tabel/kolom skema efektif role), dan katalog data resmi bila
  `KATALOG_RUNTIME_ENABLED` aktif (skema penuh hanya untuk menghitung nama kolom, role tetap memangkas). Isinya
  dipindah apa adanya dan mengembalikan `(runtime_kb, katalog_runtime)`. Kedua nilai tidak dipakai penangan
  galat, jadi jalur galat tidak berubah.
- Tes pemeriksa sumber `test_katalog_runtime` diarahkan ke `_muat_konteks_runtime`. Alasannya, kode katalog pindah
  ke sana. Tes itu juga memastikan fungsi utama tetap memanggil tahap tersebut dengan argumen yang sama.
- `_jalankan_mode_vanna_sdk` turun dari 864 ke 845 baris (969 sebelum 4.1).

**Bukti.** Tes rekaman pipeline 25 lulus (6 skip disengaja); `pytest tests/` 3755 lulus (16 skip lama); `-m contract` 829 lulus;
snapshot rute dan inventaris hijau; integrasi `ci_uji` 24 lulus (12 skip lama); `compileall` bersih.

**Batas.** Belum ada A/B golden set dengan provider hidup (lihat §3hi). Tahap berikutnya: fanout per tab
(`_panggil_agent_tab`/`jalankan_tab` dan perakitan hasil tab), bagian terbesar fungsi ini.

## 3hl. Perbaikan review fase 4, batch 30: 4.1 tahap 4a, telemetri dan perakitan tab fanout keluar dari `jalankan_tab` (2026-12-03)

**Perubahan.**
- `_log_tab_fanout(domain_id, hasil_tab)` berisi log telemetri satu tab (waktu tahap, panggilan provider, token,
  penolakan verifier).
- `_rakit_tab_fanout(domain, hasil_tab, status_tab, question, request_spec, prior_evidence)` mengubah hasil Agent
  satu tab menjadi tab jawaban: validitas (status, SQL lolos verifier dan dieksekusi, cakupan metrik), baris,
  dimensi data kosong, cakupan periode (`domain['title']` tetap diberi periode), pesan galat, dan ringkasan.
- Keduanya sinkron dan dipindah apa adanya. Nilai yang dulu dibaca closure dari fungsi utama kini menjadi argumen.
  Impor lokal `incomplete_current_data`/`INCOMPLETE_ANSWER_NOTICE` ikut dibawa.
- `jalankan_tab`, pemanggilan Agent, dan ulangan sekali tetap di fungsi utama karena dijaga tes pemeriksa sumber
  (tenggat fanout, urutan kuota sebelum `jalankan_tab`).
- Pemeriksaan otomatis memastikan semua nama global di enam fungsi tahap 4.1 ada di modul (tidak ada nama hilang
  akibat pemindahan dari closure).
- `_jalankan_mode_vanna_sdk` turun dari 845 ke 729 baris (969 sebelum 4.1).
- `tests/test_vanna_tahap_engine.py` mendapat dua kasus perakitan tab (gagal biasa, timeout, provider tidak
  tersedia).

**Bukti.** `tests/test_vanna_sdk_fanout.py` (64 kasus fanout end-to-end dengan Agent tiruan) lulus. Tes rekaman
pipeline 25 lulus (6 skip disengaja). `pytest tests/` 3757 lulus (16 skip lama); `-m contract` 829 lulus; snapshot rute dan
inventaris hijau; integrasi `ci_uji` 24 lulus (12 skip lama); `compileall` bersih.

**Batas.** Rekaman pipeline 3.13 tidak memuat kasus fanout, jadi kesetaraan jalur fanout bersandar pada tes fanout
dengan Agent tiruan, bukan rekaman model. A/B golden set dengan provider hidup belum dijalankan. Cicilan 4b
berikutnya: penggabungan hasil tab (tab gagal, parsial, ringkasan eksekutif, respons, dan audit fanout).

## 3hm. Perbaikan review fase 4, batch 31: 4.1 tahap 4b, penggabungan dan penyimpanan hasil fanout keluar dari `_jalankan_mode_vanna_sdk` (2026-12-03)

**Perubahan.**
- `_gabung_tab_fanout(fanout_tabs, rencana_fanout, question, intent_question, request_spec, jenis_fanout, mulai)`
  (sinkron) menyusun tab cakupan role, tab berdata, kegagalan tab, status parsial, `partial_failure`, ringkasan
  eksekutif, blok verifier, dan respons. Tanpa tab berdata, galat yang sama dinaikkan dengan urutan sama (akses
  provider, provider tidak tersedia, argumen tool, identitas skema, verifier). Bila semua tab ditolak cakupan role,
  fungsi ini mengembalikan None dan fungsi utama tetap menjawab penolakan `role_scope` seperti sebelumnya.
- `_simpan_jawaban_fanout(...)` (async) menyimpan percakapan, pesan pengguna, audit fanout (isi `ai_json_filter`
  tidak berubah), konteks pendukung, lalu pesan asisten.
- Kesetaraan jalur galat: `merge_projected_source_choices`, `verifier_trace`, dan `fanout_attempts` tetap diisi di
  fungsi utama sebelum penggabungan; `sql` dan `durasi_ms` diisi di fungsi utama sebelum penyimpanan, jadi penangan
  galat mengaudit nilai yang sama.
- Pemeriksaan otomatis memastikan semua nama global di kedua fungsi baru dan fungsi utama (setelah membuka
  dekorator) ada di modul.
- `_jalankan_mode_vanna_sdk` turun dari 729 ke 581 baris (969 sebelum 4.1).
- `tests/test_vanna_tahap_engine.py` mendapat tiga kasus: semua tab ditolak scope role mengembalikan None, galat
  tanpa data tetap sama, dan urutan pengisian `sql` sebelum penyimpanan di fungsi utama.

**Bukti.** `tests/test_vanna_sdk_fanout.py` (64 kasus fanout dengan Agent tiruan) dan tes pemeriksa sumber terkait
lulus (110). `pytest tests/` 3760 lulus (16 skip lama); `-m contract` 829 lulus; snapshot rute dan inventaris hijau;
integrasi `ci_uji` 24 lulus (12 skip lama); `compileall` bersih.

**Batas.** Rekaman pipeline 3.13 tidak memuat kasus fanout, jadi kesetaraan fanout bersandar pada tes dengan Agent
tiruan. A/B golden set dengan provider hidup belum dijalankan. Tahap berikutnya 4.1: jalur Agent tunggal non-fanout
dan `bangun_agent`.

## 3hn. Perbaikan review fase 4, batch 32: 4.1 tahap 5, jalur Agent tunggal keluar dari `_jalankan_mode_vanna_sdk` (2026-12-04)

**Perubahan.**
- `_periksa_status_agent(hasil, status, incomplete_answer)` (sinkron) memeriksa status hasil Agent jalur tunggal dan
  menaikkan galat yang sama dengan urutan sama: akses provider, provider tidak tersedia, timeout, verifier menolak
  (termasuk galat argumen/jawaban tool), dan status lain. Bila penolakannya hanya karena cakupan role, fungsi ini
  mengembalikan True dan fungsi utama tetap menjawab penolakan `role_scope` di posisi yang sama.
- `_rakit_jawaban_tunggal(...)` (async) menyusun respons jawaban data: kolom dan baris, dimensi data kosong,
  ringkasan aman, catatan asumsi peringkat (pencatatan definisi hilang tetap best-effort), status parsial, cakupan
  perbandingan, blok hasil, temuan anomali proaktif, dan kegagalan parsial.
- `_simpan_jawaban_tunggal(...)` (async) menyimpan percakapan, pesan pengguna, audit (isi `ai_json_filter` tidak
  berubah), konteks pendukung, lalu pesan asisten.
- Pemanggilan Agent, ulangan sekali, penjelasan hasil sebelumnya, dan jawaban percakapan/klarifikasi tetap di fungsi
  utama (tes pemeriksa sumber menjaga tenggat `sisa_waktu`). `sql` dan `hasil_agent` tetap diisi di fungsi utama
  sebelum perakitan, jadi galat cakupan perbandingan diaudit dengan nilai yang sama.
- Pemeriksaan otomatis memastikan semua nama global di ketiga fungsi baru dan fungsi utama ada di modul.
- `_jalankan_mode_vanna_sdk` turun dari 581 ke 368 baris (969 sebelum 4.1).
- `tests/test_vanna_tahap_engine.py` mendapat dua kasus: urutan galat status Agent dan penolakan cakupan role yang
  dijawab fungsi utama sebelum perakitan.

**Bukti.** Tes rekaman pipeline 3.13 (jalur tunggal) 25 lulus (6 skip disengaja); `tests/test_vanna_sdk_fanout.py`
dan tes pemeriksa sumber terkait lulus (153). `pytest tests/` 3762 lulus (16 skip lama); `-m contract` 829 lulus;
snapshot rute dan inventaris hijau; integrasi `ci_uji` 24 lulus (12 skip lama); `compileall` bersih.

**Batas.** A/B golden set dengan provider hidup belum dijalankan (kredit provider). Sisa 4.1: `bangun_agent`.

## 3ho. Perbaikan review fase 4, batch 33: 4.1 tahap 6a, dua metode terbesar keluar dari `bangun_agent` (2026-12-04)

**Perubahan.**
- Badan `LlmTerukur.send_request` (panggilan provider terukur, penyelesaian jawaban) pindah ke fungsi modul
  `_kirim_permintaan_llm_terukur(self, request, ctx)`. Badan `VerifierRegistry.transform_args` (rujukan katalog,
  gerbang verifier #1-#5, interpretasi) pindah ke `_verifikasi_argumen_sql(self, tool, args, user, context, ctx)`.
  Keduanya di `app/services/agen/vanna_agen.py`.
- Badan dipindah apa adanya. Metode di kelas bersarang tinggal satu panggilan yang mengirim nama closure
  `bangun_agent` lewat `SimpleNamespace` yang dibangun saat metode dipanggil, jadi nilai yang dibaca sama dengan
  closure lama (termasuk nama yang diisi setelah kelas didefinisikan). Fungsi baru membongkarnya ke nama lokal yang
  sama. Tidak ada `nonlocal`, jadi tidak ada penulisan balik ke closure.
- `bangun_agent` turun dari 867 ke 600 baris.
- `tests/test_katalog_runtime.py` dialihkan: pemeriksaan gerbang katalog (`periksa_tabel_sumber(...)`,
  `'gate':'katalog'`) kini membaca `_verifikasi_argumen_sql` dan memastikan `bangun_agent` tetap memanggilnya.
  Jumlah tes tidak berubah.
- `tests/test_vanna_tahap_engine.py` mendapat tes berparameter: nama yang dikirim metode, nama yang dibongkar fungsi
  tahap, dan closure metode di `bangun_agent` harus sama persis (mencegah nama tertinggal pada perubahan berikutnya).
- Pemeriksaan otomatis memastikan semua nama global di kedua fungsi baru dan `bangun_agent` ada di modul.

**Bukti.** Tes rekaman pipeline 3.13 (Agent resmi dengan LLM rekaman, melewati `send_request` dan
`transform_args`) 25 lulus (6 skip disengaja); fanout, katalog, kontrak sumber Vanna lulus (161). `pytest tests/`
3764 lulus (16 skip lama); `-m contract` 829 lulus; snapshot rute dan inventaris hijau; integrasi `ci_uji` 24 lulus
(12 skip lama); `compileall` bersih.

**Batas.** A/B golden set dengan provider hidup belum dijalankan (kredit provider). Sisa `bangun_agent` (600 baris)
masih berisi kelas bersarang lain (runner, tool `run_sql`, peningkat prompt) dan perakitan Agent; dapat dicicil
dengan pola yang sama bila diperlukan.
