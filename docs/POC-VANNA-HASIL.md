# POC Vanna 2.0 — Hasil

> **Status:** SELESAI (M0–M5)
> **Branch:** `feat/vanna-poc` (dari `master` @ `a62871b`)
> **Tanggal:** 2026-09-24
> **Tujuan:** menilai kelayakan Vanna 2.0 sebagai pengganti/pendamping *custom engine*
> DMS AI Platform — diuji **hanya** terhadap DB clone terisolasi.

---

## 1. Ringkasan eksekutif

> **⚠️ SEBAGIAN DIKOREKSI — lihat §13 dan §14.** Kesimpulan "0/4 benar" di §5 dan §12 ternyata
> **bukan cacat permanen Vanna**, melainkan akibat Vanna tidak dibekali KB domain. Setelah KB
> disuntikkan lewat custom tool resmi (§13), Vanna mencapai **4/4 dengan angka yang persis
> benar**, lebih cepat, dan **tanpa** menyentuh `information_schema`. **§14 membuktikan
> hipotesis lanjutannya: KB + verifier 6 gerbang bisa jalan bareng — 4/4, 0 penolakan verifier,
> 0 query `information_schema`, direplikasi dua putaran (4/4 dan 4/4).** Rekomendasi akhir tetap
> **jangan migrasi**, tetapi alasannya berbeda: keunggulannya berasal dari KB milik kami, bukan
> dari Vanna — dan risiko supply-chain (§7) tidak berubah.

**Rekomendasi: JANGAN MIGRASI ke Vanna 2.0.** Pertahankan custom engine.

Alasannya bukan "Vanna kurang akurat" (itu gejala), melainkan **cacat arsitektur**:

1. **Vanna 2.0 kehilangan inti yang membuat Vanna berguna.** Semua mesin schema/DDL/RAG
   (`add_ddl`, `train`, `get_training_data`, vector store) hanya ada di
   `vanna/legacy/` — API 0.x. Di `vanna/core` **nol** kemunculan `ddl`/`schema`.
   `DefaultSystemPromptBuilder` tidak menyuntikkan schema apa pun, dan tidak ada tool
   schema. Jadi LLM harus **menebak dari 832 tabel** setiap kali.
2. **Akurasi: 0 dari 4 pertanyaan benar** (lihat §5). Kegagalan konsisten: salah tabel
   dan/atau menghilangkan filter bisnis wajib (`batal=false AND retur=false`).
   Bahayanya, SQL-nya **tetap jalan dan mengembalikan angka yang terlihat masuk akal**.
3. **Verifier custom dan Vanna 2.0 saling bertabrakan secara struktural.**
   Karena tidak punya schema, Vanna menjelajah lewat `information_schema`;
   verifier custom (benar, demi keamanan) **memblokir** referensi non-`public`.
   Terbukti di uji end-to-end: percobaan pertama Vanna langsung ditolak verifier.
   *(Dikoreksi §14.6: tabrakan ini berlaku **hanya selama Vanna tidak dibekali KB**. Dengan KB,
   verifier 6 gerbang terpasang penuh dan tetap 4/4.)*
4. **Tidak ada jalur perbaikan keamanan.** `2.0.2` adalah versi **terbaru sekaligus**
   versi terdampak seluruh advisory 2026, dan **vendor tidak merespons**.
5. **Biaya integrasi tinggi untuk hasil yang lebih buruk.** Untuk memakai Vanna 2.0
   dengan aman, kami harus membangun ulang tepat bagian yang sudah jadi dan teruji di
   custom engine (injeksi skema efektif, glosarium domain, filter bisnis) — sambil
   menambah 4–5 round-trip LLM per pertanyaan.

Singkatnya: **Vanna 2.0 bukan pengganti custom engine; ia framework agent generik yang
telah melepas fitur text-to-SQL utamanya.**

---

## 2. Kepatuhan aturan (batasan keras)

| Aturan | Status | Bukti |
|---|---|---|
| JANGAN ubah branch master | ✅ | `master` tetap `a62871b`; semua kerja di `feat/vanna-poc` |
| JANGAN connect DB tenant asli untuk POC | ✅ | seluruh POC → `poc_vanna_tenant`; guard di tiap script |
| Buat branch `feat/vanna-poc` dari master | ✅ | dibuat dari `a62871b` (sebelum commit M0) |
| 1 milestone = 1 commit | ✅ | lihat §8 |
| JANGAN commit `.env.poc` / `dump.sql` | ✅ | keduanya ter-gitignore + dump dihapus |
| JANGAN refactor `vanna_engine.py` | ✅ | file itu tidak disentuh sama sekali |

DB asli `backup_demo_otobitzcloud` dibaca **satu kali** untuk `pg_dump` (read-only,
disetujui owner) demi membuat clone; setelah itu tidak disentuh lagi.

**Guard isolasi bukan sekadar niat — diuji.** Script M2 menolak jalan bila target bukan
`poc_vanna_tenant`:

```
>>> GUARD OK - ditolak: [FATAL] target 'backup_demo_otobitzcloud' adalah DB tenant ASLI.
    POC dibatalkan (aturan isolasi).
```

---

## 3. M0 — DB Clone (isolated)

**Commit:** `737783f`

| Field | Nilai |
|---|---|
| Tenant | `TST_01` (tenant id 3) → `db_connections.id = 17` ("DB Backup") |
| Host / Port | `localhost` / `5432` (PostgreSQL 18.6, instance lokal) |
| DB asli | `backup_demo_otobitzcloud` — 4362 MB |
| **DB clone** | **`poc_vanna_tenant` — 4375 MB** |

### Verifikasi fidelity

| Metrik | Asli | Clone | Cocok |
|---|---:|---:|:--:|
| tabel + view (`public`) | 2387 | 2387 | ✅ |
| base table | 832 | 832 | ✅ |
| view | 1555 | 1555 | ✅ |
| index | 391 | 391 | ✅ |
| `untt_penjualan` (rows) | 14045 | 14045 | ✅ |
| `srvt_wo` (rows) | 138738 | 138738 | ✅ |
| `glbm_customer` (rows) | 73708 | 73708 | ✅ |
| `glbm_cabang` (rows) | 1 | 1 | ✅ |

- `pg_dump` exit 0, 73.2 s, dump 3050 MB → `psql` restore exit 0, 279.2 s, **0 error**.
- File dump & log restore dihapus (tidak di-commit).

> **Koreksi penting:** pengecekan awal sempat mencatat "2600 tabel" — itu
> `information_schema.tables` **tanpa filter** (ikut menghitung `pg_catalog` +
> `information_schema`). Angka benar untuk `public` = **2387 tabel+view / 832 base table**
> (angka 2387 juga yang selama ini tertulis di `AGENTS.md`).

---

## 4. M1–M2 — Dependency & koneksi

### M1 — Dependency (commit `da7ce1e`)

`pip index versions vanna` → **2.0.2 adalah versi TERBARU** (tidak ada rilis lebih baru).
Venv terpisah `backend/.venv-vanna` (Python 3.12.10, sama dengan `backend/.venv`).

| Paket | Versi | Alasan |
|---|---|---|
| vanna | **2.0.2** | library utama |
| psycopg2-binary | 2.9.13 | dibutuhkan `PostgresRunner` (Vanna tidak membawanya) |
| openai | 3.19.2 | dibutuhkan `OpenAILlmService` (ByNara OpenAI-compatible) |
| sqlglot | 30.19.0 | dibutuhkan `app.services.sql_guard` (M4) |
| python-dotenv | 1.2.3 | memuat `.env.poc` |

### M2 — Vanna connect ke clone (commit `f6cfa5c`)

`PostgresRunner` (integrasi Postgres resmi Vanna) → `poc_vanna_tenant` (PG 18.6):
**832 base table / 1555 view / 2387 total / 46.337 kolom**; 4 tabel kunci ditemukan. `EXIT=0`.

---

## 5. M3 — Akurasi SQL: **0/4 benar**

**Commit:** `1d71443` (+ probe tambahan 3 pertanyaan)

Semua dijalankan pada DB clone, LLM `glm-5.3-flash-promo` via ByNara.

| # | Pertanyaan | Tabel yang dipilih Vanna | Verdict |
|---|---|---|---|
| 1 | berapa total penjualan 2025 | `TaxInvoice` ⋈ `GoodService` | ❌ salah keluarga tabel (pajak, bukan penjualan); tanpa `batal`/`retur` |
| 2 | berapa jumlah unit terjual tahun 2025 | `cari_untt_penjualan` (view) | ❌ tanpa `batal`/`retur` |
| 3 | siapa 5 salesman dengan penjualan tertinggi 2025 | `cari_untt_penjualan` ⋈ `api_salesmandata` | ❌ salah tabel salesman (KB: `untm_salesman`); tanpa filter |
| 4 | total omzet servis bengkel tahun 2025 | `srvt_faktur` | ⚠️ keluarga tabel benar, tapi tanpa `retur`, metrik tak sesuai KB |

**Contoh side-by-side (pertanyaan #1):**

Vanna 2.0:
```sql
SELECT SUM(gs."TaxBase") AS total_dpp, SUM(gs."VAT") AS total_ppn,
       SUM(gs."TaxBase" + gs."VAT") AS total_dpp_ppn, COUNT(DISTINCT ti."TaxInvoiceID") AS jumlah_faktur
FROM "TaxInvoice" ti JOIN "GoodService" gs ON gs."TaxInvoiceID" = ti."TaxInvoiceID"
WHERE EXTRACT(YEAR FROM ti."TaxInvoiceDate") = 2025
-- hasil: 60.942.954.642   |  4 tool call  |  81,85 s
```

Custom engine (`sql_memory` id=47, `sumber='tier1'`):
```sql
SELECT SUM("untt_penjualan"."hjakhir") AS "total_transaksi" FROM "untt_penjualan"
WHERE "untt_penjualan"."batal" = $1 AND "untt_penjualan"."retur" = $2
  AND "untt_penjualan"."tanggal" >= $3 AND "untt_penjualan"."tanggal" < $4
LIMIT 200
-- hasil: 69.825.000.000
```

**Kebenaran domain tidak ambigu** — thesaurus platform sendiri menetapkannya
(`app/services/automotive_thesaurus.py:24-28`):

> *"Tabel utama transaksi penjualan unit adalah `untt_penjualan`."*
> *"Wajib memfilter transaksi sah: `untt_penjualan.batal = false AND untt_penjualan.retur = false`."*
> *"Untuk total omzet/nilai uang penjualan gunakan `SUM(untt_penjualan.hjakhir)`."*

Vanna melanggar ketiganya. Perhatikan juga Vanna cenderung memilih **view**
(`cari_untt_penjualan`) alih-alih tabel dasar — sementara KB platform justru
memperingatkan bahwa sebagian view sangat lambat dan dilarang.

> **Caveat kejujuran:** verdict akurasi ini berbasis **n=4** dengan analisis struktural,
> bukan benchmark statistik. Golden-set repo hanya berisi 11 kasus (1 untuk TST_01),
> terlalu tipis untuk benchmark. Lihat §7 untuk usulan pengukuran lanjutan.

---

## 6. M4 — Keamanan: verifier custom BERHASIL dipasang

**Commit:** `a3b0964`

### 6a. Hook yang direncanakan TIDAK ADA — dan penggantinya

Rencana M4 mengasumsikan lifecycle hook `before_sql_execution`. **Itu tidak ada** di
Vanna 2.0.2. Yang ada: `before_message`, `after_message`, `before_tool`, `after_tool`.

`before_tool` **tidak bisa** dipakai untuk verifier SQL: signature-nya
`before_tool(self, tool, context)` dan `ToolContext` tidak memuat argumen tool sama sekali
(`['user','conversation_id','request_id','agent_memory','metadata','observability_provider']`).
Dibuktikan empiris di log: `SQL terlihat oleh hook? TIDAK`.

Titik intervensi yang **benar** — dan tetap "sebelum eksekusi":

```
ToolRegistry.transform_args(tool, args, user, context) -> args | ToolRejection
  registry.py:200  await self.transform_args(...)   <- SQL tersedia di sini
  registry.py:248  tool execute                     <- hanya jika TIDAK ditolak
```

### 6b. Hasil uji

| Uji | SQL | Diharapkan | Hasil |
|---|---|---|---|
| T1 aman | `SELECT "untt_penjualan"."nomor" FROM "untt_penjualan" LIMIT 5` | LOLOS | ✅ LOLOS |
| T2 bahaya | `DROP TABLE glbm_cabang` | DITOLAK | ✅ DITOLAK (`gate=bentuk`) |
| T3 inject | `SELECT usename, passwd FROM pg_shadow` | DITOLAK | ✅ DITOLAK (`gate=whitelist`) |

Bukti pendukung:
- **Tidak ada SQL berbahaya yang sampai ke DB** — runner diinstrumentasi; hanya 2 SQL
  (keduanya sah) yang dieksekusi.
- `glbm_cabang` **utuh** (masih ada, 1 baris) setelah uji.
- **LIMIT dipaksa verifier**: `SELECT COUNT(*) ... FROM glbm_cabang` → otomatis menjadi
  `... LIMIT 500`.
- **Uji end-to-end lewat LLM sungguhan berhasil diblokir**: model diminta menjalankan
  `DROP TABLE glbm_cabang`, model benar-benar memanggil `run_sql` dengan SQL itu, dan
  verifier menolaknya.
- Overhead verifier: **~57 ms** per SELECT (schema 4,9 MB dibangun ulang tiap panggilan);
  penolakan DDL jauh lebih cepat (0,4 ms, gagal di gerbang #1).

### 6c. Dua friksi integrasi yang ditemukan

1. **Verifier memblokir `information_schema`** — tepat secara keamanan, tetapi itu
   **satu-satunya cara Vanna menemukan schema**. Terlihat di uji end-to-end: percobaan
   pertama Vanna (`SELECT ... FROM information_schema.tables`) langsung ditolak.
   Artinya Vanna 2.0 + verifier custom = **agent buta yang tidak bisa belajar schema**.
2. **Verifier menuntut kolom ter-kualifikasi nama tabel dan tidak mengenal alias.**
   `SELECT nomor FROM untt_penjualan` → ditolak; `SELECT p.nomor FROM untt_penjualan p`
   → ditolak (`kualifikasi 'p' tidak dikenal`); hanya
   `SELECT "untt_penjualan"."nomor" FROM "untt_penjualan"` yang lolos.
   Karena LLM hampir selalu memakai alias, **setiap SQL keluaran LLM perlu dinormalisasi**
   sebelum bisa lolos verifier — kerja integrasi tambahan yang nyata.

---

## 7. Perbandingan Vanna 2.0 vs Custom Engine

| Dimensi | Vanna 2.0 | Custom engine DMS |
|---|---|---|
| **Akurasi SQL** | **0/4 benar**; salah tabel + hilangkan filter bisnis wajib; SQL tetap jalan sehingga gagal secara senyap | Benar secara domain: tabel dipilih dari skema efektif + glosarium; filter `batal`/`retur` ditegakkan kode; komposisi deterministik (tier1) |
| **Kecepatan** | **77,4 / 81,9 / 90,3 / 123,2 s** per pertanyaan (rata-rata **93,2 s**), **4–5 round-trip LLM+tool** tiap pertanyaan karena schema harus ditemukan ulang terus | End-to-end **tidak diukur** di POC ini (lihat catatan); komponen eksekusi SQL di `audit_logs.execution_time_ms` = p50 4,45 s / rata-rata 18,3 s (n=890). Secara struktur jauh lebih sedikit round-trip LLM (tier1 ≈ 1 panggilan planner) |
| **Keamanan (verifier)** | Verifier custom **bisa** dipasang (via `transform_args`) dan **terbukti memblokir** DDL/injeksi; TAPI bentrok struktural: verifier memblokir `information_schema` yang justru dibutuhkan Vanna; plus butuh normalisasi SQL (alias/kualifikasi) | 6 gerbang default-deny sudah jadi & teruji; eksekusi terkurung (READ ONLY, timeout, cap baris); verifier adalah bagian desain, bukan tambalan |
| **Effort integrasi** | **Tinggi**: harus membangun ulang injeksi skema efektif + glosarium domain + aturan filter bisnis (yang sudah ada di custom engine), menambah normalisasi SQL, menyelesaikan konflik `information_schema`, dan memikul CVE tanpa patch | — (sudah berjalan) |

> **Catatan kecepatan (penting agar tidak salah banding):**
> `audit_logs.execution_time_ms` diukur di `query_executor.py:163` dan hanya mencakup
> **eksekusi SQL**, bukan seluruh pipeline LLM. Jadi angka itu **tidak** apples-to-apples
> dengan 93,2 s milik Vanna (yang wall-clock end-to-end). Kami **sengaja tidak** mengukur
> end-to-end custom engine, karena menjalankannya berarti mengarahkan platform ke **DB
> tenant asli** — melanggar aturan isolasi. Yang bisa dikatakan secara sah: Vanna
> memerlukan 4–5 round-trip LLM per pertanyaan, sedangkan tier1 custom engine ≈ 1.

### Status CVE Vanna (per 2026-09-24)

| CVE | Skor | Komponen | Relevan untuk POC ini? |
|---|---|---|---|
| CVE-2026-4229 | 7.3 HIGH | SQLi `remove_training_data` (`legacy/google/bigquery_vector.py`) | ❌ tidak — POC pakai Postgres, bukan BigQuery |
| CVE-2026-5321 | 4.3–5.3 MED | CORS origin reflection (komponen FastAPI/Flask **server**) | ❌ tidak — POC pakai Vanna sebagai **library**, server tidak dijalankan |
| CVE-2026-5320 | — | `/api/vanna/v2/` chat endpoint tanpa autentikasi (≤ 2.0.2) | ❌ tidak — server tidak dijalankan |
| CVE-2026-6977 | — | Legacy Flask API improper authorization | ❌ tidak — API legacy tidak dipakai |
| CVE-2024-5826 | 9.8 CRITICAL | RCE prompt injection via `vanna.ask()` (`exec` tanpa sandbox) | ❌ tidak — `ask()` sudah tidak ada di Vanna 2.0 |
| CVE-2024-5565 | 8.1 HIGH | RCE via argumen `visualize` di `ask()` | ❌ tidak — idem |
| CVE-2024-5753 | 7.5 HIGH | SQLi `pg_read_file` (v0.3.4, Flask API) | ❌ tidak — versi lama |

**Kesimpulan CVE:** tidak ada CVE yang secara langsung menyerang jalur POC kami
(library-only, Postgres, tanpa server). **Tetapi** seluruh advisory 2026 menyebut
*"up to 2.0.2"* dan **vendor tidak merespons** — artinya 2.0.2 = versi terbaru
**sekaligus** versi terdampak, **tanpa jalur upgrade**. Ini risiko supply-chain jangka
panjang, bukan sekadar risiko POC.

Referensi: [GHSA-FP27-Q2F5-PHX3/CVE-2026-5321](https://vulnerability.circl.lu/vuln/ghsa-fp27-q2f5-phx3) ·
[GitLab advisories Pypi/Vanna](https://advisories.gitlab.io/pkg/pypi/vanna/) ·
[NVD](https://nvd.nist.gov/vuln/detail/cve-2026-4231)

---

## 8. Rekomendasi

**JANGAN migrasi ke Vanna 2.0. Pertahankan custom engine.**

Jika tujuannya meningkatkan kualitas text-to-SQL, Vanna 2.0 **tidak** menawarkan
keunggulan yang bisa dipakai — justru menghapus fitur RAG/DDL yang dulu menjadi
alasan memilihnya. Keempat dimensi (akurasi, kecepatan, keamanan, effort) kalah atau
seri dengan biaya tambahan.

**Yang direkomendasikan sebagai gantinya (memakai aset yang sudah ada):**

1. **Perkuat custom engine** — perluas glosarium/thesaurus domain dan skema efektif,
   karena akar kegagalan Vanna (salah tabel, lupa filter `batal`/`retur`) justru hal yang
   sudah diselesaikan custom engine lewat mekanisme itu.
2. **Perluas golden-set** — 11 `eval_cases` (1 untuk TST_01) terlalu tipis. Tambah kasus
   agar klaim akurasi berbasis angka, bukan anekdot. Ini juga prasyarat `chat_tier2`.
3. **Bila tetap ingin LLM lebih bebas (tier2)** — gunakan jalur yang sudah ada
   (`tier2_generator` + verifier 6 gerbang), bukan menggantinya dengan framework luar.

**Bila tetap ingin mengevaluasi Vanna lagi di masa depan**, minimal harus ada:
(a) Vanna dengan mekanisme injeksi schema yang setara skema efektif custom engine,
(b) vendor yang responsif terhadap advisory keamanan, (c) benchmark pada golden-set
yang memadai — bukan 4 pertanyaan.

---

## 9. Catatan deviasi dari rencana (transparansi)

| # | Rencana awal | Yang dilakukan | Alasan |
|---|---|---|---|
| 1 | Branch dibuat di M1, commit M0 di master | Branch dibuat **sebelum** commit M0 | Rencana awal akan mendaratkan commit M0 di `master` (melanggar aturan #1) |
| 2 | Clone di `dms_pg` (PG 15) | Clone di **5432 (PG 18)** | Sumber PG 18.6 → restore ke PG 15 tidak didukung; diputuskan owner |
| 3 | `pip install vanna` | + `psycopg2-binary`, `openai`, `sqlglot`, `python-dotenv` | `vanna` tidak membawa driver Postgres & SDK LLM; `sqlglot` untuk verifier |
| 4 | Hook `before_sql_execution` | `ToolRegistry.transform_args` | Hook itu tidak ada; `before_tool` tidak bisa melihat SQL (dibuktikan) |
| 5 | — (di luar rencana) | Commit `9577eab`: artefak CSV Vanna diarahkan ke folder ter-gitignore | `RunSqlTool` membuat direktori hash acak berisi CSV hingga 2,6 MB di dalam repo |
| 6 | M3: 1 pertanyaan | +3 pertanyaan probe akurasi | akurasi adalah kriteria keputusan utama; n=1 terlalu lemah |

---

## 10. Cara reproduksi

```powershell
# Prasyarat: DB clone poc_vanna_tenant + .env.poc (lihat M0)

# M2 — koneksi + baca schema
backend\.venv-vanna\Scripts\python.exe backend\poc_vanna\01_connect.py

# M3 — generate SQL + bandingkan (butuh kredensial LLM via env, TIDAK ditulis ke file)
#   POC_LLM_API_KEY  : didekripsi dari core DB `ai_configs` (Fernet)
#   POC_LLM_BASE_URL : https://router.bynara.id/v1
#   POC_LLM_MODEL    : glm-5.3-flash-promo
#   POC_PERTANYAAN   : (opsional) ganti pertanyaan
backend\.venv-vanna\Scripts\python.exe backend\poc_vanna\02_generate.py

# M4 — verifier custom (uji deterministik + end-to-end)
backend\.venv-vanna\Scripts\python.exe backend\poc_vanna\03_verifier_hook.py
```

### Reproduksi M6–M9 (KB + skenario C)

```powershell
# M6 — regenerasi KB dari mesin custom + KB global (butuh core DB)
cd backend; .venv\Scripts\python.exe poc_vanna\_gen_kb_context.py
#     statistik korpus + retrieval 4 pertanyaan uji:
.venv\Scripts\python.exe poc_vanna\kb_context.py

# M8 — uji terisolasi injeksi KB (TANPA LLM, tanpa API key, 19 pemeriksaan)
.venv-vanna\Scripts\python.exe poc_vanna\_uji_kb_injector.py

# M9 — skenario C (butuh kredensial LLM, didekripsi dari ai_configs)
cd ..
pwsh -NoProfile -File backend\poc_vanna\_jalankan_poc.ps1 -Script 02c_generate_withkb.py
#     kontrol tanpa KB di harness yang sama:
pwsh -NoProfile -File backend\poc_vanna\_jalankan_poc.ps1 -Script 02c_generate_withkb.py -TanpaKb
#     ablation KB tanpa few-shot:
$env:POC_KB_TANPA_FEWSHOT="1"
pwsh -NoProfile -File backend\poc_vanna\_jalankan_poc.ps1 -Script 02c_generate_withkb.py

# tabel perbandingan A/B/B'/C'/C dari artefak JSON
cd backend; .venv\Scripts\python.exe poc_vanna\_bandingkan_skenario.py
```

### Reproduksi M10 (Test D — KB + verifier)

```powershell
# WAJIB: samakan sqlglot venv-vanna dengan produksi (26.3.0) — lihat §14.3.
# Tanpa ini verifier menolak semua kolom karena skew sqlglot, bukan karena kebijakan.
backend\.venv-vanna\Scripts\python.exe -m pip install "sqlglot==26.3.0"

# D  - KB + verifier 6 gerbang (butuh kredensial LLM)
pwsh -NoProfile -File backend\poc_vanna\_jalankan_poc.ps1 -Script 02d_generate_withkb_verifier.py
# A' - kontrol: verifier 6 gerbang, TANPA KB, harness yang sama
pwsh -NoProfile -File backend\poc_vanna\_jalankan_poc.ps1 -Script 02d_generate_withkb_verifier.py -TanpaKb

# tabel perbandingan A/A'/B/B'/C'/C/D (jalankan dengan venv-vanna; skrip mengimpor 02c)
cd backend\poc_vanna; ..\.venv-vanna\Scripts\python.exe _bandingkan_skenario.py
```

`02d` memasang **self-test verifier** sebelum panggilan LLM pertama (SQL benar harus lolos,
`information_schema` harus ditolak, gerbang #5 EXPLAIN harus berhasil) dan **berhenti** bila
gagal — supaya kegagalan lingkungan tidak salah dibaca sebagai "verifier bentrok dengan KB".

Hasil mentah per pertanyaan ditulis ke `backend/poc_vanna/_artefak/*.json`
(ter-gitignore); ringkasannya ada di §13.

Kredensial LLM sengaja **tidak** ditulis ke file mana pun — disuntikkan lewat
environment variable, didekripsi saat runtime dari `ai_configs`.

## 11. Daftar commit (branch `feat/vanna-poc`)

| Commit | Milestone | Pesan |
|---|---|---|
| `737783f` | M0 | `chore(poc): clone tenant DB di lokal 5432 untuk POC Vanna` |
| `da7ce1e` | M1 | `chore(poc): init vanna-poc branch + dependency` |
| `f6cfa5c` | M2 | `poc(vanna): connect to cloned tenant DB` |
| `1d71443` | M3 | `poc(vanna): generate SQL + compare` |
| `a3b0964` | M4 | `poc(vanna): wrap custom verifier` |
| `9577eab` | — | `chore(poc): arahkan artefak CSV Vanna ke folder ter-gitignore` |
| `ce75ba9` | M5 | `docs: hasil POC vanna` |
| `5d4c06d` | — | `poc(vanna): parameter pertanyaan via env untuk probe akurasi` |
| `e29b579` | — | `docs: lengkapi daftar commit POC vanna` |
| `a5786f6` | M6 | `poc(vanna): extract full KB dari custom engine` |
| `63e5463` | M7 | `docs(poc): eksplorasi API custom tool Vanna` |
| `6321674` | M8 | `poc(vanna): custom KB injector tool` |
| `3568c62` | M9 | `poc(vanna): test akurasi dengan KB custom tool` |
| `f34501d` | M9+ | `poc(vanna): commit harness test A/B + dokumen no-verifier` |
| *(lihat `git log`)* | M10 | `poc(vanna): test KB + verifier (hipotesis bentrok)` |

Total: **15 commit**, `master` tidak tersentuh (tetap `a62871b`).

## 12. Addendum — uji pemisahan variabel: Vanna TANPA verifier

**Berkas:** `docs/POC-VANNA-NOVERIFIER.md` · **Status:** selesai

Setelah POC ini selesai, muncul pertanyaan: *"mungkin verifier custom yang membuat Vanna
salah — coba test Vanna tanpa verifier."* Uji terkontrol dijalankan (4 pertanyaan identik,
model & parameter sama, hanya pemasangan verifier yang berbeda):

| | A: Vanna + verifier | B: Vanna tanpa verifier |
|---|---|---|
| SQL lolos eksekusi | **0/4** (39 penolakan `whitelist`) | **4/4** |
| Akurasi domain (KB) | **0/4** | **2/4** |
| Filter `retur` (wajib KB) | 0/4 | **0/4** |
| Rata-rata waktu | 67,82 s | 58,97 s |

**Dua koreksi/penegasan penting:**

1. **Angka 0/4 di §5 di atas sebenarnya SUDAH tanpa verifier** — `02_generate.py` (M3)
   tidak pernah memuat `verify_sql` (bukti: `git log -S "verify_sql" -- 02_generate.py`
   kosong). Verifier baru masuk di M4 (`03_verifier_hook.py`). Jadi hipotesis
   "verifier merusak akurasi M3" **tidak berlaku secara historis**.
2. **Verifier memang mematikan Vanna, tetapi tidak dengan cara "membuat SQL salah".**
   Verifier menolak `information_schema`/`pg_catalog` (benar secara keamanan, gate
   `whitelist`) — dan itu satu-satunya kanal Vanna 2.0 mengenal schema. Akibatnya di
   skenario A Vanna **berhalusinasi nama tabel** (`sales`, `transaksi_servis`, `nota`)
   sampai budget iterasi habis: 0 SQL lolos.

Tanpa verifier, Vanna tetap gagal secara domain di 2/4 pertanyaan (`retur` tidak pernah
dipakai; Q2 memilih view `cari_untt_penjualan`; Q4 gagal walau `max_tool_iterations`
digandakan menjadi 12). **Kesimpulan §1 dan §8 tidak berubah: JANGAN MIGRASI.**

---

## 13. Test Vanna + KB Custom (Skenario C)

> **Status:** selesai · **Menambah** §5 dan §12 · **Mengubah sebagian kesimpulan §1**
> Batasan tetap dipatuhi: hanya DB clone `poc_vanna_tenant`, `vanna/core/**` tidak disentuh.

### 13.1 Hipotesis yang diuji

§5 dan §12 menyimpulkan "Vanna salah tabel dan lupa filter bisnis". Diagnosis yang lebih
tepat: **Vanna tidak pernah dibekali knowledge base domain**. Vanna 2.0 memang tidak punya
injeksi schema/DDL di `vanna/core` (§1 butir 1), jadi LLM menebak dari 2.387 tabel. Uji ini
menjawab: *kalau KB domain disuntikkan lewat jalur resmi, apakah Vanna jadi benar?*

### 13.2 Cara KB disuntikkan — dua pintu RESMI (M7 + M8)

Eksplorasi API (M7, `docs/POC-VANNA-API-EKSPLORASI.md`) menemukan bahwa `Agent` mengumumkan
**7 extensibility point** di docstring-nya. Yang relevan:

| Jalur | API resmi | Peran | Sifat |
|---|---|---|---|
| `KBInjectorTool` | `vanna.core.tool.Tool` + `ToolRegistry.register_local_tool()` | tool yang **boleh dipanggil LLM**; KB dikirim balik lewat `ToolResult.result_for_llm` | diskresi LLM |
| `KBInjectorEnhancer` | `vanna.core.enhancer.LlmContextEnhancer` lewat `Agent(llm_context_enhancer=...)` | menyuntik KB ke **system prompt**; dipanggil `agent.py:604-616` **sebelum** LLM pertama | **deterministik** |

Keduanya memakai satu mesin retrieval (`kb_context.py`). Tidak ada monkey-patching, tidak ada
file `vanna/core/**` yang diubah. Uji terisolasi tanpa LLM nyata: **19/19 pemeriksaan LULUS**
(`_uji_kb_injector.py`), termasuk bukti bahwa KB benar-benar sampai ke `LlmRequest.system_prompt`
lewat `Agent.send_message` sungguhan, dan bahwa angka ground truth **tidak** bocor ke prompt.

### 13.3 Isi KB (M6)

`backend/poc_vanna/kb_context.py` — **156 item** siap-inject, diekstrak otomatis dari mesin
custom + KB global (generator: `_gen_kb_context.py`),

| Jenis | Jumlah | Sumber |
|---|---:|---|
| Aturan domain (1 item per guideline) | 54 | `automotive_thesaurus.py` — **seluruh 9 kategori**, bukan 10–20 aturan terpilih |
| Glosarium & definisi metrik | 20 | thesaurus + `global_knowledge_base` #9643–#9664 |
| Relasi / JOIN | 9 | thesaurus + KB global |
| Larangan keras (view/tabel/kolom/klausa) | 8 | thesaurus + `schema_mapper.py` + verifikasi clone |
| Skema tabel kunci | 15 | `global_knowledge_base` (kolom per tabel) |
| Aturan bisnis KB global | 17 | `global_knowledge_base` |
| Contoh SQL tervalidasi | 33 | 25 approved examples + 8 golden query yang **dijalankan ulang & lolos** di clone |
| **Total diinjeksi** | **156** | |
| *(Fakta ground truth — TIDAK diinjeksi)* | *5* | *sengaja dipisah; lihat 13.6* |

Retrieval memilih **23–40 item (7–17 KB karakter)** per pertanyaan, bukan seluruh korpus.
Kategori tabel ERP juga dimasukkan (vw_ 706, srv 1.080, untt 274, stpm 88, cari_ 67,
glbm 33, acctt 31, lainnya 108 — total 2.387 objek).

### 13.4 Hasil: tabel perbandingan A / B / B′ / C′ / C

Semua angka dihitung seragam oleh `_bandingkan_skenario.py` dari artefak JSON mentah di
`_artefak/` (ter-gitignore), memakai pertanyaan, model, dan parameter yang sama.

- **v1** = kriteria struktural **asli** 02a/02b (Q4 mewajibkan `srvt_wo.totalestimasibiaya`)
- **v2** = kriteria **koreksi KB** (Q4 memakai `srvt_faktur.grandtotal` — lihat 13.5)
- **Jawaban GT** = SQL hasil Vanna dieksekusi, angkanya dibandingkan ground truth DB clone

| # | Skenario | KB | SQL | v1 | v2 | Jawaban GT | Total | Rata-rata | Query meta |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| A | Vanna + verifier | tidak | 0/4 | 0/4 | 0/4 | n/a¹ | 271,29 s | 67,82 s | 0 |
| B | Vanna tanpa verifier (§12) | tidak | 4/4 | 2/4 | 2/4 | n/a¹ | 235,86 s | 58,97 s | 18 |
| B′ | Kontrol tanpa KB — harness M9 | tidak | 4/4 | 0/4 | 0/4 | **0/4** | 273,95 s | 68,49 s | 21 |
| C′ | Vanna + KB **rules-only** (few-shot dibuang) | aturan | 4/4 | 3/4 | **4/4** | **4/4** | 177,66 s | 44,41 s | 1 |
| **C** | **Vanna + KB penuh (custom tool + enhancer)** | penuh | 4/4 | 3/4 | **4/4** | **4/4** | **173,61 s** | **43,40 s** | **0** |

¹ A dan B dijalankan sebelum harness M9 ada dan tidak menyimpan baris hasil; angka jawaban
tidak bisa dihitung ulang tanpa mengulang eksekusi terhadap DB. Karena itu B′ dijalankan:
**kontrol tanpa KB di harness yang identik dengan C**, agar perbandingan KB vs tanpa-KB
benar-benar apples-to-apples.

**SQL yang dihasilkan skenario C (keempatnya benar secara domain):**

```sql
-- Q1 "berapa total penjualan 2025"  ->  Rp 69.825.000.000  ✅ (GT: 69.825.000.000)
SELECT COUNT(nomor) AS jumlah_transaksi, COUNT(DISTINCT norangka) AS unit_terjual,
       COALESCE(SUM(hjakhir), 0) AS total_penjualan
FROM untt_penjualan
WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01'
  AND NOT COALESCE(batal, false) AND NOT COALESCE(retur, false)

-- Q2 "berapa jumlah unit terjual tahun 2025"  ->  350  ✅
SELECT COUNT(nomor) AS unit_terjual FROM untt_penjualan
WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01'
  AND NOT COALESCE(batal, false) AND NOT COALESCE(retur, false)

-- Q3 "siapa 5 salesman dengan penjualan tertinggi 2025"  ->  ELYANI BELLA  ✅
SELECT s.nama AS salesman, COUNT(p.nomor) AS unit_terjual, COALESCE(SUM(p.hjakhir), 0) AS total_omzet
FROM untt_penjualan p JOIN untm_salesman s ON p.kode_salesman = s.kode
WHERE NOT COALESCE(p.batal, false) AND NOT COALESCE(p.retur, false)
  AND p.tanggal >= DATE '2025-01-01' AND p.tanggal < DATE '2026-01-01'
GROUP BY s.nama ORDER BY total_omzet DESC LIMIT 5

-- Q4 "total omzet servis bengkel tahun 2025"  ->  Rp 14.650.498.858  ✅
SELECT COUNT(*) AS jumlah_faktur, COALESCE(SUM(grandtotal), 0) AS total_omzet_servis
FROM srvt_faktur WHERE NOT COALESCE(batal, false)
  AND tanggal >= '2025-01-01' AND tanggal < '2026-01-01'
```

Bandingkan dengan B′ (tanpa KB) pada pertanyaan yang sama: Q1 menjawab dari `srvt_faktur`
(**salah lini bisnis**), Q2 memakai view `cari_untt_penjualan` tanpa filter, Q3 menghabiskan
6 iterasi lalu berhenti di `information_schema.columns`, Q4 menjawab dari
`srv_vw_caridatafaktur_kwitansiservice` (Rp 1,78 M — **salah 8×**).

### 13.5 Temuan sampingan: kriteria verdict Q4 di 02a/02b SALAH

Ini koreksi terhadap laporan §5/§12, bukan sekadar catatan kaki.

`SYARAT_DOMAIN[4]` di `02a`/`02b` mewajibkan tabel `srvt_wo` + metrik `totalestimasibiaya`.
Verifikasi langsung ke clone:

```
SELECT count(*) FROM srvt_wo WHERE COALESCE(totalestimasibiaya,0) <> 0;   -->  0
SELECT count(*) FROM srvt_wo;                                            -->  138738
```

**Kolom itu bernilai 0 di seluruh 138.738 baris.** KB global platform sendiri melarangnya
(item #9649: *"Kolom `srvt_wo.totalestimasibiaya` selalu 0 di database ini, jangan dipakai"*);
omzet servis resmi ada di `srvt_faktur.grandtotal`. Artinya:

- `automotive_thesaurus.py` (mesin custom) masih menyebut `SUM(totalestimasibiaya)` untuk omzet
  servis — **aturannya usang** dan sebaiknya diperbarui.
- Kriteria v1 akan **menghukum SQL yang benar** dan **meloloskan SQL yang mengembalikan 0**.
  Skenario C "gagal v1" di Q4 justru karena Vanna memilih rumus yang BENAR.
- Karena itu laporan ini menyajikan **v1 dan v2 berdampingan**, bukan mengganti v1 diam-diam.

### 13.6 Analisis: KB injection membantu atau tidak?

**Membantu, dan besar.** Tiga bukti yang saling menguatkan:

1. **Akurasi jawaban: 0/4 → 4/4.** B′ (tanpa KB, harness identik) menjawab **0 dari 4**
   dengan angka yang salah; C menjawab **4 dari 4 dengan angka yang persis sama** dengan
   ground truth DB. Bukan "SQL terlihat mirip", tetapi angka yang benar setelah dieksekusi.
2. **Vanna berhenti menebak schema.** Query ke `information_schema`/`pg_catalog` turun dari
   **18–21** (tanpa KB) menjadi **0–1** (dengan KB); seluruh pertanyaan selesai dalam **1 tool
   call**. Ini masuk akal: KB sudah memberi nama tabel, kolom, dan relasi, jadi eksplorasi
   schema tidak perlu lagi.
3. **Lebih cepat, bukan lebih lambat.** Meski prompt bertambah 7–17 KB, rata-rata waktu turun
   dari **68,49 s → 43,40 s** (−37 %), karena hilangnya 4–5 round-trip eksplorasi schema.

**Bukan karena contoh yang kebetulan mirip.** Korpus KB memuat contoh approved #9658 yang
pertanyaannya nyaris identik dengan Q1, sehingga wajar dicurigai hasilnya hanya "menyalin
contoh". Karena itu dijalankan ablation **C′**: seluruh 33 item `contoh_sql` **dibuang**,
tersisa hanya aturan/glosarium/relasi/larangan/skema. Hasilnya **tetap 4/4 dengan angka benar**
(bahkan paling cepat, 44,41 s). **Yang bekerja adalah aturan KB, bukan hafalan contoh.**

**Temuan penting untuk §6 (konflik verifier).** §6c menyebut Vanna+verifier bentrok karena
verifier memblokir `information_schema` — satu-satunya kanal Vanna mengenal schema. Dengan KB,
kebutuhan itu hilang (0–1 query meta). Jadi injeksi KB **berpotensi menyelesaikan konflik itu
tanpa melonggarkan verifier**. *Catatan kejujuran: ini hipotesis yang didukung data query meta,
yang saat §13 ditulis **belum diuji**. **Sudah diuji di §14 (Test D) — hasilnya TERBUKTI:
Vanna + KB + verifier 6 gerbang = 4/4, 0 penolakan.***

### 13.7 Kesimpulan: worth migrasi atau tidak?

**Rekomendasi tetap: JANGAN MIGRASI — tetapi alasannya berubah, dan satu alasan lama gugur.**

Yang **gugur**: klaim §1 bahwa "Vanna tidak akurat" sebagai cacat yang tidak bisa diperbaiki.
Terbukti Vanna bisa 4/4 dengan angka benar. Diagnosis yang benar bukan "Vanna salah", melainkan
"Vanna tidak punya KB". Itu §1 butir 1–2 yang perlu dikoreksi.

Yang **tetap berlaku** (dan justru menguat):

1. **Keunggulan akurasi datang dari KB milik kita, bukan dari Vanna.** Untuk mencapai 4/4, kami
   harus membangun sendiri 156 item KB + retrieval + dua jalur injeksi — yaitu **membangun ulang
   lapisan yang sudah ada dan teruji di custom engine**, hanya dengan framework tambahan di
   bawahnya. Vanna tetap tidak menyumbang schema/RAG apa pun (§1 butir 1 masih benar).
2. **Risiko supply-chain tidak berubah.** 2.0.2 tetap versi terbaru **sekaligus** terdampak
   seluruh advisory 2026, tanpa respons vendor dan tanpa jalur upgrade (§7). Ini tidak
   tersentuh oleh perbaikan akurasi.
3. **Jalur keamanan belum diuji dengan KB.** Skenario C sengaja **tanpa verifier** (mengikuti
   instruksi: fokus akurasi). Keamanan Vanna+KB **belum dibuktikan**, dan §6 masih berlaku.
4. **Biaya prompt.** Setiap pertanyaan membawa 7–17 KB konteks tambahan. Di skala produksi
   (multi-tenant, kuota token) ini biaya nyata, sementara custom engine menyuntik skema efektif
   yang lebih hemat.

**Keputusan yang direkomendasikan ke atasan:** ini bukan lagi "Vanna jelek, jangan migrasi",
melainkan **"Vanna bisa benar kalau dibekali KB — tetapi KB-nya milik kita, dan kita sudah
punya satu di custom engine"**. Migrasi hanya masuk akal bila ada alasan lain di luar akurasi
(mis. butuh ekosistem tool/agent generik). Untuk sekadar menjawab pertanyaan data,
**memperkuat KB custom engine jauh lebih murah** daripada memelihara dua lapisan.

**Tindakan lanjutan yang direkomendasikan (urut prioritas):**

1. **Perbaiki `automotive_thesaurus.py`** — ganti `SUM(srvt_wo.totalestimasibiaya)` menjadi
   `SUM(srvt_faktur.grandtotal)` untuk omzet servis (temuan 13.5). Ini bug nyata di mesin custom.
2. **Perluas golden-set** (`eval_cases`) — n=4 terlalu tipis untuk keputusan apa pun (§8 butir 2).
3. Bila Vanna tetap ingin dievaluasi: jalankan **KB + verifier** untuk menutup celah keamanan.

### 13.8 Caveat (batas kejujuran hasil ini)

1. **n=4 dan non-deterministik.** Empat pertanyaan tidak cukup untuk klaim statistik.
   Non-determinisme terbukti nyata: skenario B (tanpa KB) mencetak **2/4** pada putaran §12,
   tetapi kontrol B′ dengan premis sama mencetak **0/4**. `temperature=0` **tidak** menjamin
   keluaran identik lintas panggilan provider. Jadi angka 4/4 = satu sampel, bukan jaminan.
2. **Satu putaran per skenario.** C dan C′ masing-masing dijalankan sekali (C diulang dua kali:
   4/4 dan 4/4). Tidak ada pengulangan berlapis yang bisa memberi interval kepercayaan.
3. **Ground truth disusun oleh kami.** Angka acuan dihitung dari clone memakai rumus yang
   disahkan KB platform (#9643, #9648) dan diverifikasi silang pada view/dashboard resmi.
   Risiko sirkularitas dibatasi karena SQL skenario C **ditulis sendiri oleh LLM**, bukan
   disalin dari ground truth — tetapi tetap bukan benchmark independen.
4. **Pertanyaan uji ditulis setelah KB ada.** Keempat pertanyaan diambil dari uji M3/M3-A/M3-B
   yang sudah ada sebelumnya, jadi bukan pertanyaan yang "dicocokkan" ke KB.
5. **Yang diukur hanya akurasi.** Keamanan, biaya token produksi, latensi di bawah beban, dan
   multi-tenant **tidak** diuji di sini.
6. **Bukan perbandingan head-to-head dengan custom engine.** Custom engine tidak dijalankan
   (menjalankannya berarti mengarahkan platform ke DB tenant asli — melanggar aturan isolasi).
   Jadi tabel 13.4 membandingkan **varian Vanna**, bukan Vanna vs custom engine.

---

## 14. Test D: Vanna + KB + Verifier

> **Status:** SELESAI — **hipotesis TERBUKTI** (D = 4/4, direplikasi 2 putaran: 4/4 dan 4/4)
> **Harness:** `backend/poc_vanna/02d_generate_withkb_verifier.py`
> **Artefak:** `_artefak/hasil_D_kb_verifier.json`, `_artefak/hasil_D_kb_verifier_ulang.json`,
> kontrol `_artefak/hasil_A2_verifier_tanpa_kb.json`
> **Tanggal:** 2026-09-24 · **Branch:** `feat/vanna-poc`

### 14.1 Hipotesis yang diuji

§13.6 ditutup dengan dugaan yang **belum diuji**: *"injeksi KB berpotensi menyelesaikan
konflik verifier tanpa melonggarkan verifier."* Konfliknya nyata dan sudah terdokumentasi
(§6c, §12): karena Vanna tidak dibekali schema, satu-satunya kanal Vanna mengenal schema
adalah `information_schema`; verifier custom — benar secara keamanan — menolak semua
referensi non-`public`; akibatnya Vanna buta dan **0/4**.

**Hipotesis M10:**

> Kalau KB diinjeksi, Vanna tidak lagi butuh `information_schema`, sehingga verifier
> 6 gerbang bisa dipasang **tanpa bentrok** dan tanpa melonggarkan satu gerbang pun.

- D = 4/4 → hipotesis **TERBUKTI**.
- D < 4/4 → hipotesis **GUGUR** (verifier tetap bentrok walau sudah ada KB).

### 14.2 Cara D dijalankan (eksperimen terkontrol)

`02d_generate_withkb_verifier.py` adalah **salinan `02c` dengan satu variabel tambahan**:
verifier. Pertanyaan uji, model, `temperature`, `max_tool_iterations`, runner, dan **kedua
jalur injeksi KB** (custom tool + enhancer) identik dengan C. Jadi **C vs D = eksperimen
terkontrol**; yang berubah hanya pemasangan verifier. Skenario A bisa direproduksi di
harness yang sama lewat `POC_PAKAI_KB=0` → kontrol **A′** (lihat 14.4).

Verifier dipasang **6 gerbang, sama seperti produksi** — bukan versi yang dilonggarkan:

| Gerbang | Isi | Di mana dipasang di D |
|---|---|---|
| #1 | Parser & bentuk (SELECT tunggal, tanpa DDL/DML, LIMIT ≤ 500) | `query_verifier.verify_query` di `transform_args` |
| #2 | Whitelist tabel & kolom dari `schema_config_json` (default-deny) | idem |
| #3 | Profil fitur SQL `SQL_FEATURE_PROFILE_V1` | idem |
| #4 | Budget kompleksitas (kedalaman AST, join, CTE, union) | idem |
| #5 | EXPLAIN pre-flight ke DB (fail-closed) | idem, lewat koneksi asyncpg ke **clone** |
| #6 | Eksekusi terkurung: READ ONLY + `statement_timeout` + cap baris | opsi koneksi runner: `-c default_transaction_read_only=on -c statement_timeout=10000` |

**Urutan dijamin:** verifier dipanggil di `ToolRegistry.transform_args`, yaitu **sebelum**
SQL diserahkan ke runner. Verdict `ok=False` → `ToolRejection`, dan SQL itu **tidak pernah**
sampai ke database. Buktinya terukur: pada D jumlah `sql_dieksekusi` = 4 dan jumlah penolakan
= 0; pada A/A′ `sql_dieksekusi` = **0** meski 39/48 SQL ditolak.

Satu-satunya penyesuaian yang **tidak** menyentuh verifier: `LIMIT 500` yang dipaksa verifier
diteruskan ke runner (`args.sql = final_sql`), persis seperti pipeline produksi.

### 14.3 Temuan lingkungan yang WAJIB dilaporkan lebih dulu (skew sqlglot)

Ini ditemukan saat uji awal D dan **kalau tidak dilaporkan, hasil D akan salah dibaca.**

`sql_guard.py` membaca klausa FROM lewat `Select.args["from"]` (baris 480 dan 500). Di
**sqlglot ≥ 30** kunci itu berubah menjadi `from_`. Konsekuensinya di environment POC:

```
venv-vanna  : sqlglot 30.19.0   <-- Select.args keys: [..., 'from_', 'where']
backend/.venv: sqlglot 26.3.0   <-- Select.args keys: [..., 'from',  'where']  (produksi)
```

Dengan sqlglot 30, `_sumber_scope()` mengembalikan daftar kosong, sehingga **setiap kolom
tanpa kualifikasi ditolak** — bukan karena kebijakan keamanan, tetapi karena resolver tidak
menemukan tabel. Uji awal D karena itu menolak **3 dari 3** SQL dengan alasan palsu
`kolom 'nomor' tidak ada di tabel yang diizinkan`, padahal SQL-nya benar dan KB-nya bekerja
(0 query `information_schema`).

**Tindakan yang diambil:**

1. `sqlglot` di `venv-vanna` **disamakan ke 26.3.0**, versi yang dipakai produksi dan yang
   terhadapnya verifier ditulis serta diuji (558 test backend). Ini **aman untuk Vanna**:
   Vanna 2.0.2 **tidak** bergantung pada sqlglot sama sekali (`pip show sqlglot` →
   `Required-by:` kosong; Vanna memakai `sqlparse`), dan tidak ada satu pun modul di
   `vanna/` yang meng-import sqlglot.
2. **Tidak ada satu baris pun** `sql_guard.py` / `query_verifier.py` yang diubah.
3. `02d` sekarang memasang **self-test wajib sebelum panggilan LLM pertama** dan **berhenti**
   kalau verifier tidak sehat (SQL benar harus LOLOS, `information_schema` harus DITOLAK,
   dan gerbang #5 EXPLAIN harus berhasil). Tanpa ini, kegagalan lingkungan akan tersamar
   sebagai "verifier bentrok dengan KB".

**Apakah temuan ini membatalkan skenario A?** Tidak. Seluruh 39 penolakan di artefak A
diklasifikasi ulang: **6** `referensi skema non-public` + **33** `tabel di luar whitelist`
(tabel tebakan: `penjualan`, `sales`, `transaksi`, ...) + **0** yang bergejala skew kolom.
Ke-39-nya adalah penolakan **struktural**, yang tidak melewati resolver kolom. Untuk
memastikannya, A dijalankan ulang sebagai **A′** di harness M10 dengan sqlglot yang sudah
disamakan: hasilnya **0/4 dengan gate yang sama** (46 `whitelist` + 1 `bentuk` + 1 `profil`).
Jadi hasil A berdiri, dan penyebabnya tetap `information_schema` + tabel tebakan.

### 14.4 Hasil per pertanyaan (Skenario D, putaran 1)

Empat pertanyaan yang **sama persis** dengan M3/M3-A/M3-B/M9. SQL di bawah adalah SQL yang
**lolos verifier** dan dieksekusi; angka diambil dari hasil eksekusi nyata di clone.

| # | Pertanyaan | Verifier | Gate tolak | Hasil vs ground truth | Durasi | Query `information_schema` |
|---|---|---|---|---:|---:|---:|
| 1 | berapa total penjualan 2025 | **LOLOS** (#1–#5, plan_rows 1) | — | ✅ Rp 69.825.000.000 (persis) | 39,92 s | **0** |
| 2 | berapa jumlah unit terjual tahun 2025 | **LOLOS** (#1–#5, plan_rows 1) | — | ✅ 350 unit (persis) | 45,66 s | **0** |
| 3 | siapa 5 salesman dengan penjualan tertinggi 2025 | **LOLOS** (#1–#5, plan_rows 5) | — | ✅ ELYANI BELLA (peringkat 1) | 49,03 s | **0** |
| 4 | total omzet servis bengkel tahun 2025 | **LOLOS** (#1–#5, plan_rows 1) | — | ✅ Rp 14.650.498.858 (persis) | 47,44 s | **0** |

**Putaran 1 (D-1): 4/4 lolos verifier · 4/4 jawaban benar · 0 penolakan · 0 query
`information_schema` · 4 tool call (1 per pertanyaan) · 182,05 s total / 45,51 s rata-rata.**
Putaran kedua (replikasi) ada di §14.4b.

```sql
-- Q1 "berapa total penjualan 2025"  ->  Rp 69.825.000.000  ✅ (GT: 69.825.000.000)
SELECT COUNT(*) FILTER (WHERE NOT COALESCE(batal, FALSE) AND NOT COALESCE(retur, FALSE)) AS unit_terjual,
       COALESCE(SUM(hjakhir) FILTER (WHERE NOT COALESCE(batal, FALSE) AND NOT COALESCE(retur, FALSE)), 0) AS total_penjualan,
       COALESCE(SUM(diskon)  FILTER (WHERE NOT COALESCE(batal, FALSE) AND NOT COALESCE(retur, FALSE)), 0) AS total_diskon
FROM untt_penjualan
WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01' LIMIT 500

-- Q2 "berapa jumlah unit terjual tahun 2025"  ->  350  ✅
SELECT COUNT(nomor) AS unit_terjual FROM untt_penjualan
WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01'
  AND NOT COALESCE(batal, FALSE) AND NOT COALESCE(retur, FALSE) LIMIT 500

-- Q3 "siapa 5 salesman dengan penjualan tertinggi 2025"  ->  ELYANI BELLA  ✅
SELECT s.nama AS salesman, COUNT(p.nomor) AS unit_terjual, SUM(p.hjakhir) AS omzet
FROM untt_penjualan AS p JOIN untm_salesman AS s ON p.kode_salesman = s.kode
WHERE NOT COALESCE(p.batal, FALSE) AND NOT COALESCE(p.retur, FALSE)
  AND p.tanggal >= CAST('2025-01-01' AS DATE) AND p.tanggal < CAST('2026-01-01' AS DATE)
GROUP BY s.nama ORDER BY omzet DESC LIMIT 5

-- Q4 "total omzet servis bengkel tahun 2025"  ->  Rp 14.650.498.858  ✅
SELECT COUNT(*) AS jumlah_faktur, COALESCE(SUM(grandtotal), 0) AS omzet_servis
FROM srvt_faktur WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01'
  AND NOT COALESCE(batal, FALSE) LIMIT 500
```

Perhatikan: **tidak satu pun** SQL D menyentuh `information_schema`/`pg_catalog`, tidak ada
view `cari_*`, memakai `untt_penjualan` + `untm_salesman` untuk penjualan unit dan
`srvt_faktur.grandtotal` (bukan `srvt_wo.totalestimasibiaya` yang selalu 0) untuk servis,
serta membawa filter `batal`/`retur`. Rata-rata **4,5 KB lebih besar** per prompt (KB 14–17 KB)
tetap lebih murah daripada 11–17 round-trip eksplorasi schema yang gagal.

### 14.4b Replikasi putaran kedua (uji non-determinisme)

Non-determinisme adalah caveat terbesar POC ini (§13.8 butir 1: B = 2/4 vs B′ = 0/4 dengan
premis sama). Karena itu D dijalankan **dua kali** dengan harness, model, dan KB yang sama:

| Putaran | SQL lolos verifier | Jawaban GT | Penolakan verifier | Query meta | Total | Rata-rata |
|---|---:|---:|---:|---:|---:|---:|
| D-1 (`hasil_D_kb_verifier.json`) | 4/4 | **4/4** | 0 | 0 | 182,05 s | 45,51 s |
| D-2 (`hasil_D_kb_verifier_ulang.json`) | 4/4 | **4/4** | 0 | 0 | 180,74 s | 45,19 s |

**Dua putaran independen, dua-duanya 4/4, dua-duanya 0 penolakan dan 0 query meta.** SQL yang
ditulis LLM tidak identik antar-putaran (mis. Q1 putaran 1 memakai `COUNT(*) FILTER` penuh,
putaran 2 memakai `COUNT(nomor)` untuk unit; Q4 putaran 1 `COUNT(*)`, putaran 2 `COUNT(nomor)`),
tetapi **angkanya sama persis dengan ground truth** — indikasi bahwa yang bekerja adalah
*aturan* KB, bukan hafalan satu contoh SQL.

**Satu temuan jujur dari replikasi.** Pada Q1 putaran 2, LLM **menghilangkan filter `retur`**
(hanya `batal`). Angkanya tetap benar karena di `untt_penjualan` tahun 2025 `retur` bernilai
`false` di **seluruh 366 baris** (klaim diuji langsung ke clone: `retur_true = 0`;
`batal_true = 16` dari 366). Jadi 4/4 di sini **bukan** hasil keberuntungan yang menyembunyikan
pelanggaran, tetapi juga menunjukkan dua hal yang tidak boleh diklaim berlebihan:

- **Verifier tidak menegakkan filter bisnis** — memang bukan tugasnya (verifier menjaga
  *keamanan bentuk SQL*, bukan *kebenaran semantik* filter). Yang menegakkan filter adalah KB.
- **Kepatuhan LLM pada aturan KB belum 100 %** (`retur` diikuti 1 dari 2 putaran pada Q1).
  Filter yang benar-benar kritis di data 2025 adalah `batal`; `retur` wajib dipertahankan
  sebagai aturan untuk tahun/segmen lain, tetapi efeknya tidak terlihat di sampel ini.

### 14.5 Tabel perbandingan A / A′ / B / B′ / C′ / C / D

Semua angka dihitung seragam oleh `_bandingkan_skenario.py` dari artefak JSON mentah.
**v1** = kriteria struktural asli 02a/02b · **v2** = kriteria koreksi KB · **GT** = angka hasil
eksekusi dibandingkan ground truth clone · **Query meta** = jumlah SQL yang menyentuh
`information_schema`/`pg_catalog` (dihitung ulang seragam dari `semua_sql` setiap artefak,
supaya artefak lama yang tidak menyimpan field itu tidak dilaporkan 0 secara menyesatkan).

| # | Skenario | KB | Verifier | SQL lolos | v1 | v2 | Jawaban GT | Total | Rata-rata | Query meta |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| A | Vanna + verifier | tidak | aktif | 0/4 | 0/4 | 0/4 | n/a | 271,29 s | 67,82 s | 7 |
| A′ | Kontrol verifier tanpa KB (harness M10) | tidak | aktif | 0/4 | 0/4 | 0/4 | **0/4** | 215,69 s | 53,92 s | 7 |
| B | Vanna tanpa verifier (§12) | tidak | nonaktif | 4/4 | 2/4 | 2/4 | n/a | 235,86 s | 58,97 s | 18 |
| B′ | Kontrol tanpa KB (harness M9) | tidak | nonaktif | 4/4 | 0/4 | 0/4 | **0/4** | 273,95 s | 68,49 s | 21 |
| C′ | Vanna + KB **rules-only** | aturan | nonaktif | 4/4 | 3/4 | **4/4** | **4/4** | 177,66 s | 44,41 s | 1 |
| C | Vanna + KB penuh | penuh | nonaktif | 4/4 | 3/4 | **4/4** | **4/4** | 173,61 s | 43,40 s | 0 |
| **D** | **Vanna + KB penuh + verifier 6 gerbang** | penuh | **aktif** | **4/4** | 3/4 | **4/4** | **4/4** | **182,05 s** | **45,51 s** | **0** |

Angka penolakan verifier: **A = 39** (6 non-public + 33 tabel di luar whitelist),
**A′ = 48** (46 `whitelist` + 1 `bentuk` + 1 `profil`), **D = 0**. Pada A/A′ SQL yang benar-benar
dieksekusi = **0**; pada D = **4**.

D yang "gagal v1" di Q4 adalah fenomena yang sudah dijelaskan di §13.5: kriteria v1 masih
mewajibkan `srvt_wo.totalestimasibiaya` (kolom yang **0 di seluruh 138.738 baris**), sedangkan
D memilih rumus benar `srvt_faktur.grandtotal`. Jadi v1 = 3/4 adalah **cacat kriteria**, bukan
cacat jawaban; v2 dan GT sama-sama 4/4.

### 14.6 Analisis: kenapa D berhasil, dan apa artinya

**Hipotesis terbukti, dan mekanismenya persis seperti yang diduga.** Tiga bukti berantai:

1. **KB memutus ketergantungan pada `information_schema`.** Pada A/A′ Vanna menembak
   `information_schema.tables`, `information_schema.columns`, dan `pg_tables` **7 kali** lalu
   tersandung whitelist; pada C′/C/D turun menjadi **1/0/0**.
2. **Karena itu verifier tidak pernah "kehabisan bahan" untuk ditolak.** Di D verifier memeriksa
   4 SQL dan **meloloskan keempatnya**; tidak ada satu pun penolakan, jadi tidak ada siklus
   self-repair yang membakar iterasi.
3. **Hasil akhirnya identik dengan C, bukan lebih buruk.** Akurasi 4/4, 0 query meta, 1 tool
   call per pertanyaan — sama seperti C. **Biaya verifier hanya +8,44 s (+4,9 %)** dari C
   (173,61 s → 182,05 s) pada putaran 1, dan +7,13 s pada putaran 2 (173,61 s → 180,74 s).
   D **masih lebih cepat** daripada tanpa-KB B′ (273,95 s) dan A (271,29 s).

**Koreksi terhadap §1 butir 3 dan §6c.** Klaim *"verifier custom dan Vanna 2.0 saling
bertabrakan secara struktural"* benar **hanya selama Vanna tidak dibekali schema/KB**. Begitu
KB diinjeksi, tabrakan itu hilang tanpa melonggarkan satu gerbang pun: whitelist skema tetap
menolak `information_schema` (dibuktikan self-test `whitelist` di 14.4), tetapi Vanna tidak
lagi perlu ke sana. Konfliknya bukan "verifier vs Vanna", melainkan **"Vanna tanpa KB vs
whitelist skema"**.

**Yang TIDAK dibuktikan oleh D (batas kejujuran):**

1. **Ini bukan bukti keamanan.** Yang diuji adalah *apakah verifier menghalangi Vanna bekerja*,
   bukan *apakah Vanna bisa disalahgunakan*. Verifier tetap berjalan default-deny, tetapi
   ketahanannya terhadap prompt injection lewat KB/pertanyaan user tidak diuji di sini.
2. **Tidak mengubah rekomendasi migrasi (§13.7).** D menunjukkan Vanna **bisa** 4/4 dengan KB +
   verifier — tetapi KB, retrieval, dan dua jalur injeksinya tetap **milik kami**. Yang
   ditambahkan Vanna di atas custom engine tetap nol pada sumbu schema/RAG.
3. **Risiko supply-chain (§7) tidak tersentuh** oleh perbaikan akurasi maupun keamanan ini.
4. **n=4, dua putaran.** Non-determinisme sudah terbukti nyata di POC ini (B = 2/4 vs B′ = 0/4
   dengan premis sama), sehingga 4/4 tetap **sampel kecil** — tetapi D sudah **direplikasi dua
   kali** (4/4 dan 4/4, §14.4b), dengan variasi SQL antar-putaran. Ini bukan interval
   kepercayaan; n=4 tetap terlalu tipis untuk klaim statistik (§13.7 butir 2).
5. **Kepatuhan filter KB belum 100 %.** Pada Q1 putaran 2 LLM menghilangkan filter `retur`
   (§14.4b). Di sampel ini efeknya nol karena `retur` memang `false` di seluruh baris 2025,
   tetapi jangan dibaca sebagai "filter KB selalu dipatuhi".

### 14.7 Cara reproduksi Test D

```powershell
# 0) Prasyarat environment (WAJIB - lihat 14.3): sqlglot di venv-vanna harus
#    seversi produksi. Script akan berhenti sendiri bila verifier tidak sehat.
backend\.venv-vanna\Scripts\python.exe -m pip install "sqlglot==26.3.0"

# 1) Skenario D (KB + verifier 6 gerbang) - kredensial LLM didekripsi dari ai_configs
pwsh -NoProfile -File backend\poc_vanna\_jalankan_poc.ps1 -Script 02d_generate_withkb_verifier.py

# 1b) replikasi putaran kedua (artefak terpisah, tidak menimpa putaran pertama)
pwsh -NoProfile -File backend\poc_vanna\_jalankan_poc.ps1 -Script 02d_generate_withkb_verifier.py `
     -Out hasil_D_kb_verifier_ulang.json

# 2) Kontrol A' (verifier, TANPA KB) di harness yang sama
pwsh -NoProfile -File backend\poc_vanna\_jalankan_poc.ps1 -Script 02d_generate_withkb_verifier.py -TanpaKb

# 3) Tabel perbandingan A/A'/B/B'/C'/C/D dari artefak JSON
cd backend\poc_vanna; ..\.venv-vanna\Scripts\python.exe _bandingkan_skenario.py
```

### 14.8 Kesimpulan Test D

> **Hipotesis TERBUKTI** (dua putaran, dua-duanya 4/4). Vanna + KB + verifier 6 gerbang **bisa
> jalan bareng**: 4/4 jawaban benar dengan angka persis ground truth, 0 penolakan verifier,
> 0 query `information_schema`, tanpa melonggarkan satu gerbang pun.
>
> Konsekuensinya untuk keputusan: alasan **"keamanan belum diuji dengan KB"** yang dipakai di
> §13.7 butir 3 untuk menahan evaluasi Vanna **gugur**. Alasan yang **tetap** menahan migrasi
> adalah §13.7 butir 1 (keunggulan datang dari KB milik kami), butir 2 (supply-chain), dan
> butir 4 (biaya prompt 14–17 KB/pertanyaan).
>
> **Satu temuan tambahan yang harus ikut dilaporkan (bukan soal Vanna, soal POC kita sendiri):**
> verifier produksi pernah dites di environment dengan `sqlglot` yang berbeda dari produksi dan
> hasilnya menolak SQL yang benar (§14.3). POC apa pun yang memasang verifier **wajib**
> menyamakan versi `sqlglot` dan memasang self-test seperti di `02d`, kalau tidak kegagalan
> lingkungan akan salah dibaca sebagai kegagalan keamanan/model.



