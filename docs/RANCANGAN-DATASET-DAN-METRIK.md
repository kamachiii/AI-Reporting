# Rancangan: dataset terkurasi dan metrik buatan admin

> Keputusan pengguna 2026-12-02: arah sistem memakai dataset terkurasi + metrik buatan admin sistem.
> Dokumen ini adalah rancangan, bukan status implementasi. Status tiap fase dicatat di PROGRES.

## 1. Masalah yang diselesaikan

Saat ini definisi bisnis tersimpan sebagai teks bebas di beberapa tempat (`docs/METRIK-RESMI.md`, `tenants.knowledge_base`
`knowledge_items` sekitar 2.400 item per tenant, `app/services/agen/kb_context.py` hasil generator, baris vektor). Model membaca
sebagian teks itu (dipilih lewat kecocokan kata), menafsirkannya, lalu menulis SQL. Aplikasi kemudian memeriksa ulang
aturan yang sama dengan regex di `result_shape_guard.py`. Akibatnya:

- aturan bisnis (batal/retur, kolom tanggal) bisa terlupa oleh model, dan pemeriksanya menolak SQL benar karena salah
  membaca kalimat (PROGRES 3fu: 100% dari 71 penolakan berasal dari gerbang makna, 37% berakhir gagal);
- satu perubahan definisi harus diulang di empat tempat (PROGRES 3ga);
- admin tidak dapat merawat ribuan item teks.

## 2. Prinsip

1. **Admin sistem mendefinisikan, aplikasi menerapkan, model memilih.** Definisi yang dapat dirumuskan ditulis sebagai
   formulir terstruktur, bukan teks. Aplikasi menerapkannya secara deterministik sehingga tidak bisa terlupa.
2. **Satu sumber.** Dataset dan metrik disimpan di core DB. Teks untuk prompt, SQL, aturan pemeriksa dan SQL acuan eval
   dibangkitkan dari sumber yang sama.
3. **Model tetap fleksibel.** Pertanyaan di luar katalog tetap boleh dijawab dengan SQL bebas, dan SQL bebas boleh
   merujuk dataset.
4. **Keamanan tidak berubah.** Semua SQL (dari metrik, dataset, maupun bebas) tetap lewat verifier keamanan, izin role,
   EXPLAIN/budget, eksekusi baca-saja dan audit yang sama.
5. **Pengesahan eksplisit.** Metrik berstatus `draf` atau `disahkan` (siapa dan kapan). Jawaban dari metrik draf
   menyebut statusnya. Status tidak pernah naik otomatis.
6. **Tidak membuat objek di database tenant.** Dataset bersifat virtual (disusun aplikasi sebagai subquery/CTE).

## 3. Lapisan yang dikelola admin sistem

| Lapisan | Isi | Status |
|---|---|---|
| Struktur database | tabel, kolom, tipe, relasi dari introspeksi tenant | sudah ada |
| Kategori | pohon kategori dan pemetaan tabel/view/kolom (`kategori`, `kategori_objek`) | sudah ada, sebagian besar hasil pemetaan otomatis |
| Deskripsi objek | arti per tabel dan per kolom (mis. `hjakhir` = harga jual final setelah diskon) | **baru** |
| Dataset | sumber data bersih: tabel/relasi + filter wajib + kolom tanggal acuan + grain | **baru** |
| Metrik | ukuran di atas dataset: ekspresi nilai, agregasi, sifat aditif, sinonim, status | **baru** |
| Catatan bebas | penjelasan yang tidak dapat dirumuskan | sudah ada (KB teks), dirampingkan |

Kategori tetap melayani hak akses role. Petunjuk AI diambil dari kategori + deskripsi objek, bukan dari kategori saja.

## 4. Model data (dimigrasikan di 043, lihat PROGRES §3ge)

```
objek_deskripsi(db_connection_id, objek_tabel, objek_kolom NULL, deskripsi, updated_by, updated_at)

dataset(id, db_connection_id, kode, nama, deskripsi,
        sumber_sql_from      -- FROM/JOIN yang divalidasi verifier, tanpa WHERE bebas
        filter_wajib JSONB   -- [{kolom, operator, nilai}] terstruktur, bukan teks
        kolom_tanggal,       -- tanggal acuan periode
        grain,               -- arti satu baris (mis. "satu unit terjual")
        dimensi JSONB,       -- kolom yang boleh dipakai sebagai pengelompokan, dengan label
        versi, aktif)

metrik(id, dataset_id, kode, nama, sinonim JSONB, deskripsi,
       ekspresi,             -- mis. SUM(hjakhir); divalidasi parser SQL, hanya kolom dataset
       aditif BOOLEAN,       -- boleh dijumlah lintas baris/periode atau tidak (AVG, rasio, DISTINCT)
       satuan,               -- rupiah, unit, dokumen, persen
       status ('draf'|'disahkan'), disahkan_oleh, disahkan_pada, versi, aktif)
```

Perubahan dataset/metrik menaikkan versi; audit jawaban menyimpan id+versi yang dipakai.

Implementasi 043 menambah tabel `katalog_versi` (salinan definisi per versi) dan satuan `hari`/`lainnya`. Perubahan
definisi dataset atau ekspresi/aditif/satuan metrik mengembalikan metrik yang disahkan ke draf.

## 5. Cara AI membacanya

1. **Prompt** memuat katalog ringkas: nama dataset dan metrik, sinonim, dimensi yang tersedia, status. Ukurannya kecil
   dan stabil, jadi juga ramah cache. Ini menggantikan pemilihan 40 potongan teks KB lewat kata kunci untuk topik yang
   sudah tercakup.
2. **Tool `hitung_metrik(metrik, periode, dimensi, filter, urutan, batas)`**: model memilih, aplikasi menyusun SQL dari
   definisi, lalu menjalankannya lewat jalur verifier yang sama. Angka baku selalu dihitung dengan cara yang sama.
3. **SQL bebas yang merujuk dataset**: model boleh menulis `FROM penjualan_unit_valid`. Sebelum verifikasi, aplikasi
   mengganti rujukan itu dengan subquery yang memuat filter wajib. Filter batal/retur tidak bisa terlupa.
4. **SQL bebas penuh** tetap tersedia untuk topik di luar katalog, dengan pemeriksaan yang ada sekarang.
5. **Pemeriksa makna** dipersempit: aturan yang sudah melekat di dataset tidak diperiksa ulang dengan regex. Gerbang
   bentuk (wajib kolom bulan, wajib LIMIT ranking) dipindah ke penyajian atau dihapus, sesuai hasil eval.

## 6. Fase dan syarat selesai

| Fase | Isi | Syarat selesai |
|---|---|---|
| 1 | Eval diperluas: kategori kasus, pengulangan, perbandingan baris yang adil, jawaban beberapa blok | baseline tercatat dengan rentang per kategori |
| 2 | Refaktor tanpa ubah perilaku: agen pindah dari `poc_vanna`, `vanna_engine` dipecah per tahap, modul mati dihapus | gerbang kontrak hijau, eval dalam rentang baseline |
| 3 | Model data + admin UI deskripsi objek, dataset, metrik (dengan pengesahan) | migrasi idempotent + rollback, tes API/UI |
| 4 | Runtime: katalog di prompt, `hitung_metrik`, ekspansi rujukan dataset | A/B golden set terhadap baseline, bukti angka cocok query baca-saja |
| 5 | Penyempitan gerbang makna dan perampingan KB teks | A/B golden set, tidak ada penurunan pada kategori mana pun |
| 6 | Operasional: rate limit ke Redis, dokumen status ringkas, push dan CI | ditentukan setelah fase 4 |

Dataset awal yang disarankan (dari `docs/METRIK-RESMI.md`): penjualan unit, faktur servis, work order, piutang, hutang,
laba unit. Pembelian menunggu keputusan pemilik data (hpdpp vs hpunit).

## 7. Risiko dan batas

- Kerja admin di awal nyata; mulai dari 5-6 dataset inti, bukan seluruh database.
- Pertanyaan di luar katalog tetap bergantung pada model.
- Metrik `draf` tetap belum disahkan pemilik bisnis; sistem harus menyebut status itu.
- Besar perbaikan belum diketahui sampai diukur di fase 4 terhadap baseline fase 1.

## 8. Fase 5: inventaris aturan gerbang (10 Des 2026)

Aturan DMS yang tertanam di kode gerbang makna dan cakupannya oleh katalog TST_01:

| Aturan | Lokasi | Cakupan katalog |
|---|---|---|
| Transaksi valid mengecualikan batal/retur | `result_shape_guard.transaction_status_error`, `KEBIJAKAN_STATUS_CADANGAN` | Sudah dibaca dari syarat wajib katalog bila dimuat (`katalog_runtime.kebijakan_status_transaksi`); kamus hanya cadangan |
| Pembelian: tanggal `tglinvoice`, nilai `hpunit` (bukan DPP/PPN) | `purchase_semantics_error` | Tercakup `pembelian_unit_valid` (kolom tanggal, metrik), tetapi gerbang masih memakai nama di kode |
| Periode servis memakai tanggal WO/faktur | `_period_scope_error`, `_service_date_relations` | Tercakup `work_order_valid`, `faktur_servis_valid` (kolom tanggal); gerbang masih di kode |
| Komponen faktur detail (jasa/part/OPL/bahan) | `service_jasa_component_error`, `service_fact_aggregation_error`, `result_semantics._measure_component` | Tidak (`srvt_fakturdetail` di luar katalog) |
| Servis berkala per kilometer, paket tasklist | `_service_interval_scope_error`, `service_package_result_error` | Tidak (`srvt_wodetail`) |
| Sumber fakta dari KB (customer, stok part, part counter) | `kb_fact_source_error` | Sebagian (`stok_parts`) |
| Dimensi model/tipe/warna lewat `untt_datakendaraan` | `sales_dimension_coverage_error`, `validate_vanna_result_shape` | Tidak (JOIN master) |
| Dimensi master dan identitas mekanik | `_projection_matches_dimension`, `_has_grouped_mechanic_identity`, `_groups_transaction_mechanic_name` | Tidak (dimensi katalog hanya kolom kode di tabel sumber) |
| Domain dan fanout per tabel | `request_semantics.domain_specs`, `fanout_engine`, `vanna_fanout_domain`, `public_result_scope._source_domain` | Bisa dipetakan ke dataset kelak; bukan gerbang |

Teks prompt dan KB dengan nama tabel terbanyak: `agen/kb_context.py` (455 rujukan), `automotive_thesaurus.py`
(133), `vanna_context.py` (61); bahan langkah perampingan KB.

Penolakan palsu korpus TST_01 (45 dari 2.987 kandidat, keputusan gerbang saat ini), diperiksa per SQL:

| Jumlah | Jenis | Arti |
|---|---|---|
| 12 | SQL dari jalur ekspansi dataset (`SELECT * FROM (SELECT srvt_faktur.nomor ...`) | Jalur dihapus 9 Des (`359225e`); tidak terjadi lagi |
| 11 | Tahun tanpa data (2030): SQL apa pun bernilai 0 | Label kebetulan; gerbang batal/retur benar |
| 7 | Pembelian memakai `tanggal`, bukan `tglinvoice` | Label kebetulan (data TST_01 sama); gerbang benar |
| 7 | "WO yang dibatalkan" dijawab bersama total WO termasuk batal | Tolakan wajar (kolom total tidak diminta dan memuat batal) |
| 8 | Lainnya | Sekitar 6 bug gerbang generik: `NOT COALESCE(batal, false) = true` tidak dikenali; perbandingan tahun berlabel literal (`SELECT 2024 AS tahun ... UNION ALL`, `VALUES`), atau tahun dengan filter bulan; ranking `RANK() ... WHERE rnk = 1`; ranking tahun tunggal dari rentang |

Kesimpulan:

- Gerbang definisi DMS (batal/retur, tanggal pembelian, tanggal servis) praktis tidak punya penolakan palsu nyata
  pada jalur sekarang. Fase 5 tidak perlu melonggarkannya; nilainya adalah memindahkan sumber aturan ke katalog
  supaya berlaku di tenant lain dengan nama fisik berbeda (mis. LCL_CH_02), dengan korpus 0 keputusan berubah.
- Penolakan palsu nyata ada di gerbang bentuk generik (sekitar 6), bukan di aturan DMS.
- Korpus perlu dibangun ulang: kandidat jalur ekspansi lama dibuang, dan pasangan yang hasil acuannya kosong/nol
  ditandai tak terbedakan, supaya angka penolakan palsu mencerminkan gerbang, bukan kebetulan data.

Korpus dibangun ulang (10 Des 2026, 60 hari audit TST_01, `scripts/korpus_gerbang.py bangun`):

- Kandidat jalur ekspansi dataset lama dibuang (`jalur_lama`).
- Pasangan yang hasil acuannya kosong atau satu baris nol/NULL diberi label `tak_terbedakan`, bukan `benar`
  (`acuan_tak_membedakan`): 59 kandidat.
- Baseline baru (kebijakan katalog): 2.190 kandidat; benar lolos 1.388, penolakan palsu 24 (sebelumnya 45),
  salah ditolak 93, salah lolos 200; pesan tolakan buram 4.
- Sisa 24 palsu: 7 dasar tanggal pembelian dan sekitar 7 "WO yang dibatalkan + total" (label kebetulan atau
  tolakan wajar, lihat di atas), sisanya gerbang bentuk generik (perbandingan tahun 4, ranking 3, lain-lain).
  Korpus ini dipakai sebagai alat ukur langkah fase 5 berikutnya: setiap pemindahan aturan ke katalog harus
  0 keputusan berubah.

Langkah 1 (10 Des 2026): dasar tanggal gerbang dibaca dari katalog (`services/kebijakan_tanggal.py`).

- Kolom tanggal per tabel diambil dari dataset katalog bersumber satu tabel (`dari_katalog`); tabel dengan dua
  dataset yang kolom tanggalnya berbeda tetap memakai kamus `TANGGAL_CADANGAN`.
- Dipakai oleh gerbang periode servis (`_has_year_filter`, label pesan) dan dasar tanggal bawaan pembelian
  (`purchase_date_column` saat pertanyaan tidak menyebut dasar tanggal). Sebutan eksplisit ("berdasarkan tanggal
  pembelian") tetap memakai pemetaan lama.
- Dipasang lewat `PenghubungVerifier` (`kebijakan_tgl`) dan korpus (`tanggal_katalog`).
- Korpus TST_01 dengan kebijakan katalog: 0 keputusan berubah (katalog TST_01 memberi kolom yang sama dengan kamus).

Langkah 2 (10 Des 2026): perampingan KB teks.

- KB teks di prompt sudah dirampingkan 9 Des (`36cfec2`, `saring_kb_tercakup_katalog`): prompt "nilai faktur
  servis 2025" tetap ~24.612 token. Sisa pengulangan katalog sekitar 100 token (catatan `srvt_wo.batal`,
  rumus rata-rata jasa, daftar kolom tanggal di glosarium "filter periode"); dibiarkan, tidak sepadan dengan risiko.
- Snapshot KB statis POC M6 dihapus: data `KB_SEMUA`/`ambil_kb_relevan` di `agen/kb_context.py` (2.284 -> 131
  baris, tinggal penyusun teks), generator `poc_vanna/_gen_kb_context.py`, dan harness POC yang hanya memakai
  snapshot itu (`02c`, `02d`, `run_demo`, `_uji_kb_injector`, `_bandingkan_skenario`, peluncur demo). Jalur
  produksi selalu memakai KB runtime, jadi snapshot tidak pernah dikirim ke model; payload prompt identik
  sebelum/sesudah. Sepuluh tes yang memeriksa isi snapshot atau generatornya ikut dihapus.

A/B penutup fase 5 (10 Des 2026, model 9Router/free-use, katalog nyala):

- Set penuh TST_01 satu putaran (run #1165): 49/59. Pembanding set penuh 5 Des (#763-#768, konfigurasi sebelum
  katalog, model tidak tercatat): 51-54/59. Turun di ranking (0/5, dulu 3-5/5), klarifikasi lanjutan (0/2, dulu
  2/2), perbandingan (3/5); naik di angka (16/16) dan lanjutan (11/11).
- A/B terkendali pada 10 kasus yang gagal, dijalankan berurutan: kode sebelum fase 5 (`97ec938`) 2/10, kode
  sesudah fase 5 3/10. Penurunan sudah ada sebelum fase 5; perubahan fase 5 tidak menurunkan kategori mana pun
  (selaras dengan korpus 0 keputusan berubah dan payload prompt identik).
- Penyebab yang terlihat, di luar fase 5:
  - Ranking tunggal ("Bulan apa ... tertinggi", "Tahun berapa ...") ditulis tanpa `LIMIT 1`; `ranking.count`
    dari interpretasi model kosong sehingga gerbang ranking tidak memeriksa. 5 Des model menulis `LIMIT 1` sendiri.
  - Kasus klarifikasi lanjutan: `respond_to_conversation` ditolak validasi skema berulang (6 kali), padahal pagi
    yang sama lulus dalam satu panggilan; dugaan perilaku model di balik router free-use.
