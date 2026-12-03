# Isi dan cakupan KB Global / tenant

Status diterapkan 2026-10-07, versi `2026-10-07-kb-scope-v1`.

## KB Global: 10 aturan umum

| Aturan | Isi |
|---|---|
| Skema | Gunakan skema efektif tenant, jangan menebak tabel/kolom/relasi |
| Klarifikasi | Tanya spesifik bila makna belum jelas, bukan mengganti kegagalan teknis |
| Permintaan | Pertahankan domain, metrik, periode, dimensi, filter, ranking dan jumlah |
| Metrik | Bedakan kunjungan/faktur/transaksi/kuantitas/nilai dan sumber komponennya |
| JOIN | Jaga grain fakta, kunci komposit dan kardinalitas agar nilai tidak berganda |
| Periode | Gunakan dasar tanggal metrik, cakupan per domain dan grain yang diminta |
| Hasil | Bedakan kosong/NULL/nol, sampel/terpotong/parsial dan seluruh data |
| Keamanan | AI tetap menghasilkan SQL, verifier/read-only/akses/waktu/baris tetap berlaku |
| Bukti | Cantumkan sumber/scope/tanggal, jangan menyebut korelasi sebagai pengesahan |
| Istilah | Arti umum hutang/piutang, sumber saldo dan cut-off mengikuti tenant |

Global tidak menyimpan nama tabel/kolom database, formula khusus cabang,
mapping kode, observasi angka cabang, snapshot schema atau contoh SQL fisik.

## KB tenant: sumber dan definisi milik database itu

Disimpan langsung di `tenants.knowledge_base.knowledge_items` bersama bagian
KB lama. Setiap dokumen memiliki id, kind, content, metadata scope/cabang,
sumber dan status bukti. Contoh SQL juga menyimpan question/sql_example.
Field opsional ini dapat dibaca riwayat lama tanpa migrasi tabel.

- Schema snapshot berasal dari pg_catalog aktual masing-masing tenant.
- Definisi metrik/tanggal, hubungan kandidat, mapping kode dan contoh SQL
  bergantung pada sumber fisik tenant. Tidak mengesahkan arti bisnis hanya
  karena nama kolom tersedia atau SQL dapat di-PREPARE.
- Observasi historis bertanggal berada di tenant terkait. Perbedaan header
  jasa/detail, biaya pembelian, kode pembayaran dan VIN ganda TST_03 dicatat
  sebagai observasi, bukan aturan universal atau angka hasil query baru.
- Mapping dan kebijakan akuntansi yang belum disahkan tetap eksplisit.
  `business_authority_approved` tidak dinaikkan otomatis.
- SQL contoh adalah konteks kurasi. SQL Memory tidak dibaca, contoh tidak
  direplay otomatis, hasil AI tetap melalui verifier.

## Hasil pemindahan

| Scope | Dokumen dalam knowledge_items | Snapshot schema | Vector |
|---|---:|---:|---:|
| Global | 10 aturan text | 0 | 10 |
| TST_01 | 2.444 | 2.387 | 2.448 |
| TST_02 | 2.444 | 2.387 | 2.445 |
| TST_03 | 2.370 | 2.312 | 2.369 |

Dokumen mencakup schema, definisi, contoh, domain guidance dan beberapa item
inactive. Vector mencakup pula contoh lama yang telah berada dalam tenant.
Perbedaan jumlah tersebut tidak berarti jumlah fakta bisnis yang disahkan.

Global lama 2.444entri diganti menjadi10aturan umum. Semua id lama dapat
ditelusuri ke dokumen tenant/aturan Global baru, selain artefak CSV archived
yang dipertahankan di backup. Dua snapshot pengayaan table lama menjadi
alias sumber pada snapshot fisik yang sama, bukan salinan schema duplikat.

TST_03 tidak menerima314tabel Global yang tidak tersedia maupun191snapshot
kolom yang berbeda. Schema-nya dibuat ulang sesuai database sendiri.
Contoh cabang210/211 menjadi inactive karena211tidak ada dalam master cabang
yang diperiksa; definisi laba berbasis view yang tidak tersedia tidak dipaksa
ke TST_03. Ini tidak menghapus pertanyaan user, tetapi mencegah contoh salah
menjadi definisi jawaban.

## Pengaman penerapan dan pemeliharaan

- `partition_kb_scope.py` (skrip sekali jalan yang sudah diterapkan; dihapus pada fase 2.9
  bersama salinan vektor pgvector, lihat riwayat Git): preview default, backup sebelum
  perubahan, seluruh mutasi dalam satu transaksi di core lokal. Data tenant hanya dibaca
  lewat tenant_pool dalam READ ONLY.
- Bagian KB lama dan semua kontrol akses dipertahankan. Global dan tenant
  tidak menjadi sumber SQL Memory. Contoh custom pipeline kini dibaca menurut
  tenant_id serta schema, termasuk CTE yang sah; tidak mencari SQL di Global.
- Loader menyaring dokumen berdasarkan cabang. Vector schema/SQL/domain
  berada pada branch_code tenant. Hanya10aturan portable berlabelGLOBAL.
- CRUD Global menolak schema, SQL atau metadata scope cabang. Sync eksternal
  tidak memasukkan item tersebut kembali. Training SQL harus memilih tenant.
  Seeder menyimpan template diTST_01 dan thesaurus per tenant yang kompatibel.
- Generator PoC membaca sumber tenantTST_01 serta aturan Global portable.
  Aturan umum digabung dalam satu blok prompt agar tidak menggandakan jumlah
  item wajib. Scope ini tidak mengubah master, provider/model atau fitur SQL.

## Bukti dan batas

- Pemeriksaan persistedKB terhadap schema aktual tiga tenant:0mismatchschema,
  0mismatchvectorschema, 0dokumen runtime dari cabang lain.
- GETKBtenant admin ketiganya HTTP200 dan memuat dokumen yang sama denganDB.
  Percobaan memasukkan schema keGlobal ditolakHTTP422.
- E2Elokal tester01: total kunjungan WOnon-batal2024 adalah14.812, sourcevanna,
  cocok query sumber readonly. Provider mengikuti konfigurasi web.
- Backend1500passed, frontend54passed. Compile/lint/buildexit0. Lint11warning
  lama dan buildwarningchunkbesar masih tercatat.
- Provider/browser E2ETST_02/TST_03 belum dijalankan. Cache schemaTST_03 masih
  belum memuat satu view baru, meskipun snapshotKB-nya sudah benar. Perilaku
  allowlistSDK yang ditemukan pada audit sebelumnya tidak diubah dalam fase
  pemisahanKB. Tidak menyatakan readinessproduction atau semua bahasa bebas
  selalu benar.

Bukti: output/kb-scope-verification.json, kb-scope-idempotency.log,
kb-scope-backend-tests.log dan log frontend/compile. Backup penuh sebelum
mutasi: output/kb-scope-20261006T230539Z-apply.json. Manifest:
output/kb-scope-plan-20261006T230539Z.json. Tidak membuat commit.
