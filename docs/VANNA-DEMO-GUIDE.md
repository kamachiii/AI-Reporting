# Panduan Demo Vanna POC — "2 Versi"

> **Status:** demo-ready & terverifikasi (4/4 pertanyaan, verifier 6 gerbang aktif)
> **Branch:** `feat/vanna-poc` @ `aeafa0f` + commit demo
> **Tanggal verifikasi:** 2026-09-24
> **Entry point:** `backend/poc_vanna/run_demo.py` (FastAPI, port **9000**)
> **Bukan bagian dari custom engine.** File ini hanya menyentuh `backend/poc_vanna/` dan
> tidak mengubah `app/`, KB, maupun branch `master`.

---

## 1. Apa yang didemokan

Dua "versi" yang bisa dijalankan **berdampingan** dan dibandingkan langsung:

| | **Versi A — Custom Engine** | **Versi B — Vanna POC** |
|---|---|---|
| Branch | `master` | `feat/vanna-poc` |
| Entry point | `backend/app/main.py` | `backend/poc_vanna/run_demo.py` |
| Port | `8000` | `9000` |
| Arsitektur | 2 tier (planner JSON → composer deterministik; tier2 bebas SQL) | Vanna 2.0 `Agent` menulis SQL bebas, lalu diverifikasi |
| KB | KB platform (thesaurus + global KB, dari core DB) | korpus statis 156 item (`kb_context.py`, hasil M6) |
| Keamanan | verifier 6 gerbang + executor terkurung + SQL Memory + rate limit | verifier 6 gerbang (dipakai ulang dari `app.services`) + runner read-only |
| Auth | JWT + role guard + `allowed_branches` | basic auth tunggal dari env |
| Audit | tabel audit di core DB | file JSONL (sengaja, di luar lingkup demo) |
| DB target | DB tenant nyata (`backup_demo_otobitzcloud`) | **clone terisolasi** `poc_vanna_tenant` |
| UI | React (browser) | JSON API (curl/PowerShell) |

**Catatan penting soal keadilan perbandingan.** Kedua versi **tidak** membaca database yang
sama: custom engine membaca DB tenant asli, demo Vanna membaca clone `poc_vanna_tenant`
(4375 MB, hasil `pg_dump`/restore, fidelity diverifikasi di
[`POC-VANNA-HASIL.md`](./POC-VANNA-HASIL.md) §3). Angka 2025 seharusnya identik karena
clone-nya setia, tetapi ini tetap **bukan** head-to-head pada DB yang sama — dan Vanna
memang **tidak boleh** diarahkan ke DB tenant asli (`docs/POC-VANNA-HASIL.md` §2).

---

## 2. Arsitektur demo (ringkas)

```
client (curl / PowerShell)
   │  POST /chat  + Basic auth
   ▼
run_demo.py  (FastAPI, 127.0.0.1:9000)
   │  wrap tipis: auth → audit → panggil harness POC
   ▼
02d_generate_withkb_verifier.py   (diimpor lewat importlib — SATU sumber kebenaran)
   │
   ├── KBInjectorEnhancer  → KB disuntik ke system prompt (deterministik, sebelum LLM)
   ├── KBInjectorTool      → tool opsional kalau LLM mau menarik KB sendiri
   ├── VerifierRegistry.transform_args → gerbang #1–#5 (app.services.query_verifier)
   └── RunnerAman (PostgresRunner)     → gerbang #6: READ ONLY + statement_timeout 10s
                                          + tolak non-SELECT
   ▼
PostgreSQL clone `poc_vanna_tenant` @ localhost:5432 (2387 tabel/view)
```

Yang **tidak** dilakukan: tidak ada satu baris pun di `vanna/` yang diubah, tidak ada
monkey-patching, tidak ada salinan logika agent kedua. `run_demo.py` mengimpor
`02d_generate_withkb_verifier.py` apa adanya (nama file berawalan angka → dimuat lewat
`importlib.util.spec_from_file_location`).

### Kenapa `02d`, bukan `02c`?

Permintaan awal menyebut "reuse `02c_generate_withkb.py`". `02c` = **KB tanpa verifier**;
`02d` = **salinan `02c` + verifier** (perbedaan tepat satu variabel, lihat
`POC-VANNA-HASIL.md` §14.2). Karena kriteria demo ini menuntut **verifier aktif**, harness
yang dipakai adalah `02d` — logika KB-nya identik dengan `02c`.

---

## 3. Prasyarat

| Komponen | Nilai | Catatan |
|---|---|---|
| Python | 3.12.10 (dua venv) | `backend/.venv` & `backend/.venv-vanna` |
| `backend/.venv-vanna` | vanna 2.0.2, openai 3.19.2, psycopg2-binary 2.9.13, **sqlglot 26.3.0**, asyncpg, python-dotenv 1.2.3, **fastapi 0.115.11**, **starlette 0.46.2**, **uvicorn 0.34.0** | venv khusus POC |
| DB clone | `poc_vanna_tenant` @ `localhost:5432` | 2387 tabel/view di `public` |
| Core DB | `ai-dms` @ `localhost:5433` (Docker `dms_pg`) | sumber kredensial LLM (`ai_configs`, Fernet) + `schema_config_json` TST_01 |
| File env | `.env.poc` (root, ter-gitignore) & `backend/.env` | kredensial DB clone |

### Dependency yang ditambahkan untuk demo ini (`backend/.venv-vanna` SAJA)

```
fastapi==0.115.11
uvicorn==0.34.0
starlette==0.46.2   (ikut fastapi)
```

`backend/.venv` (venv platform + test suite) **tidak disentuh sama sekali**. Setelah instalasi:

```powershell
backend\.venv-vanna\Scripts\python.exe -m pip check
# -> No broken requirements found.
```

> **Kenapa `sqlglot` harus tetap 26.3.0?** `sql_guard.py` membaca `Select.args["from"]`, yang
> berubah menjadi `from_` di sqlglot ≥ 30. Dengan sqlglot ≥ 30, verifier menolak **semua**
> kolom tanpa kualifikasi dengan alasan palsu. Detail: `POC-VANNA-HASIL.md` §14.3.
> Self-test di `run_demo.py` akan **menolak start** kalau verifier tidak sehat.

---

## 4. Cara menjalankan

### 4.1 Cara utama (satu perintah, kredensial tidak menyentuh disk)

```powershell
# dari root repo
pwsh -NoProfile -File backend\poc_vanna\_jalankan_demo.ps1
```

Launcher akan: mendekripsi kredensial LLM dari core DB `ai_configs` (lewat
`backend/.venv` + `_kredensial_llm.py`) → menyuntikkannya ke environment variable proses →
menjalankan `run_demo.py` dengan `backend/.venv-vanna`. **API key tidak pernah ditulis ke file.**

Opsi launcher:

```powershell
# ganti port + bind
pwsh -NoProfile -File backend\poc_vanna\_jalankan_demo.ps1 -Port 9100

# basic auth eksplisit (WAJIB untuk akses non-lokal)
pwsh -NoProfile -File backend\poc_vanna\_jalankan_demo.ps1 -User budi -Password 'rahasia-ku'

# cek kesiapan TANPA menyalakan server & TANPA panggilan LLM
pwsh -NoProfile -File backend\poc_vanna\_jalankan_demo.ps1 -Cek
```

### 4.2 Cara manual (kalau kredensial sudah ada di environment)

```powershell
$env:POC_LLM_API_KEY  = "..."                     # dari ai_configs, jangan ditulis ke file
$env:POC_LLM_BASE_URL = "https://router.bynara.id/v1"
$env:POC_LLM_MODEL    = "glm-5.3-flash-promo"
$env:VANNA_DEMO_USER  = "demo"
$env:VANNA_DEMO_PASSWORD = "sandi-demo-ku"
$env:POC_PAKAI_KB = "1"; $env:POC_VERIFIER = "1"  # wajib untuk demo ini

backend\.venv-vanna\Scripts\python.exe backend\poc_vanna\run_demo.py
```

### 4.3 Mode `--cek` (self-test, tanpa LLM)

```powershell
backend\.venv-vanna\Scripts\python.exe backend\poc_vanna\run_demo.py --cek
```

Keluar `0` + `SIAP DEMO` bila: DB clone valid, KB retrieval mengembalikan item, verifier
lolos self-test, dan jembatan gerbang #5 (EXPLAIN) sehat. Ini yang dipakai untuk membuktikan
"KB injected + verifier aktif" tanpa membakar kuota token.

---

## 5. Konfigurasi (environment variable)

| Variabel | Default | Fungsi |
|---|---|---|
| `VANNA_DEMO_HOST` | `127.0.0.1` | alamat bind (default lokal saja) |
| `VANNA_DEMO_PORT` | `9000` | port demo (terpisah dari platform 8000) |
| `VANNA_DEMO_USER` | *(wajib)* | user basic auth |
| `VANNA_DEMO_PASSWORD` | *(wajib)* | sandi basic auth |
| `VANNA_DEMO_CONCURRENCY` | `1` | jumlah pertanyaan paralel (semaphore) |
| `VANNA_DEMO_AUDIT_FILE` | `backend/poc_vanna/_artefak/audit/demo_audit.jsonl` | lokasi audit |
| `POC_LLM_API_KEY` / `_BASE_URL` / `_MODEL` | *(wajib)* | kredensial LLM (diisi launcher) |
| `POC_PAKAI_KB` | `1` | KB aktif (server menolak start kalau retrieval 0 item) |
| `POC_VERIFIER` | `1` | `0` **ditolak** server demo (lihat §7) |
| `POC_MAX_ITER` | `6` | batas iterasi tool LLM |
| `POC_TIMEOUT` | `300` | timeout per pertanyaan (detik) |
| `POC_STATEMENT_TIMEOUT_MS` | `10000` | gerbang #6: `statement_timeout` |

**Fail-closed.** Server **menolak start** (exit ≠ 0) bila: basic auth belum diset,
`POC_LLM_API_KEY` kosong, `POC_VERIFIER=0`, DB target bukan `poc_vanna_tenant`, KB
mengembalikan 0 item, self-test verifier gagal, atau jembatan gerbang #5 gagal.

---

## 6. Cara menguji

### 6.1 Endpoint

| Method | Path | Auth | Fungsi |
|---|---|---|---|
| `GET` | `/health` | — | liveness ringkas (`status`, `kb_aktif`, `verifier_aktif`) |
| `GET` | `/` | ✅ | deskripsi service + contoh pemakaian |
| `GET` | `/info` | ✅ | konfigurasi efektif (DB, LLM, KB, verifier, self-test) |
| `POST` | `/chat` | ✅ | `{"pertanyaan": "..."}` → SQL + hasil + jejak verifier & KB |

Body `/chat` menerima `pertanyaan` (utama) atau `question` (alias). Maksimum 500 karakter.

### 6.2 Contoh pemanggilan

**PowerShell:**

```powershell
$b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("demo:demo-vanna-2025"))
$hdr = @{ Authorization = "Basic $b64" }
$body = @{ pertanyaan = "berapa total penjualan 2025" } | ConvertTo-Json -Compress

Invoke-RestMethod -Uri "http://127.0.0.1:9000/chat" -Method Post -Headers $hdr `
  -ContentType "application/json" -Body $body -TimeoutSec 300 |
  Select-Object status, durasi_s, sql, tabel, jumlah_baris, baris
```

**curl (bash):**

```bash
curl -u demo:demo-vanna-2025 -H "Content-Type: application/json" \
     -d '{"pertanyaan":"berapa total penjualan 2025"}' \
     http://127.0.0.1:9000/chat
```

**Cek auth (harus 401):**

```powershell
Invoke-WebRequest -Uri "http://127.0.0.1:9000/chat" -Method Post `
  -ContentType "application/json" -Body '{"pertanyaan":"tes"}'   # -> 401
```

### 6.3 Empat pertanyaan demo (golden set)

| # | Pertanyaan | Jawaban benar (ground truth) |
|---|---|---|
| 1 | `berapa total penjualan 2025` | Rp 69.825.000.000 |
| 2 | `berapa jumlah unit terjual tahun 2025` | 350 unit |
| 3 | `siapa 5 salesman dengan penjualan tertinggi 2025` | ELYANI BELLA (peringkat 1) |
| 4 | `total omzet servis bengkel tahun 2025` | Rp 14.650.498.858 (`srvt_faktur.grandtotal`) |

Keempatnya adalah pertanyaan **yang sama persis** dengan M3/M3-A/M3-B/M9/M10, sehingga
hasil demo bisa dibandingkan langsung dengan `POC-VANNA-HASIL.md`.

> Untuk pertanyaan **di luar** 4 di atas, `/chat` tetap menjawab, tetapi field
> `golden_set.masuk = false` dan verdict domain/ground truth **tidak** dievaluasi
> (memang tidak ada kriterianya). Yang tetap berlaku: hasil verifier dan jejak KB.

### 6.4 Bentuk respons `/chat`

```jsonc
{
  "pertanyaan": "berapa total penjualan 2025",
  "status": "OK",                      // "OK" | "TIMEOUT >300s" | "ERROR: ..."
  "durasi_s": 42.3,
  "sql": "SELECT ... LIMIT 500",
  "tabel": ["untt_penjualan"],
  "kolom": ["unit_terjual", "total_penjualan"],
  "jumlah_baris": 1,
  "baris": [{ "unit_terjual": 350, "total_penjualan": 69825000000.0 }],
  "ringkasan": "...",                  // narasi LLM (bukan NUMBER CHECK, lihat §8)
  "filter_batal": true,
  "filter_retur": true,
  "jumlah_query_meta": 0,
  "pakai_information_schema": false,
  "kb":       { "aktif": true, "item_diinjeksi": 40, "panjang_prompt_char": 14844,
                "ids": ["GL-01", "..."], "tool_dipanggil_llm": true },
  "verifier": { "aktif": true, "jumlah_dicek": 1, "lolos": 1, "ditolak": 0,
                "gate_penolakan": {}, "sql_ditolak": [] },
  "golden_set": { "masuk": true, "no": 1, "verdict_v1_asli": "...",
                  "verdict_v2_kb": "SESUAI DOMAIN",
                  "ground_truth": { "cocok": true, "target": "...", "nilai_terdekat": 69825000000 } }
}
```

---

## 7. Keamanan & audit

**Basic auth.** Satu user/sandi dari environment (`VANNA_DEMO_USER` / `VANNA_DEMO_PASSWORD`),
dibandingkan dengan `secrets.compare_digest` (konstan-waktu). Tanpa kredensial → `401` +
header `WWW-Authenticate`. Server **menolak start** kalau keduanya kosong.

**Isolasi DB.** Target DB divalidasi ulang oleh guard milik `02d`: wajib
`poc_vanna_tenant`. DB tenant asli (`backup_demo_otobitzcloud`, `demo_otobitzcloud`)
ditolak keras. Demo ini **tidak pernah** menyentuh data tenant nyata.

**Verifier 6 gerbang wajib aktif.** `POC_VERIFIER=0` ditolak saat start — skenario tanpa
verifier sudah diukur terpisah di `02c`; mematikannya di demo akan menghapus justru hal
yang mau didemokan. Gerbang #1–#5 (`app.services.query_verifier`, dipakai ulang apa adanya)
berjalan di `transform_args` **sebelum** eksekusi; SQL yang ditolak tidak pernah sampai ke DB.
Gerbang #6 = runner read-only + `statement_timeout=10000ms` + tolak non-`SELECT`.

**Audit file (JSONL).** Setiap kejadian ditulis append ke
`backend/poc_vanna/_artefak/audit/demo_audit.jsonl` (satu baris = satu JSON valid; direktori
`_artefak/` sudah ter-gitignore, jadi tidak ada log yang ikut ter-commit):

| `event` | Kapan |
|---|---|
| `chat` | pertanyaan dijawab (sukses maupun `TIMEOUT`/`ERROR` di field `status`) |
| `chat_ditolak` | validasi input gagal (kosong / > 500 karakter) |
| `chat_error` | exception infrastruktur saat menjalankan pertanyaan |
| `auth_gagal` | tanpa kredensial, atau user/sandi salah |

Field yang dicatat: `ts_utc`, `user`, `client`, `pertanyaan`, `status`, `durasi_s`, `sql`,
`tabel`, `jumlah_baris`, `verifier_ditolak`, `gate_penolakan`, `kb_item_diinjeksi`,
`golden_set`. **Kredensial LLM dan sandi tidak pernah ditulis** (hanya field yang dipilih
eksplisit yang diserialisasi). Sudah diverifikasi: tidak ada `sk-nry...`/sandi di file audit.

**Yang TIDAK ada di audit demo ini** (sengaja, di luar lingkup): integrasi ke tabel audit
core DB, retensi/rotasi, korelasi dengan `audit_logs` platform, dan UI pembaca audit.

---

## 8. Batasan: demo Vanna vs custom engine

### 8.1 Belum ada di demo Vanna (padahal ada di custom engine)

| Kapabilitas custom engine | Status di demo Vanna | Dampak |
|---|---|---|
| **Multi-tenant + `allowed_branches`** | ❌ user tetap `poc-vanna`, satu DB clone | tidak bisa dipakai lintas cabang |
| **Auth JWT + role guard** (`require_user_role`) | ❌ basic auth tunggal | tidak ada pemisahan admin/user |
| **Rate limit + kuota token per tenant** | ❌ tidak ada | berisiko kalau dibuka ke banyak user |
| **SQL Memory** (replay jawaban terkonfirmasi, 0 panggilan LLM) | ❌ tidak ada | setiap pertanyaan = panggilan LLM penuh |
| **Tier 1 planner + `sql_composer` deterministik** | ❌ tidak ada (Vanna selalu "tier2-like") | tidak ada jalur murah/cepat yang deterministik |
| **Self-repair / retry terstruktur** | ❌ hanya `max_tool_iterations=6` milik Vanna | kegagalan tidak di-repair sistematis |
| **Presenter + NUMBER CHECK** | ❌ tidak ada | `ringkasan` adalah narasi LLM mentah, angkanya **tidak** dijamin |
| **KB terkelola (core DB, bisa diedit lewat UI/admin)** | ❌ korpus statis 156 item di `kb_context.py` | ubah KB = ubah kode + regenerasi |
| **Audit ke DB + metrik admin** | ❌ hanya file JSONL | tidak ada dashboard/kueri audit |
| **UI chat (React)** | ❌ hanya JSON API | demo lewat curl/PowerShell, bukan browser |
| **Eksekusi terkurung penuh (cap baris, isolasi proses)** | ⚠️ read-only + timeout 10s + `LIMIT 500` (dipaksa verifier) | cukup untuk demo, bukan hardening produksi |
| **HTTPS/ TLS & deployment** | ❌ bind `127.0.0.1`, HTTP polos | hanya untuk demo lokal |

### 8.2 Batasan yang melekat pada POC-nya (jujur, dari `POC-VANNA-HASIL.md`)

1. **n=4 dan non-deterministik.** `temperature=0` **tidak** menjamin keluaran identik
   antar-panggilan (terbukti: skenario B = 2/4 vs B′ = 0/4 dengan premis sama). Hasil 4/4
   adalah **sampel**, bukan jaminan (§13.8 butir 1).
2. **Kepatuhan LLM pada KB belum 100 %.** Pada putaran 2 Test D, Q1 menghilangkan filter
   `retur` (angkanya tetap benar karena `retur=false` di seluruh baris 2025). Verifier
   **tidak** menegakkan filter bisnis — yang menegakkan adalah KB (§14.4b).
3. **Biaya prompt besar.** KB menyuntik 14–17 KB per pertanyaan (40 item) — lebih mahal
   token daripada pipeline custom engine, meski lebih murah daripada 11–17 round-trip
   eksplorasi schema yang gagal (§14.4).
4. **Keunggulan berasal dari KB kami, bukan dari Vanna.** Vanna 2.0 di `vanna/core` tidak
   punya mesin schema/DDL/RAG sama sekali (semua ada di `vanna/legacy/`); tanpa KB, Vanna
   mencetak 0/4 (§5). Rekomendasi POC tetap **jangan migrasi** (§1, §14.8).
5. **Risiko supply-chain tidak berubah.** `2.0.2` adalah versi terbaru sekaligus versi
   terdampak advisory; vendor tidak merespons (§7).
6. **Verdict domain hanya sah untuk 4 pertanyaan golden set** — kriterianya spesifik per
   nomor. Karena itu `/chat` menandai `golden_set.masuk=false` untuk pertanyaan lain
   alih-alih mengarang verdict.
7. **Skew sqlglot = ranjau.** Siapa pun yang memasang verifier produksi wajib menyamakan
   versi sqlglot dan memasang self-test; kalau tidak, kegagalan lingkungan akan salah dibaca
   sebagai kegagalan keamanan/model (§14.3, §14.8).

---

## 9. Hasil verifikasi (bukti nyata, 2026-09-24)

### 9.1 Self-test tanpa LLM (`--cek`)

```
DB clone      : postgres@localhost:5432/poc_vanna_tenant (OK)
KB            : AKTIF - korpus 156 item
Verifier      : AKTIF - SQL benar lolos=True, meta-query ditolak=True (gate whitelist)
Gerbang #5    : ok=True
Injeksi KB per pertanyaan golden set (retrieval nyata, tanpa LLM):
  - berapa total penjualan 2025                         40 item / 14844 char
  - berapa jumlah unit terjual tahun 2025               40 item / 17065 char
  - siapa 5 salesman dengan penjualan tertinggi 2025    40 item / 15094 char
  - total omzet servis bengkel tahun 2025               40 item / 14324 char
SIAP DEMO
```

### 9.2 Startup server

```
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:9000 (Press CTRL+C to quit)
==============================================================================
VANNA POC DEMO SERVER (FastAPI) - terpisah dari custom engine
==============================================================================
URL           : http://127.0.0.1:9000
Basic auth    : user='demo' sandi=<dari env>
DB target     : postgres@localhost:5432/poc_vanna_tenant
LLM           : glm-5.3-flash-promo @ https://router.bynara.id/v1
KB            : AKTIF (156 item, maks 40/pertanyaan)
Verifier      : verifier 6 gerbang: #1-#5 di ToolRegistry.transform_args (query_verifier),
                #6 di runner (read-only + statement_timeout)
  self-test   : SQL benar LOLOS=True, meta-query DITOLAK=True (sqlglot 26.3.0)
  gerbang #5  : ok=True
Audit         : ...\backend\poc_vanna\_artefak\audit\demo_audit.jsonl
==============================================================================
```

### 9.3 Auth (batas keamanan)

| Skenario | Hasil |
|---|---|
| `POST /chat` tanpa kredensial | **401** (ter-audit `auth_gagal` / `tanpa kredensial`) |
| `POST /chat` sandi salah | **401** (ter-audit `auth_gagal` / `kredensial salah`) |
| `GET /info` kredensial benar | **200** (`db=poc_vanna_tenant`, `kb_item=40`, `verifier=True`) |

### 9.4 Empat pertanyaan lewat HTTP (LLM nyata, `glm-5.3-flash-promo`)

| # | Pertanyaan | Status | Durasi | Tabel | Verifier | Query meta | Ground truth |
|---|---|---|---:|---|---|---:|---|
| 1 | berapa total penjualan 2025 | OK | 42,3 s | `untt_penjualan` | 1 dicek / 1 lolos / 0 ditolak | 0 | ✅ Rp 69.825.000.000 |
| 2 | berapa jumlah unit terjual tahun 2025 | OK | 36,6 s | `untt_penjualan` | 1 / 1 / 0 | 0 | ✅ 350 unit |
| 3 | siapa 5 salesman dengan penjualan tertinggi 2025 | OK | 60,8 s | `untt_penjualan` ⋈ `untm_salesman` | 1 / 1 / 0 | 0 | ✅ ELYANI BELLA |
| 4 | total omzet servis bengkel tahun 2025 | OK | 29,2 s | `srvt_faktur` | 1 / 1 / 0 | 0 | ✅ Rp 14.650.498.858 |

**Total 168,9 s (rata-rata 42,2 s). 4/4 jawaban benar · 0 penolakan verifier · 0 query
`information_schema` · verdict v2 = SESUAI DOMAIN untuk keempatnya.** Setiap pertanyaan
mendapat **40 item KB** (14.324–17.065 char). KB terlihat dijalur **enhancer** untuk
keempatnya (`item_diinjeksi=40`); tool KB juga dipanggil LLM di Q1–Q3
(`tool_dipanggil_llm=true`), sedangkan Q4 cukup lewat enhancer.

SQL yang benar-benar dieksekusi (dari respons HTTP):

```sql
-- Q1 -> total_penjualan = 69825000000, unit_terjual = 350
SELECT COUNT(nomor) AS unit_terjual, COALESCE(SUM(hjakhir), 0) AS total_penjualan
FROM untt_penjualan
WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01'
  AND NOT COALESCE(batal, FALSE) AND NOT COALESCE(retur, FALSE) LIMIT 500

-- Q2 -> 350
SELECT COUNT(nomor) AS unit_terjual FROM untt_penjualan
WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01'
  AND NOT COALESCE(batal, FALSE) AND NOT COALESCE(retur, FALSE) LIMIT 500

-- Q3 -> ELYANI BELLA (21 unit / Rp 4.189.500.000)
SELECT s.nama AS salesman, COUNT(p.nomor) AS unit_terjual, COALESCE(SUM(p.hjakhir), 0) AS total_omzet
FROM untt_penjualan AS p JOIN untm_salesman AS s ON p.kode_salesman = s.kode
WHERE NOT COALESCE(p.batal, FALSE) AND NOT COALESCE(p.retur, FALSE)
  AND p.tanggal >= CAST('2025-01-01' AS DATE) AND p.tanggal < CAST('2026-01-01' AS DATE)
GROUP BY s.nama ORDER BY total_omzet DESC LIMIT 5

-- Q4 -> jumlah_faktur = 13298, total_omzet_servis = 14650498858
SELECT COUNT(*) AS jumlah_faktur, COALESCE(SUM(grandtotal), 0) AS total_omzet_servis
FROM srvt_faktur
WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01' AND NOT COALESCE(batal, FALSE) LIMIT 500
```

Perhatikan: **tidak satu pun** menyentuh `information_schema`, tidak memakai view `cari_*`,
memakai `srvt_faktur.grandtotal` (bukan `srvt_wo.totalestimasibiaya` yang selalu 0), dan
membawa filter `batal`. Artefak JSON lengkap per pertanyaan:
`backend/poc_vanna/_artefak/demo/q1.json` … `q4.json` (ter-gitignore).

### 9.5 Audit (potongan nyata)

```
[auth_gagal] user=(kosong)  alasan=tanpa kredensial
[chat] user=demo status=OK durasi=42.3s verifier_ditolak=0 kb_item=40
       sql=SELECT COUNT(nomor) AS unit_terjual, COALESCE(SUM(hjakhir), ...
[chat] user=demo status=OK durasi=36.6s verifier_ditolak=0 kb_item=40
[chat] user=demo status=OK durasi=60.8s verifier_ditolak=0 kb_item=40
[chat] user=demo status=OK durasi=29.2s verifier_ditolak=0 kb_item=40
```

### 9.6 Access log server

```
INFO:     127.0.0.1:64770 - "GET /health HTTP/1.1" 200 OK
INFO:     127.0.0.1:64771 - "POST /chat HTTP/1.1" 401 Unauthorized
INFO:     127.0.0.1:64772 - "POST /chat HTTP/1.1" 401 Unauthorized
```

> Catatan: bukti di atas berupa **log output** (bukan screenshot). Semua angka diambil dari
> respons HTTP nyata dan file audit, bukan dari catatan manual.

---

## 10. Troubleshooting

| Gejala | Penyebab & solusi |
|---|---|
| `[FATAL] Basic auth belum diset` | `VANNA_DEMO_USER`/`VANNA_DEMO_PASSWORD` kosong. Jalankan lewat `_jalankan_demo.ps1`. |
| `[FATAL] POC_LLM_API_KEY belum ada` | Dijalankan tanpa launcher. Pakai `_jalankan_demo.ps1` (dekripsi dari `ai_configs`). |
| `[FATAL] POC_VERIFIER=0 ditolak` | Demo wajib verifier aktif. Hapus `POC_VERIFIER=0`. |
| `[FATAL] target wajib 'poc_vanna_tenant'` | `.env.poc` salah arah. Perbaiki ke clone (jangan ke DB tenant asli). |
| `[FATAL] Self-test verifier GAGAL` | Cek `sqlglot==26.3.0` di `backend/.venv-vanna` (`pip install "sqlglot==26.3.0"`). Lihat §14.3 POC-VANNA-HASIL. |
| `[FATAL] Jembatan verifier gerbang #5 gagal` | `asyncpg` tidak ada / DB clone tidak bisa dihubungi / `schema_config_json` TST_01 kosong (butuh core DB 5433). |
| `[FATAL] KB ... 0 item` | `POC_PAKAI_KB=1` tapi retrieval kosong — `kb_context.py` bermasalah. |
| `401` padahal sandi benar | `-User`/`-Password` launcher beda dengan yang dipakai client. |
| `address already in use` | Port 9000 terpakai → `-Port 9100`. |
| Respons `ERROR: ... 429/503` | Batas provider LLM (TPM/kuota), bukan bug demo. Tunggu lalu ulangi. |
| Startup gagal `asyncio.run() cannot be called from a running event loop` | Bug yang pernah nyata di `run_demo.py` (sudah diperbaiki: `bangun_state()` kini `async`). Muncul lagi = regresi. |
| `WARNING: database "ai-dms" has a collation version mismatch` | Warning core DB (bukan demo, bukan error). Aman diabaikan. |
| Durasi > 300 s | Naikkan `-Timeout` launcher (default 300 s/pertanyaan). |

---

## 11. Menghentikan & mereset

```powershell
# hentikan server: Ctrl+C di terminal launcher, atau:
Stop-Process -Id (Get-NetTCPConnection -LocalPort 9000 -State Listen).OwningProcess

# reset audit (file log saja, aman dihapus)
Remove-Item backend\poc_vanna\_artefak\audit\demo_audit.jsonl
```

---

## 12. Referensi

- Hasil POC lengkap (M0–M14): [`docs/POC-VANNA-HASIL.md`](./POC-VANNA-HASIL.md)
  — khususnya §13 (KB), §14 (KB + verifier, 4/4 direplikasi), §14.3 (skew sqlglot).
- Eksplorasi API Vanna 2.0: [`docs/POC-VANNA-API-EKSPLORASI.md`](./POC-VANNA-API-EKSPLORASI.md)
- Uji tanpa verifier: [`docs/POC-VANNA-NOVERIFIER.md`](./POC-VANNA-NOVERIFIER.md)
- Arsitektur platform (custom engine): [`docs/PERANCANGAN-PIPELINE-AI-v2.md`](./PERANCANGAN-PIPELINE-AI-v2.md)
- Kode demo: `backend/poc_vanna/run_demo.py`, launcher `backend/poc_vanna/_jalankan_demo.ps1`,
  harness `backend/poc_vanna/02d_generate_withkb_verifier.py`
