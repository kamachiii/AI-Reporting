# Fase lanjutan: penolakan SQL dan pemberitahuan kegagalan

Prompt pengguna diterima 12 Oktober 2026, setelah paket demo diserahkan.
Fase ini melanjutkan working tree feat/vanna-poc/9c3f2dc, mempertahankan semua
perubahan sebelumnya. Tanpa commit, perubahan master, atau production.

## Urutan dan syarat kelulusan

1. **Diagnosis sebelum mengubah aplikasi.** Ambil audit lokal untuk parser/
   resolver, akses, cost/rows, timeout, SQL AI salah, provider, serta fanout
   parsial. Rekam verdict/exception asli, komponen, tahap, eksekusi, panggilan
   AI, respons dan tampilan. Kategori historis yang belum memiliki bukti
   tidak direkonstruksi sebagai fakta.
2. **Izin efektif TST_01.** Lewat tenant_pool/transaksi baca-saja, periksa
   atribut role, membership/kemampuan SET ROLE, ownership, ACL tabel/kolom,
   fungsi SECURITY DEFINER/EXECUTE dan RLS. Jangan mengubah izin, role,
   kredensial, struktur atau data tenant. Bandingkan dengan akses aplikasi
   berdasarkan skema/KB/cabang/user; akun DB bersama bukan otorisasi per-user.
3. **Regresi merah.** Reproduksi penolakan palsu dan kategorisasi salah,
   disertai pasangan akses yang harus ditolak dan data yang harus tetap sama.
   Perbaiki sumber resolver/profil hanya berdasarkan bukti. Jangan membuka
   fallback parser atau mengganti SQL/metrik/cakupan untuk meluluskan query.
4. **Metadata opsional berbasis sumber.** Gunakan code, stage, component,
   sql_executed, alasan aman, audit_id dan detail teknis khusus admin.
   Bedakan access_denied, query_cost_exceeded, query_rows_estimate_exceeded,
   query_timeout, sql_invalid, sql_parser_unsupported, preflight_unavailable,
   provider_failure, request_timeout dan partial_result. Exception/verdict
   asli menentukan kategori; HTTP status/pesan generik bukan bukti kategori.
5. **Propagasi utuh.** SDK resmi → engine/fanout → audit/konteks → REST/SSE →
   riwayat/UI user/admin. Detail dibatasi otorisasi server; SQL asli tetap
   di audit. Riwayat lama tetap dapat dibaca tanpa menciptakan kepastian palsu.
   Pertanyaan "kenapa gagal" memakai bukti kegagalan milik user/cabang,
   tidak menjalankan SQL ulang atau replay SQL Memory.
6. **Pembatalan dan pengulangan.** Executor membatalkan dan menunggu cleanup
   sebelum notifier menyatakan selesai. Catat cancelled/cleanup status,
   pertahankan reference hasil sukses sebelumnya, dan cegah SQL identik yang
   ditolak diulang tanpa informasi koreksi baru. Notifier adalah penyaji
   status existing; tidak menambah kanal Slack/email atau mengirim pesan.
7. **Verifikasi akhir.** Tes terkait selama iterasi; sesudah perubahan
   terakhir seluruh backend, compileall app poc_vanna, frontend tests/lint/
   build. Browser asli untuk pesan user dan admin, sumber TST_01 baca-saja,
   audit dan screenshot. Catat skenario yang belum terbukti/lulus.
8. **Laporan.** Perbarui PROGRES dengan alasan penolakan per kategori, aturan
   diperbaiki/dikeluarkan/dipertahankan, izin aktual, contoh sebelum/sesudah,
   audit, tes/browser serta konfigurasi yang masih diperlukan.

## Invarian

- Pemeriksa makna/kontrak jawaban tetap off; pengaman SQL/akses tetap aktif.
- Agent resmi Vanna, run_sql dan provider/model konfigurasi web dipertahankan.
- Koneksi tenant hanya TST_01 lokal lewat tenant_pool, eksekusi baca-saja.
- SQL Memory otomatis tetap off, termasuk saat provider gagal.
- Estimasi EXPLAIN bukan beban aktual. Query belum dieksekusi tidak disebut
  timeout eksekusi. Parser unsupported tidak dilabeli pelanggaran akses.
- Cost/timeout tidak ditutupi dengan meminta pengguna menulis prompt tertentu.
- Kelulusan terbatas pada bukti yang diuji, bukan semua SQL sah atau 100% aman.

## Status

Diagnosis, implementasi dan verifikasi browser user/admin telah dilakukan.
Bukti, suite final serta batas pengujian ada di PROGRES §3cx. Pengujian tidak
menyatakan semua SQL sah selalu diterima atau menggantikan konfigurasi hak DB.

### Konfigurasi database yang masih diperlukan, tidak diterapkan fase ini

TST_01 memakai postgres/superuser, bukan akun baca-saja. Koneksi aplikasi
memerlukan login khusus yang bukan pemilik objek, tanpa superuser/CREATE ROLE/
CREATE DATABASE/replication/BYPASSRLS atau membership yang dapat meningkatkan
hak. Berikan USAGE/SELECT hanya pada schema/objek/kolom yang disetujui dan
periksa EXECUTE fungsi serta grant PUBLIC/default privileges. Akun bersama
tetap tidak mewakili perbedaan hak tiap pengguna aplikasi; pemeriksaan per-user
dan kepemilikan percakapan harus dipertahankan.

Ini pekerjaan konfigurasi terpisah, bukan migrasi yang dijalankan di sini.
Rujukan primer: [Privileges PostgreSQL18](https://www.postgresql.org/docs/18/ddl-priv.html)
dan [SET ROLE PostgreSQL18](https://www.postgresql.org/docs/18/sql-set-role.html).
