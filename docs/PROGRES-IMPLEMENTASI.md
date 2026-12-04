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
- `archive/PROGRES-ARSIP-REVIEW-FASE-1-3.md`: §3gg; §3gh; §3gi; §3gj; §3gk; §3gl; §3gm; §3gn; §3go; §3gp; §3gq; §3gr; §3gs; §3gt; §3gu
- `archive/PROGRES-ARSIP-REVIEW-FASE-4.md`: §3gv; §3gw; §3gx; §3gy; §3gz; §3ha; §3hb; §3hc; §3hd; §3he; §3hf; §3hg; §3hh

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

## 3hp. Perbaikan review fase 4, batch 34: 4.8 pemeliharaan, PROGRES aktif kembali di bawah 50 KB (2026-12-04)

**Masalah.** Pemecahan 4.8 (§3gv, kini di arsip fase 4) menetapkan aturan: bila berkas ini melewati sekitar 50 KB,
bagian lama dipindah ke `archive/`. Setelah batch 14-33 berkas ini kembali menjadi 65 KB.

**Perubahan.**
- §3gr s.d. §3gu (sisa fase 1 dan batch 10-13 fase 3) dipindah apa adanya ke ekor
  `docs/archive/PROGRES-ARSIP-REVIEW-FASE-1-3.md`; judul dan keterangan cakupannya diperbarui.
- §3gv s.d. §3hh (item fase 4 yang selesai: 4.8, 4.9, 4.4, 4.3, 4.5) dipindah apa adanya ke berkas baru
  `docs/archive/PROGRES-ARSIP-REVIEW-FASE-4.md`.
- Berkas ini menyimpan §0, indeks, dan bagian 4.1 yang masih berjalan (§3hi dan sesudahnya). Indeks di awal berkas
  mencantumkan kode bagian kedua arsip, jadi rujukan lama seperti `PROGRES §3hh` tetap bisa dicari.
- `docs/README.md` menautkan arsip fase 4. `STATUS.md` menandai 4.8 selesai, tanggal diperbarui, dan kalimat baris
  4.1 dirapikan.

**Bukti.** Skrip pemindah memeriksa bahwa teks setiap bagian (24) ada utuh di salah satu dari tiga berkas. Ukuran
setelah dipindah: PROGRES aktif 17 KB, arsip fase 1-3 62 KB, arsip fase 4 29 KB, STATUS 3 KB (verifikasi 4.8: status
di bawah 50 KB). Tidak ada perubahan kode; gerbang rute dan inventaris dijalankan untuk memastikan.

## 3hq. Perbaikan review fase 4, batch 35: 4.7 templat katalog lintas sumber (2026-12-04)

**Masalah (AR).** Katalog data (deskripsi objek, dataset, metrik) disimpan per sumber (`db_connection_id`). Cabang atau
perusahaan dengan skema DMS yang sama harus mendefinisikan ulang semuanya dengan tangan, dan definisinya bisa
menyimpang antarsumber.

**Perubahan.**
- `katalog_data.salin_katalog(pool, sumber_id, tujuan_id, user_id, terapkan=False)`: setiap deskripsi, dataset, dan
  metrik sumber asal divalidasi ulang dengan validator yang sama (`katalog_definisi.periksa_dataset/periksa_metrik`,
  nama objek kanonik tujuan) terhadap katalog skema tujuan. Status per butir: `siap`, `sudah_ada` (kode atau objek
  yang sama sudah ada di tujuan; tidak ditimpa), `tidak_valid` (dengan galat; metrik ikut tidak valid bila datasetnya
  tidak valid).
- Tanpa `terapkan` hanya pratinjau baca-saja. Dengan `terapkan`, satu saja butir tidak valid membatalkan semuanya
  (tidak ada yang disimpan); butir `siap` disimpan dalam satu transaksi dengan versi 1 dan salinan `katalog_versi`.
  Bentrok unik karena admin lain menambah definisi bersamaan dipetakan ke 409.
- Sumber dan tujuan harus berbeda dan berjenis database sama.
- Metrik selalu masuk sebagai `draf`, termasuk yang disahkan di sumber asal: pengesahan berlaku per sumber karena
  datanya berbeda. Dikonfirmasi pengguna 2026-12-04 ("Sudah sesuai"): pengesahan tidak ikut tersalin.
- `POST /admin/katalog/sumber/{db_connection_id}/salin` (admin platform), body `{sumber_id, terapkan}`. Hanya
  penerapan (berhasil atau gagal) yang dicatat di audit admin; pratinjau tidak.
- Frontend: bagian ketiga "Salin dari sumber lain" di tab Katalog Data (`SalinPanel.jsx`). Pemilih hanya menawarkan
  sumber berjenis database sama. Tombol Periksa menampilkan ringkasan dan tabel status per butir. Tombol Salin hanya
  muncul bila tidak ada butir tidak valid dan ada butir baru, lalu meminta konfirmasi. Helper murni `ringkasSalin`
  dan `namaButirSalin` di `utils/katalogData.js`.
- Snapshot `api_routes.txt` dan `matriks_otorisasi.txt` bertambah satu rute (`POST .../salin`, platform). Alasannya:
  endpoint baru item 4.7.
- Dependensi 3.14 di rencana tidak menghalangi: penyalinan bekerja pada definisi katalog, bukan pemakaian runtime
  chat (yang tetap di belakang `KATALOG_RUNTIME_ENABLED=false`).

**Bukti.**
- `tests/test_katalog_salin.py` (4): status `siap`/`tidak_valid`/`sudah_ada` dan nama kanonik tujuan, metrik dengan
  dataset tidak valid, terapkan ditolak tanpa menyentuh database, sumber sama atau dialek berbeda ditolak.
- `tests/test_katalog_api.py` (+2): pratinjau tanpa audit, penerapan diaudit, galat 400 diaudit, `sumber_id` 0
  ditolak 422.
- `tests/test_katalog_salin_integrasi.py` di `ci_uji` (PostgreSQL nyata, transaksi di-rollback): dua sumber berskema
  sama, dataset, metrik disahkan, dan deskripsi disalin. Di tujuan `detail_dataset` tanpa galat dengan SQL tersusun
  identik dengan sumber asal (verifikasi 4.7: validasi otomatis lulus), metrik `draf` versi 1 dengan riwayat,
  deskripsi ikut. Salin ulang: semua `sudah_ada`, tanpa duplikat.
- Browser (backend dan frontend uji di port 8001/5174, data core lokal, hanya pratinjau): DB Backup ke Database
  Otobitz Cloud dan ke Database Chery, masing-masing 13 butir `siap`. Pemilih hanya menampilkan sumber PostgreSQL.
  Lebar 375 px tanpa geser horizontal, konsol bersih. Tombol Salin tidak ditekan pada data lokal; penerapan dibuktikan
  tes integrasi.
- `pytest tests/` 3772 lulus (16 skip lama); `-m contract` 830 lulus; integrasi `ci_uji` 25 lulus (12 skip lama);
  snapshot rute dan inventaris hijau; frontend `npm test` 455 lulus, `npm run build` lulus, lint tanpa warning di
  berkas baru/diubah (4 warning lama di `AdminLayout` dan `RolePerusahaanTab`).

**Batas.** Penyalinan tidak memperbarui definisi yang sudah ada di tujuan (tidak ada sinkronisasi); untuk menyamakan
definisi yang menyimpang, admin mengubahnya manual. Katalog belum dipakai chat (3.14).

## 3hr. Perbaikan review fase 4, batch 36: 4.1 tahap 6b, sisa metode besar keluar dari `bangun_agent` (2026-12-04)

**Perubahan.**
- Enam badan metode kelas bersarang pindah ke fungsi modul di `app/services/agen/vanna_agen.py`, dengan pola tahap 6a
  (§3ho): `LlmTerukur.stream_request` ke `_stream_llm_terukur`, `VerifierRegistry.execute` ke
  `_jalankan_tool_terverifikasi`, `RunnerAman.run_sql` ke `_run_sql_runner_aman`, `RunnerPoolAman.run_sql` ke
  `_run_sql_pool_aman`, `RunSqlToolChat.execute` ke `_jalankan_run_sql_chat`, dan
  `ConversationEnhancer.enhance_system_prompt` ke `_perkaya_prompt_sistem`.
- Tiga metode memakai `super()`. Metode di kelas tetap membuat objek `super()` dan mengirimnya sebagai `_super`; di
  badan yang dipindah, `super()` diganti `_super`. Objeknya sama, jadi pencarian metode induk tidak berubah.
- Kelas bersarang tetap di `bangun_agent` (kelas induknya diimpor lokal dari Vanna); yang dipindah hanya badan
  metodenya. Perakitan `Agent` di akhir fungsi tetap.
- `bangun_agent` turun dari 600 ke 322 baris (867 sebelum 4.1). `_jalankan_mode_vanna_sdk` tetap 368 baris (969).
- Tes kesetaraan closure di `tests/test_vanna_tahap_engine.py` diperluas ke delapan metode dan kini juga memastikan
  `_super=super()` dikirim tepat pada metode yang memakai `super()` serta badan yang dipindah tidak memanggil
  `super()`. Pola pencocokan diberi batas kata agar `_super=super()` tidak terbaca sebagai `super=super`.

**Bukti.** Tes rekaman pipeline 3.13 (Agent resmi dengan LLM rekaman, melewati runner, tool `run_sql`, registry, dan
peningkat prompt) 25 lulus (6 skip disengaja); fanout, katalog, kontrak sumber Vanna, dan tes tahap lulus (180).
`pytest tests/` 3778 lulus (16 skip lama); `-m contract` 830 lulus; snapshot rute dan inventaris hijau; integrasi
`ci_uji` 25 lulus (12 skip lama); `compileall` bersih.

**Batas.** A/B golden set dengan provider hidup belum dijalankan (kredit provider). Item 4.1 dianggap selesai untuk
rencana review: kedua fungsi raksasa kini berupa orkestrasi tahap. Sisa isi `bangun_agent` adalah definisi kelas
tipis dan perakitan Agent.
