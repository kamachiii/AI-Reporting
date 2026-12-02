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
