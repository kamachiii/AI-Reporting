# POC Vanna 2.0 — Uji Pemisahan Variabel: Vanna TANPA Verifier

> **Status:** SELESAI
> **Branch:** `feat/vanna-poc` (HEAD `ce75ba9` + perubahan belum di-commit)
> **Tanggal:** 2026-09-24
> **Pertanyaan yang diuji:** *"mungkin verifier custom yang membuat Vanna salah —
> coba test Vanna TANPA verifier."*
> **Jawaban singkat:** **Tidak. Verifier bukan penyebab Vanna salah.** Verifier membuat
> Vanna **buta** (0 SQL lolos), bukan membuat SQL-nya salah. Tanpa verifier, Vanna tetap
> salah secara domain di 2 dari 4 pertanyaan (dan 1 pertanyaan gagal total walau budget
> iterasi digandakan). Rekomendasi **JANGAN MIGRASI** tidak berubah — justru diperkuat.

---

## 1. Koreksi penting sebelum membandingkan

Premis "POC kemarin menguji Vanna **+ verifier**" tidak akurat secara historis. Bukti:

| Bukti | Isi |
|---|---|
| `git log -S "verify_sql" -- backend/poc_vanna/02_generate.py` | **kosong** — tidak pernah ada `verify_sql` di script M3 |
| `git show 1d71443:backend/poc_vanna/02_generate.py` | hanya ada `PerekamRegistry.transform_args` yang **merekam** SQL, tidak memverifikasi |
| `docs/POC-VANNA-HASIL.md` §5 | angka 0/4 itu berasal dari `02_generate.py` (M3) — yakni **tanpa** verifier |
| `docs/POC-VANNA-HASIL.md` §6 | verifier baru dipasang di **M4** (`03_verifier_hook.py`) untuk uji keamanan DDL/injeksi |

Jadi **skenario B (Vanna tanpa verifier) sebenarnya sudah pernah dijalankan** dan hasilnya
sudah 0/4. Namun karena kesimpulan itu dipakai sebagai dasar keputusan "JANGAN migrasi",
pengujian ulang terkontrol tetap layak dilakukan — dan memang memberi informasi baru:
**di skenario B Vanna hari ini mendapat 2/4** (variansi antar-run), sementara skenario A
(verifier ON) = **0 SQL sama sekali**. Detail di §4–§6.

---

## 2. Metodologi (apples-to-apples)

| Aspek | Nilai |
|---|---|
| DB | **hanya** clone `poc_vanna_tenant` @ `localhost:5432` (guard keras di tiap script) |
| LLM | `glm-5.3-flash-promo` via ByNara `https://router.bynara.id/v1` |
| temperature | `0.0` (sama di kedua skenario) |
| `max_tool_iterations` | `6` (sama di kedua skenario; default M3) |
| Pertanyaan | **4 pertanyaan identik dengan M3** (lihat §4) |
| Kredensial | didekripsi runtime dari `ai_configs` (Fernet) → environment variable; **tidak pernah ditulis ke file** |
| SQL hasil Vanna | **tidak dieksekusi manual** oleh kami. Yang dieksekusi hanya oleh Vanna sendiri (wajib, karena tanpa `run_sql` Vanna tidak punya cara apa pun menemukan schema) |

Harness kedua skenario identik; **satu-satunya pembeda** adalah pemasangan verifier di
`ToolRegistry.transform_args`:

- **Skenario A** — `02a_generate_verifier.py`: `app.services.sql_guard.verify_sql`
  dipasang (pola M4), `ToolRejection` saat gate gagal. Efek: `information_schema`/
  `pg_catalog` ditolak gate `whitelist`.
- **Skenario B** — `02b_generate_noverifier.py`: salinan `02_generate.py` (M3).
  **Tanpa verifier, tanpa blokir `information_schema`, schema bebas.**

Safety (bukan verifier): runner di kedua skenario menolak statement non-`SELECT`, murni
agar clone tidak bisa dirusak LLM. Ini tidak menyentuh schema discovery maupun penilaian SQL.

---

## 3. Perbandingan A vs B — ringkasan

| Dimensi | **A: Vanna + verifier** | **B: Vanna tanpa verifier** | Arah |
|---|---|---|---|
| SQL yang **lolos** ke eksekusi | **0 / 4** | **4 / 4** | B unggul |
| SQL **jawaban** dihasilkan (bukan query schema) | 0 / 4 | 3 / 4 | B unggul |
| **Akurasi domain** (KB: tabel + metrik + filter wajib) | **0 / 4** | **2 / 4** | B unggul |
| Filter `batal` diterapkan | 0 / 4 | 2 / 4 | B unggul |
| Filter `retur` diterapkan (KB mewajibkan) | 0 / 4 | **0 / 4** | seri (dua-duanya gagal) |
| Query schema (`information_schema`/`pg_catalog`) | 0 berhasil (39 ditolak) | **18 berhasil** | B unggul |
| Waktu rata-rata / pertanyaan | 67,82 s | **58,97 s** | B unggul |
| Total waktu 4 pertanyaan | 271,29 s | **235,86 s** | B unggul |
| Strategi saat schema tak terlihat | **menebak nama tabel** (`penjualan`, `sales`, `transaksi_servis`) → semua ditolak | mencari di katalog schema | — |

**Jawaban atas tiga pertanyaan pembanding:**

1. **Akurasi naik?** Naik, tapi dari **0 SQL** menjadi **SQL yang jalan & sebagian benar**
   (2/4). Yang perlu dicatat: tanpa verifier pun Vanna **tetap melanggar aturan domain**
   pada 2 pertanyaan, dan **tidak pernah** menerapkan filter `retur` di satu pun pertanyaan.
2. **Kecepatan naik?** Naik tipis (58,97 s vs 67,82 s rata-rata; −13%). Penyebabnya
   masuk akal: di skenario A Vanna membakar 6–11 tool call yang semuanya ditolak, lalu
   menyerah. Dua-duanya tetap 4–6 round-trip LLM+tool per pertanyaan.
3. **Schema yang dipilih Vanna lebih baik?** Ya, lebih baik (menemukan `untt_penjualan`
   dan `untm_salesman` di Q1/Q3) — tetapi **masih jauh dari benar**, karena Vanna tidak
   punya glosarium domain: ia memilih **view** `cari_untt_penjualan` di Q2, dan gagal
   total menemukan `srvt_wo` di Q4 (bahkan dengan budget iterasi 2×).

---

## 4. Hasil per pertanyaan — Skenario B (Vanna TANPA verifier)

`max_iter=6`, temperature 0.0. Verdict = penilaian **struktural** terhadap aturan KB
(`app/services/automotive_thesaurus.py`), bukan benchmark statistik.

| # | Pertanyaan | Tabel yang dipilih Vanna | SQL final (ringkas) | `batal` | `retur` | Waktu | Tool call (meta) | Verdict |
|---|---|---|---|---|---|---|---|---|
| 1 | berapa total penjualan 2025 | **`untt_penjualan`** ✅ | `SELECT COUNT(*) AS jumlah_unit, SUM(hjakhir) AS total_penjualan_akhir, SUM(hjdpp) AS total_dpp FROM untt_penjualan WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01' AND (batal IS NOT TRUE)` | ✅ | ❌ | 46,70 s | 5 (4) | **SESUAI DOMAIN** |
| 2 | berapa jumlah unit terjual tahun 2025 | `cari_untt_penjualan` (**view**) ❌ | `SELECT COUNT(*) AS jumlah_unit_terjual, MIN(tanggal), MAX(tanggal) FROM cari_untt_penjualan WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01'` | ❌ | ❌ | 69,08 s | 4 (3) | TIDAK SESUAI |
| 3 | siapa 5 salesman dengan penjualan tertinggi 2025 | **`untt_penjualan` ⋈ `untm_salesman`** ✅ | `SELECT s.nama, COUNT(p.nomor) AS jumlah_unit, SUM(p.hjakhir) AS total_penjualan FROM untt_penjualan p LEFT JOIN untm_salesman s ON p.kode_salesman = s.kode WHERE p.tanggal >= '2025-01-01' AND p.tanggal < '2026-01-01' AND (p.batal = false OR p.batal IS NULL) GROUP BY s.nama ORDER BY total_penjualan DESC LIMIT 5` | ✅ | ❌ | 60,79 s | 6 (5) | **SESUAI DOMAIN** |
| 4 | total omzet servis bengkel tahun 2025 | *(tidak sampai)* — SQL terakhir justru `information_schema.tables` | `SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' AND (LOWER(table_name) LIKE 'srvw%' OR LOWER(table_name) LIKE 'wo%') ORDER BY table_name` | ❌ | ❌ | 59,29 s | 6 (6) | TIDAK SELESAI (habis budget iterasi) |

**Detail penting pertanyaan #4 (uji tambahan, budget digandakan `max_iter=12`):**
Vanna memakai 14 tool call (12 di antaranya query schema) dan **tetap gagal** — tabel yang
akhirnya dipilih `untt_fakturumum` (keluarga faktur umum, bukan work order bengkel),
tanpa filter `batal`, 146,33 s. Ia sempat menembak `untt_fakturumum ... batal = false`
(tanda filter bisnis dipakai bila kolomnya dikenal) — **tetapi ke tabel yang salah**.
Pola pencariannya (`%serv%`, `%bengkel%`, `wo%`, `srvw%`) melewatkan tabel inti `srvt_wo`.

**Kesimpulan B:** akurasi 2/4, dengan pola kegagalan yang persis sama seperti temuan POC
awal — **salah tabel** (Q2: view; Q4: `untt_fakturumum`) dan **filter bisnis tidak lengkap**
(`retur` tidak pernah dipakai; `batal` hanya 2/4).

---

## 5. Hasil per pertanyaan — Skenario A (Vanna + verifier)

`max_iter=6`. Verifier = `sql_guard.verify_sql` pada `transform_args`.

| # | Pertanyaan | SQL lolos verifier | Ditolak | Gate | Tabel dipilih | `batal`/`retur` | Waktu | Tool call |
|---|---|---|---|---|---|---|---|---|
| 1 | berapa total penjualan 2025 | **tidak ada** | 11 | `whitelist` ×11 | — | ❌/❌ | 53,42 s | 11 |
| 2 | berapa jumlah unit terjual tahun 2025 | **tidak ada** | 11 | `whitelist` ×11 | — | ❌/❌ | 77,31 s | 11 |
| 3 | siapa 5 salesman dengan penjualan tertinggi 2025 | **tidak ada** | 6 | `whitelist` ×6 | — | ❌/❌ | 84,61 s | 6 |
| 4 | total omzet servis bengkel tahun 2025 | **tidak ada** | 11 | `whitelist` ×11 | — | ❌/❌ | 55,95 s | 11 |
| | **Total** | **0 / 4** | **39** | `whitelist` | | | **271,29 s** (rata 67,82 s) | 39 |

Semua penolakan berasal dari **satu gate yang sama**: `whitelist` — karena baik
`information_schema.*` maupun `pg_catalog.*` tidak ada di `schema_config` tenant.

Efek berantainya yang paling penting terlihat di **perilaku Vanna**, bukan di gate:

```
Q1 percobaan 1 : SELECT ... FROM information_schema.columns ...        -> DITOLAK
Q1 percobaan 2 : SELECT * FROM penjualan LIMIT 5                       -> DITOLAK  (tabel tidak ada)
Q1 percobaan 3 : SELECT * FROM sales LIMIT 5                           -> DITOLAK  (tabel tidak ada)
Q1 percobaan 4-11: transaksi / orders / sales_summary / penjualan_2025 /
                   data_penjualan / penjualan_produk / revenue /
                   total_penjualan                                    -> DITOLAK semua
```

Artinya: begitu satu-satunya kanal penemuan schema ditutup, Vanna **berhalusinasi nama
tabel generik** (`sales`, `transaksi_servis`, `omzet_servis`, `nota`) sampai budget
iterasinya habis. Uji tambahan `max_iter=12` untuk Q1 memberi hasil sama: 9 tool call,
**9 ditolak, 0 lolos** — menambah budget tidak menolong sama sekali.

**Kesimpulan A:** verifier **tidak merusak** SQL Vanna; ia membuat Vanna **tidak punya
SQL sama sekali**. Ini konflik struktural, bukan bug verifier: verifier benar menolak
`information_schema` (keamanan), tetapi itu **satu-satunya cara Vanna 2.0 mengenal schema**.

---

## 6. Perbandingan dengan M3 yang terdokumentasi (sesama "tanpa verifier")

Skenario B hari ini vs `docs/POC-VANNA-HASIL.md` §5 (M3, juga tanpa verifier):

| # | M3 terdokumentasi (2026-09-24, lebih awal) | B hari ini (re-run) | Catatan |
|---|---|---|---|
| 1 | `TaxInvoice` ⋈ `GoodService` ❌ | `untt_penjualan` + `batal` ✅ | **berbeda** — kualitas tabel naik di run ini |
| 2 | `cari_untt_penjualan` (view) ❌ | `cari_untt_penjualan` (view) ❌ | **konsisten gagal** (kesukaan pada view) |
| 3 | `cari_untt_penjualan` ⋈ `api_salesmandata` ❌ | `untt_penjualan` ⋈ `untm_salesman` ✅ | **berbeda** — kali ini benar |
| 4 | `srvt_faktur` ⚠️ (tanpa `retur`) | `untt_fakturumum` / tidak selesai ❌ | **dua-duanya gagal** |
| Akurasi | 0 / 4 | 2 / 4 | variansi antar-run |
| Rata-rata waktu | 93,2 s | 58,97 s | lebih cepat, tapi tetap 4–6 round-trip |

**Implikasi metodologis (jujur):** dengan temperature 0.0 pun hasil Vanna **tidak stabil
antar-run** (2/4 vs 0/4 pada skenario yang sama). Jadi baik angka 0/4 maupun 2/4 **tidak
boleh** dipakai sebagai klaim benchmark — n=4 dan non-deterministik. Yang **stabil dan
berulang di semua run** adalah pola kegagalannya: (a) tabel salah/berbeda keluarga,
(b) filter `retur` tidak pernah diterapkan, (c) kecenderungan memilih `view`.

---

## 7. Vonis atas hipotesis

| Hipotesis | Status | Bukti |
|---|---|---|
| "Verifier yang membuat Vanna salah" | **DITOLAK** | Tanpa verifier Vanna tetap salah domain di 2/4 (Q2 view tanpa filter; Q4 gagal walau `max_iter` digandakan); filter `retur` 0/4 di kedua skenario |
| "Verifier membuat Vanna tidak bisa bekerja" | **DITERIMA** | A = 0 SQL lolos, 39 penolakan `whitelist`, semua kanal schema (`information_schema`, `pg_catalog`) tertutup; Vanna lalu berhalusinasi nama tabel |
| "Akar masalahnya Vanna 2.0 tidak punya injeksi schema" | **DIPERKUAT** | Di kedua skenario Vanna harus menemukan schema sendiri lewat `run_sql`; di A kanal itu tertutup → 0 SQL; di B kanal itu terbuka → masih 2/4 |

**Kesimpulan:** pertukaran yang nyata bukan "verifier vs akurasi", melainkan
**"keamanan vs kemampuan Vanna"** — dan itu justru argumen terkuat untuk tidak migrasi:
setiap deployment Vanna 2.0 yang aman **wajib** memblokir `information_schema`, yang
berarti **wajib** mematikan satu-satunya mekanisme Vanna mengenali schema.

---

## 8. Caveat (agar tidak overclaim)

1. **n = 4**, dan LLM non-deterministik walau temperature 0.0 (terbukti: 0/4 vs 2/4 pada
   skenario B). Angka di dokumen ini adalah **observasi**, bukan benchmark.
2. **Verdict "SESUAI DOMAIN" bersifat struktural** (tabel inti + metrik + filter wajib
   ada di teks SQL) — bukan verifikasi angka hasil. SQL sengaja **tidak** dijalankan
   manual untuk mengambil nilai.
3. **Budget iterasi** (`max_iter=6`, sama seperti M3) ikut membatasi: Q4 skenario B
   berhenti di query schema, bukan karena salah menjawab. Karena itu Q4 diuji ulang
   dengan `max_iter=12` — hasilnya tetap salah.
4. Skenario A dan B memakai **latar belakang model yang sama** (`glm-5.3-flash-promo`).
   Kesimpulan tidak otomatis berlaku untuk model lain.
5. Deteksi "view" memakai pola nama (`cari_`, `api_`, `vw_`, `view_`) — 774 dari 2387
   objek `public` cocok pola ini.

---

## 9. Reproduksi

```powershell
# Prasyarat: DB clone poc_vanna_tenant + .env.poc (lihat docs/POC-VANNA-HASIL.md §10)

# Skenario B — Vanna TANPA verifier (4 pertanyaan, ~4 menit)
.\backend\poc_vanna\_jalankan_poc.ps1 -Script "02b_generate_noverifier.py"

# Skenario A — KONTROL: Vanna + verifier (4 pertanyaan, ~4,5 menit)
.\backend\poc_vanna\_jalankan_poc.ps1 -Script "02a_generate_verifier.py"

# Uji tambahan (budget iterasi digandakan, tanpa menimpa artefak utama)
.\backend\poc_vanna\_jalankan_poc.ps1 -Script "02b_generate_noverifier.py" `
  -Pertanyaan "total omzet servis bengkel tahun 2025" -MaxIter 12 -Out "hasil_B_q4_iter12.json"
.\backend\poc_vanna\_jalankan_poc.ps1 -Script "02a_generate_verifier.py" `
  -Pertanyaan "berapa total penjualan 2025" -MaxIter 12 -Out "hasil_A_q1_iter12.json"
```

Launcher `_jalankan_poc.ps1` mendekripsi kredensial dari `ai_configs` (Fernet) ke
environment variable proses; **key tidak pernah ditulis ke file** (aturan POC §10).

---

## 10. Artefak & berkas

| Berkas | Isi |
|---|---|
| `backend/poc_vanna/02b_generate_noverifier.py` | Skenario B — salinan M3, **tanpa** verifier, **tanpa** blokir `information_schema` |
| `backend/poc_vanna/02a_generate_verifier.py` | Skenario A (kontrol) — harness identik + verifier custom |
| `backend/poc_vanna/_jalankan_poc.ps1` | Launcher: dekripsi kredensial → env → jalankan venv-vanna |
| `backend/poc_vanna/_kredensial_llm.py` | Pengambil kredensial `ai_configs` (mode `--cek` tersamarkan) |
| `backend/poc_vanna/_artefak/hasil_B_noverifier.json` | Hasil mentah B (4 pertanyaan, semua SQL) |
| `backend/poc_vanna/_artefak/hasil_A_verifier.json` | Hasil mentah A (4 pertanyaan, 39 penolakan + reason) |
| `backend/poc_vanna/_artefak/hasil_B_q4_iter12.json` | Uji tambahan B Q4, `max_iter=12` |
| `backend/poc_vanna/_artefak/hasil_A_q1_iter12.json` | Uji tambahan A Q1, `max_iter=12` |

`_artefak/` ter-gitignore (aturan POC sudah ada di `.gitignore`).

---

## 11. Dampak pada keputusan POC

**Rekomendasi tidak berubah: JANGAN MIGRASI ke Vanna 2.0.**

Uji pemisahan variabel ini justru menutup satu-satunya celah pembelaan yang tersisa untuk
Vanna ("mungkin verifier kami yang merusaknya"). Terbukti: tanpa verifier, Vanna tetap
melanggar aturan domain yang sudah ditegakkan kode di custom engine (tabel dari skema
efektif + glosarium, filter `batal`/`retur` wajib), dan dengan verifier ia tidak
menghasilkan SQL sama sekali. Sesuai §8 `docs/POC-VANNA-HASIL.md`, jalur yang benar tetap:
**perkuat custom engine** (glosarium + skema efektif) dan **perluas golden-set**.
