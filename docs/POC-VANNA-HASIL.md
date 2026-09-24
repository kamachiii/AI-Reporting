# POC Vanna 2.0 — Hasil

> **Status:** SELESAI (M0–M5)
> **Branch:** `feat/vanna-poc` (dari `master` @ `a62871b`)
> **Tanggal:** 2026-09-24
> **Tujuan:** menilai kelayakan Vanna 2.0 sebagai pengganti/pendamping *custom engine*
> DMS AI Platform — diuji **hanya** terhadap DB clone terisolasi.

---

## 1. Ringkasan eksekutif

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

Total: **8 commit**, `master` tidak tersentuh (tetap `a62871b`).
