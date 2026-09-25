# DIAGNOSA — Timeout tab "Jasa Servis Bengkel" (2024/2023)

> Status: **DIAGNOSA SAJA — belum ada perbaikan yang diterapkan.**
> Read-only: semua query diagnosa dijalankan dengan
> `SET default_transaction_read_only = on` + `SET statement_timeout = 0`
> **hanya pada sesi diagnosa**. Tidak ada perubahan pada DB core, DB tenant,
> ENV, migration, maupun `STATEMENT_TIMEOUT` produksi.
> Branch `master`, HEAD `1e4000c`.

---

## 1. Sumber data & identifikasi query yang timeout

`audit_logs` (DB core `ai-dms` @ localhost:5433). Tidak ada prompt harfiah
"hasil analitik 2023"; entry yang cocok dengan gejala (tab servis timeout,
tab penjualan sukses) adalah:

| audit id | user | branch | prompt | status | exec_ms (wall audit) | created_at (UTC) |
|---|---|---|---|---|---|---|
| **4293** | 6 | TST_02 | data perbandingan servis 20000km penjualan 2024 | **error** | 62.453 | 2026-09-25 04:15:00 |
| **4294** | 6 | TST_02 | data perbandingan servis 20000km penjualan 2024 | **error** | 54.406 | 2026-09-25 04:17:06 |
| 4295 | 4 | TST_01 | data perbandingan servis 20000km penjualan 2024 | success | 65.516 | 2026-09-25 04:18:32 |
| 518 | — | TST_02 | Tampilkan total unit terjual dan omzet penjualan tahun 2023 | success | **6.217** | 2026-09-10 07:34:47 |
| 453 | — | TST_01 | aku mau dong tampilin data dari tahun 2023 vs 2024 … | success | 18.578 | 2026-09-09 07:15:18 |

`user_id=6` → TST_02 → `db_connections.id` →
**`demo_otobitzcloud` @ `103.179.57.59:5432`** (PostgreSQL 18.6, Ubuntu).
Prompt user menyebut 2023; SQL yang di-generate berfilter **2024** — LLM salah
tahun, tetapi itu **bukan** penyebab timeout (lihat §4: biaya query tidak
bergantung tahun).

### 1a. SQL yang TIMEOUT (audit 4294, lengkap, verbatim)

```sql
SELECT
    COUNT(DISTINCT w.nomor) AS unit_entry_servis_20000km,
    COUNT(DISTINCT f.nomor) AS jumlah_faktur_servis_20000km,
    COALESCE(SUM(f.grandtotal), 0) AS omzet_servis_20000km,
    (
        SELECT COUNT(DISTINCT p.nomor)
        FROM untt_penjualan p
        WHERE p.tanggal >= DATE '2024-01-01'
          AND p.tanggal < DATE '2025-01-01'
          AND p.batal = false
          AND p.retur = false
    ) AS unit_penjualan_2024,
    (
        SELECT COALESCE(SUM(p.hjakhir), 0)
        FROM untt_penjualan p
        WHERE p.tanggal >= DATE '2024-01-01'
          AND p.tanggal < DATE '2025-01-01'
          AND p.batal = false
    ) AS omzet_penjualan_2024
FROM srvt_wo w
JOIN (
    SELECT DISTINCT d.nomor_wo
    FROM srvt_wodetail d
    WHERE (
        d.nama_tasklist ILIKE '% 20.000%'
        OR d.nama_tasklist ILIKE '20.000%'
        OR d.nama_tasklist ILIKE '% 20K%'
        OR d.nama_tasklist ILIKE '20K%'
        OR d.nama_tasklist ILIKE '%(20K)%'
        OR d.nama_tasklist ILIKE '% 20000%'
        OR d.nama_tasklist ILIKE '20000%'
    )
    AND d.nama_tasklist NOT ILIKE '%120K%'
    AND d.nama_tasklist NOT ILIKE '%220K%'
    AND d.nama_tasklist NOT ILIKE '%120.000%'
    AND d.nama_tasklist NOT ILIKE '%220.000%'
) d20 ON d20.nomor_wo = w.nomor
JOIN srvt_faktur f ON f.nomor_wo = w.nomor
WHERE w.batal = false
  AND NOT COALESCE(f.batal, false)
  AND f.tanggal >= DATE '2024-01-01'
  AND f.tanggal < DATE '2025-01-01'
```

Pesan error tersimpan:
`"Kueri membutuhkan waktu kalkulasi terlalu lama (>15 detik). Silakan persempit filter atau rentang waktu kueri Anda."`

Pesan itu berasal dari **`vanna_engine.py:5629 / 5642`**, yaitu jalur
eksekusi yang men-set `SET statement_timeout = '15000'`
(`vanna_engine.py:1489`). Jadi **bukan** executor gerbang #6
(`query_executor.py:154`, `STATEMENT_TIMEOUT` = `10s`). Kedua budget
(10 s dan 15 s) sama-sama terlampaui oleh query ini.

### 1b. SQL pembanding yang SUKSES (audit 518, Penjualan 2023)

```sql
SELECT
  COUNT(*) FILTER (WHERE NOT COALESCE(batal, false) AND NOT COALESCE(retur, false)) AS unit_terjual,
  COALESCE(SUM(hjakhir) FILTER (WHERE NOT COALESCE(batal, false) AND NOT COALESCE(retur, false)), 0) AS omzet
FROM untt_penjualan
WHERE tanggal >= '2023-01-01' AND tanggal < '2024-01-01'
```

Query ini menyentuh **satu** tabel, **14.045 baris**, tanpa pola teks.
`exec_ms` 6.217 ms di audit adalah **wall time seluruh request** (termasuk
panggilan LLM), bukan durasi SQL — durasi SQL-nya hanya **4 ms** (§3).

---

## 2. Konteks objek (tenant TST_02 / `demo_otobitzcloud`)

| tabel | est. rows | ukuran total |
|---|---|---|
| `srvt_wodetail` | 927.136 | **162 MB** |
| `srvt_wo` | 138.738 | 108 MB |
| `srvt_faktur` | 139.583 | 66 MB |
| `untt_penjualan` | 14.045 | 6.984 kB (≈6,8 MB) |

`srvt_wodetail`: `nama_tasklist` **0 NULL**, **7.478 nilai unik**.

Tipe kolom kunci join: `srvt_wo.nomor`, `srvt_wodetail.nomor_wo`,
`srvt_faktur.nomor_wo`, `srvt_faktur.nomor` → **semuanya `varchar(15)`,
cocok** (yang muncul sebagai `(nomor)::text = (nomor_wo)::text` di plan
hanyalah rendering internal perbandingan varchar PostgreSQL — **bukan**
mismatch tipe).

---

## 3. Hasil EXPLAIN (ANALYZE, BUFFERS) — SQL audit 4294

Plan (baris kunci; angka aktual, cache sebagian hangat):

```
Aggregate  (cost=43988.24..43988.25 rows=1 width=48)
           (actual time=3743.890..3744.080 rows=1.00 loops=1)
  Buffers: shared hit=9192 read=18394
  ->  Sort  (cost=43984.29..43985.27 rows=395 width=38)
             (actual time=3742.480..3742.766 rows=981.00 loops=1)
        Sort Key: w.nomor   Sort Method: quicksort  Memory: 78kB
        ->  Nested Loop  (cost=32713.28..43967.25 rows=395 width=38)
                         (actual time=3663.008..3741.574 rows=981.00 loops=1)
              Join Filter: ((w.nomor)::text = (d.nomor_wo)::text)
              ->  Hash Join  (cost=32712.86..42378.27 rows=397 width=54)
                             (actual time=3662.963..3734.902 rows=981.00 loops=1)
                    Hash Cond: ((f.nomor_wo)::text = (d.nomor_wo)::text)
                    ->  Seq Scan on srvt_faktur f  (cost=0.00..9645.74 rows=7490 width=38)
                             (actual time=0.572..67.766 rows=14802.00 loops=1)
                          Filter: ((NOT COALESCE(batal,false))
                                   AND (tanggal >= '2024-01-01') AND (tanggal < '2025-01-01'))
                          Rows Removed by Filter: 124781
                    ->  Hash  (cost=32622.30..32622.30 rows=7245 width=16)
                              (actual time=3662.343..3662.530 rows=9613.00 loops=1)
                          Buckets: 16384  Batches: 1  Memory Usage: 579kB
                          ->  Unique  (cost=31705.55..32622.30 rows=7245 width=16)
                                      (actual time=3652.624..3659.886 rows=9613.00 loops=1)
                                ->  Gather Merge  (cost=31705.55..32603.04 rows=7706 width=16)
                                                 (actual time=3652.622..3657.214 rows=9615.00 loops=1)
                                      Workers Planned: 2   Workers Launched: 2
                                      ->  Sort  (cost=30705.52..30713.55 rows=3211 width=16)
                                                (actual time=3646.960..3647.307 rows=3205.00 loops=3)
                                            ->  Parallel Seq Scan on srvt_wodetail d
                                                  (cost=0.00..30518.50 rows=3211 width=16)
                                                  (actual time=2.590..3642.231 rows=3205.00 loops=3)
                                                  Filter: (11 ekspresi ILIKE pada nama_tasklist)
                                                  Rows Removed by Filter: 305840   <-- PER WORKER
              ->  Index Scan using srvt_wo_pkey on srvt_wo w
                    (cost=0.42..3.99 rows=1 width=16) (actual time=0.006..0.006 rows=1.00 loops=981)
Planning Time: 4.959 ms
Execution Time: 3744.348 ms
```

**Titik panasnya tunggal, dan ini buktinya:** `Parallel Seq Scan on
srvt_wodetail` (`actual time=2.590..3642.231` per worker) menyumbang
**3.642 ms dari 3.744 ms total eksekusi = 97,3 %**. Sisanya (join, hash,
sort, agregat, kedua subkueri penjualan) total hanya ≈102 ms.

`Rows Removed by Filter: 305840` per worker × 3 partisi ≈ **927.136 baris** —
yaitu **seluruh tabel** dibaca dan diuji 11 ekspresi `ILIKE`, hanya untuk
menghasilkan 9.615 baris (≈1,04 %).

### 3a. Isolasi biaya — berapa yang disebabkan filter teks vs join

| # | komponen | wall (cache hangat) | wall (cache dingin, run-1) |
|---|---|---|---|
| 4a | `COUNT(*)` polos `srvt_wodetail` (927.136 baris) | 146 ms | — |
| 4b | **1** pola `ILIKE '% 20.000%'` saja | 1.238 ms | — |
| 4c | **7 pola ILIKE + 4 NOT ILIKE** (tabel tunggal, tanpa join) | 10.918 ms | — |
| 4d | join `srvt_wo`↔`srvt_wodetail` penuh, **tanpa filter teks** | — | 687 ms |
| 4e | **SQL audit 4294 utuh (yang timeout)** | 3.968 ms | **10.729 ms** |
| 4f | Penjualan 2023 (pembanding sukses) | **100 ms** | — |

Kesimpulan isolasi:

- Filter 11 pola `ILIKE` **sendirian, pada satu tabel, tanpa join apa pun**
  sudah memakan **10.918 ms** (cold) — sudah melampaui budget 10 s dan 15 s.
  Jadi join dan subkueri **bukan** penyebab utama.
- Join penuh `srvt_wo`↔`srvt_wodetail` 927 ribu baris hanya 687 ms.
- Kedua subkueri `untt_penjualan` (14 ribu baris) hanya ≈50 ms total,
  dan itu pun ikut terlihat di plan (`InitPlan 1` cost 967, `InitPlan 2`
  cost 917 — di bawah 1.000, sementara scan `srvt_wodetail` cost **30.518**).
- Rasio tab servis vs tab penjualan: **≈3.968 / 100 ms ≈ 40×** (hangat),
  dan **≈10.729 / 100 ms ≈ 107×** (dingin).

### 3b. Kenapa cache dingin 10,7 s tapi hangat 4,0 s

`shared_buffers = 128 MB` (16384 × 8 kB) sedangkan `srvt_wodetail` sendiri
**162 MB** — tabel tidak muat di cache. Eksekusi dingin membaca
`read=11.225` page (≈88 MB) dari disk server remote
(`103.179.57.59`) dan langsung menembus 10 s. Eksekusi berikutnya
`read=18.394` namun banyak `hit` → 3,7 s. Inilah sebabnya gejala tampak
**flaky**: audit 4293 & 4294 timeout, 4295 (TST_01, DB lain) sukses,
SQL yang *sama persis* bisa lolos atau gagal tergantung cache dan beban.

---

## 4. Index yang ada — dan yang hilang

Perintah yang diminta:

```sql
SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'srvt_wodetail';
```

Hasil **lengkap** (hanya satu index, di seluruh 4 tabel terkait):

| tabel | index | definisi |
|---|---|---|
| `srvt_wodetail` | `srvt_wodetail_pkey` | `UNIQUE btree (nomor_wo, kode_tasklist)` |
| `srvt_wo` | `srvt_wo_pkey` | `UNIQUE btree (nomor, kodesubcabang, kodegrupcabang, kodecompany, kode_cabang)` |
| `srvt_faktur` | `srvt_faktur_pkey` | `UNIQUE btree (nomor, kodesubcabang, kodegrupcabang, kodecompany, kode_cabang)` |
| `untt_penjualan` | `untt_penjualan_pkey` | `UNIQUE btree (nomor, nomor_matching, norangka, kodesubcabang, kodegrupcabang, kodecompany, kode_cabang)` |

Jawaban langsung atas pertanyaan "apakah `nama_tasklist` punya index":
**TIDAK ADA.** Nol index pada `srvt_wodetail.nama_tasklist`.

Index lain yang juga **tidak ada** (padahal relevan):

- `srvt_wodetail.nomor_wo` — hanya ada sebagai **kolom pertama PK**,
  jadi sebenarnya terpakai (terbukti `Index Only Scan using
  srvt_wodetail_pkey` di uji join-only, `Index Searches: 1`).
- `srvt_wo.tanggal` — **tidak ada**.
- `srvt_faktur.tanggal` / `srvt_faktur.nomor_wo` — **tidak ada**
  (`nomor_wo` hanya kolom biasa; PK-nya berawalan `nomor`).
- `untt_penjualan.tanggal` — **tidak ada**.

Kondisi statistik: `n_dead_tup = 0` di keempat tabel, `last_autoanalyze`
2026-08-26 → **tidak ada masalah bloat atau statistik basi**.

**Ekstensi:** hanya `plpgsql` terpasang. `pg_trgm` **tersedia**
(v1.6) tapi **belum di-install** → index trigram belum bisa dibuat tanpa
`CREATE EXTENSION pg_trgm` (butuh hak tulis; di luar batas diagnosa ini).

**Funnel selektivitas 11 pola** (dari 927.136 baris) — menjelaskan kenapa
desain 11 pola ini mahal namun tidak menyaring apa pun:

| pola | baris cocok |
|---|---|
| `ILIKE '% 20.000%'` | 7.325 |
| `ILIKE '% 20K%'` | 2.290 |
| `ILIKE '20.000%'` | **0** |
| `ILIKE '20K%'` | **0** |
| `ILIKE '%(20K)%'` | **0** |
| `ILIKE '% 20000%'` | **0** |
| `ILIKE '20000%'` | **0** |
| `NOT ILIKE '%120K%'` | 389 |
| `NOT ILIKE '%120.000%'` | 209 |
| `NOT ILIKE '%220K%'` | **0** |
| `NOT ILIKE '%220.000%'` | **0** |

**7 dari 11 pola cocok 0 baris** (4 pola pencari + 2 pola pengecualian,
plus satu lagi nol), tetapi **seluruhnya tetap dievaluasi untuk setiap
927.136 baris**. Inilah pemborosan CPU yang dominan.

---

## 5. Kenapa Penjualan lebih ringan dari Servis

| aspek | Penjualan 2023 (sukses) | Servis 20.000 KM (timeout) |
|---|---|---|
| tabel disentuh | 1 (`untt_penjualan`) | 3 (`srvt_wodetail`, `srvt_wo`, `srvt_faktur`) |
| baris dipindai | 14.045 (Seq Scan, 4 ms) | **927.136** (Parallel Seq Scan, 3.642 ms/workload) |
| predikat | `tanggal` range + 2 boolean | **11 ekspresi `ILIKE` (`%` di depan)** + join |
| index dipakai | tak perlu (tabel kecil) | tak ada yang bisa dipakai |
| Buffers | `shared hit=704` (5,5 MB) | `shared hit=9192 read=18394` (≈215 MB) |
| durasi SQL | **4 ms** | **3.744 ms (hangat) / 10.729 ms (dingin)** |
| headroom ke 10 s | 2.500× | **0,93×** → sering lewat |

Penyebab servis lebih berat, berurutan menurut kontribusi terukur:

1. **Domain datanya berbeda 66× lebih besar.** Servis menyaring 927.136 baris
   detail pekerjaan; penjualan hanya 14.045 baris unit. Tidak ada index yang
   menutupi selisih ini.
2. **`ILIKE` dengan `%` di depan bersifat full-scan by design.** Btree tidak
   dapat melayani pola berawalan wildcard; PostgreSQL **harus** membaca
   semua baris. Ditambah index `nama_tasklist` memang tidak ada.
3. **Filter tanggal tidak dapat mendahului filter teks.** Pada bentuk yang
   timeout, `f.tanggal` ada di query terluar sedangkan filter tasklist ada di
   dalam sub-CTE; planner mengeksekusi scan `srvt_wodetail` **lebih dulu**
   (cost 30.518 vs `srvt_faktur` 9.645), sehingga 927 ribu baris diuji
   sebelum satu pun baris tersaring keluar. (Bandingkan audit 4295 yang
   sukses: bentuknya mem-pushdown `w.tanggal` ke dalam CTE sehingga join
   `srvt_wo` lebih selektif — meski biayanya nyaris sama, 3.718 ms.)
4. **Anggaran yang dipakai terlalu ketat untuk bentuk query ini.** Gerbang
   #5 verifier memeriksa `EXPLAIN` (cost & rows) dengan budget
   `EXPLAIN_MAX_COST = 100.000` (`query_verifier.py:32`) dan
   `EXPLAIN_MAX_ROWS = 500.000`. Cost query ini **43.988** dan estimasi
   baris **395** → **lolos verifier dengan nyaman**, padahal eksekusi
   nyatanya 3,7–10,7 s. Estimasi planner (`rows=3211` untuk scan) juga
   jauh di bawah kenyataan (`actual rows=3205×3 = 9615` benar, tapi CPU
   per baris tidak terlihat di cost). Jadi gerbang EXPLAIN **tidak** mampu
   menangkap patologi ini — masalahnya di *actual*, bukan *estimated*.

---

## 6. Root cause

**Hipotesis yang TERBUKTI — gabungan A + B (A dominan, B pemicu langsung):**

- **A. Query memindai seluruh tabel besar `srvt_wodetail` (927.136 baris,
  162 MB) dengan 11 ekspresi `ILIKE` ber-wildcard depan, dan tidak ada index
  `nama_tasklist` (maupun ekstensi `pg_trgm`) yang bisa mempercepatnya.**
  Terbukti: filter teks sendirian = **10.918 ms** tanpa join apa pun;
  `Rows Removed by Filter: 305.840 × 3 ≈ 927.136`; scan = **97,3 %** total
  `Execution Time`.
- **B. Hasilnya tepat di ambang anggaran waktu (10 s executor / 15 s jalur
  vanna), sehingga berubah menjadi flaky karena `srvt_wodetail` (162 MB)
  melebihi `shared_buffers` (128 MB) dan DB tenant berada di server remote.**
  Terbukti: SQL yang sama = **10.729 ms dingin** (timeout) vs
  **3.968 ms hangat** (lolos); audit 4293 & 4294 timeout di TST_02
  sementara 4295 (SQL setara, DB lain) sukses.

**Hipotesis yang DIBANTAH (dengan bukti):**

- **C. Join yang salah / mismatch tipe kolom → DIBANTAH.** Semua kolom join
  `varchar(15)` dan cocok. `(x)::text` hanyalah rendering internal.
  Uji join penuh tanpa filter = **687 ms**.
- **D. Locking / kontensi transaksi → DIBANTAH.** Saat diagnosa: 1 koneksi,
  1 aktif, 0 `idle in transaction`, tidak ada query lain berjalan,
  `n_dead_tup = 0` di semua tabel, `statement_timeout` server default = 0.
- **E. Tabel membengkak / statistik basi → DIBANTAH.** `n_dead_tup = 0`,
  `last_autoanalyze` masih wajar (2026-08-26), `reltuples` cocok dengan
  `n_live_tup` (927.136).

Catatan tambahan (bukan penyebab, tapi memperburuk): LLM **salah tahun**
(prompt "2023" → SQL memfilter `2024`). Ini bug kualitas jawaban yang
terpisah dari timeout — tapi perlu dicatat karena tab yang dibandingkan
tidak sesuai permintaan user.

---

## 7. Rekomendasi fix (BELUM diterapkan)

Diurutkan menurut rasio manfaat/risiko. Perlu persetujuan karena menyentuh
DB tenant produksi dan/atau skema.

### 7.1 Perbaikan DB tenant (dampak terbesar, perlu izin pihak tenant)

1. **`CREATE EXTENSION IF NOT EXISTS pg_trgm;`** lalu
   **`CREATE INDEX CONCURRENTLY idx_srvt_wodetail_tasklist_trgm
   ON srvt_wodetail USING gin (nama_tasklist gin_trgm_ops);`**
   → GIN trigram adalah satu-satunya index yang benar-benar melayani
   `ILIKE '%...%'`. Ekspektasi: scan 927 ribu baris → puluhan ribu, durasi
   dari ~4–11 s ke ratusan ms.
   *Risiko:* `CREATE INDEX CONCURRENTLY` tidak boleh dalam transaksi; butuh
   hak superuser/owner; ukuran index tambahan (perkiraan ±10–20 MB untuk
   162 MB tabel berisi teks pendek).
2. **`CREATE INDEX CONCURRENTLY idx_srvt_wo_tanggal ON srvt_wo (tanggal);`**
   dan **`idx_srvt_faktur_tanggal ON srvt_faktur (tanggal);`**
   serta **`idx_untt_penjualan_tanggal ON untt_penjualan (tanggal);`**
   → memungkinkan filter periode mendahului filter teks.
   *Catatan:* `srvt_wo.tanggal` sempat `Seq Scan` 148.960.720 baris kumulatif;
   index ini juga membantu tab Penjualan/Performa lain.
3. **Naikkan `shared_buffers`** (kini 128 MB, tabel terbesar 162 MB) —
   keputusan pihak tenant/Otobitz, di luar kendali platform.

### 7.2 Perbaikan di sisi platform (tidak menyentuh DB tenant)

4. **Sederhanakan 11 pola `ILIKE` menjadi sesedikit mungkin.** Terukur:
   7 dari 11 pola cocok **0 baris** dan hanya menambah biaya CPU per baris.
   Bukti nilai nyata: satu pola `ILIKE '%20.000 KM%'` mencakup mayoritas
   (1.627 + 1.626 + 848 + 661 + 658 + 544 + 453 + 240 …), dan
   `'%20K%'` menangkap `'SERVICE PERAWATAN KM 20K (FS)'` (1.767) serta
   `'… (CP)'` (447). Pola `'20.000%'`, `'20K%'`, `'% 20000%'`,
   `'20000%'`, `'%(20K)%'` semuanya nol → **kandidat dihapus** setelah
   diverifikasi ke seluruh varian tenant.
   *Risiko:* perlu uji regresi lintas tenant (TST_01/TST_02/TST_03) supaya
   tidak ada varian tasklist yang hilang. Wajib lewat verifier.
5. **Pushdown filter periode ke dalam sub-CTE tasklist** (bentuk audit 4295,
   yang sukses) sebagai bentuk kanonik di prompt/hint `fanout_engine`.
   Hanya membantu bila rekomendasi #2 (index tanggal) sudah ada —
   tanpa index, `srvt_wo` juga `Seq Scan` (138.738 baris).
6. **Sediakan anggaran waktu eksplisit untuk fanout.** `SET statement_timeout
   = '15000'` (`vanna_engine.py:1489`) memberi ruang lebih dari gerbang #6
   (`10s`) padahal query fanout justru yang paling berat — pertimbangkan
   budget terpisah yang **lebih ketat** disertai pesan yang mengarahkan user,
   atau sebaliknya naikkan + beri progres, sesuai keputusan owner.
7. **Perkuat gerbang #5 (verifier).** `EXPLAIN_MAX_COST = 100.000` meloloskan
   query ini (cost 43.988) padahal nyatanya 3,7–10,7 s. Pertimbangkan sinyal
   tambahan: deteksi `Seq Scan` pada relasi berukuran besar
   (`pg_class.reltuples` / `pg_relation_size`) yang dipadukan dengan
   predikat non-sargable (`ILIKE '%…'`), lalu minta LLM menulis ulang atau
   tolak lebih awal dengan pesan yang jelas — bukan menggantung sampai timeout.
8. **Koreksi pemilihan tahun oleh LLM** (prompt "2023" → SQL "2024").
   Perlu ditelusuri di jalur perencanaan/fanout; ini bug terpisah.

### 7.3 Urutan yang disarankan

`#4 + #5` (murah, di kode, bisa diuji lokal dengan test yang ada) →
verifikasi ulang di TST_02 → bila masih >2 s, baru ajukan `#1 + #2`
ke pihak tenant (butuh izin tulis pada DB produksi).

---

## 8. Reproduksi

Skrip diagnosa read-only (dapat dijalankan ulang, **tidak** mengubah apa pun):

```powershell
cd backend
.venv\Scripts\python.exe scripts\diag_servis_2023.py        # audit 4294 + index + durasi
.venv\Scripts\python.exe scripts\diag_servis_2023_plan.py   # EXPLAIN ANALYZE + isolasi biaya
.venv\Scripts\python.exe scripts\diag_servis_2023_meta.py   # tipe kolom, index, setting, selektivitas
```

Ketiganya men-set `SET default_transaction_read_only = on` dan
`SET statement_timeout = 0` **hanya pada sesi diagnosa**; seluruh statement
berupa `SELECT` / `EXPLAIN` / katalog `pg_*`. Tidak ada DDL/DML, tidak ada
perubahan `STATEMENT_TIMEOUT` produksi, tidak ada index yang dibuat.
