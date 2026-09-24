# POC Vanna 2.0 — Hasil

> **Status:** SEDANG BERJALAN — M0 & M1 selesai. M2–M5 menyusul.
> **Branch:** `feat/vanna-poc` (dibuat dari `master` @ `a62871b`)
> **Tanggal:** 2026-09-24
> **Tujuan:** menilai kelayakan Vanna 2.0 sebagai pengganti/pendamping *custom engine*
> DMS AI Platform — diuji **hanya** terhadap DB clone terisolasi.

---

## 0. Prinsip isolasi

| Aturan | Status |
|---|---|
| Branch master tidak disentuh | ✅ `master` tetap `a62871b` |
| POC tidak menyentuh DB tenant asli | ✅ semua operasi POC → `poc_vanna_tenant` |
| `feat/vanna-poc` dari `master` | ✅ `a62871b` |
| 1 milestone = 1 commit | ✅ |

DB asli `backup_demo_otobitzcloud` dibaca **sekali** untuk `pg_dump` (read-only, disetujui owner),
setelah itu tidak disentuh lagi.

---

## M0 — DB Clone (isolated)

**Commit:** `737783f` — `chore(poc): clone tenant DB di lokal 5432 untuk POC Vanna`

### Sumber
| Field | Nilai |
|---|---|
| Tenant | `TST_01` (tenant id 3) → `db_connections.id = 17` ("DB Backup") |
| Host / Port | `localhost` / `5432` (PostgreSQL 18.6, instance lokal) |
| DB asli | `backup_demo_otobitzcloud` — 4362 MB |
| DB clone | `poc_vanna_tenant` — 4375 MB |

### Verifikasi fidelity (clone vs asli)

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
- File dump & log restore sudah dihapus (tidak di-commit).
- Konfigurasi koneksi POC: `.env.poc` (gitignored) → `DB_POC_PORT=5432`,
  `DB_POC_NAME=poc_vanna_tenant`.

> **Catatan koreksi:** angka "2600 tabel" pada pengecekan awal adalah
> `information_schema.tables` **tanpa filter** (ikut menghitung `pg_catalog` +
> `information_schema`). Angka benar untuk `public` = **2387 tabel+view / 832 base table**.

---

## M1 — Dependency Vanna

**Commit:** `chore(poc): init vanna-poc branch + dependency`

### Versi

`pip index versions vanna` → **2.0.2 adalah versi TERBARU** (tidak ada rilis lebih baru).
Venv terpisah: `backend/.venv-vanna` (Python 3.12.10 — sama dengan `backend/.venv`).

| Paket | Versi | Alasan |
|---|---|---|
| vanna | **2.0.2** | library utama POC |
| psycopg2-binary | 2.9.13 | dibutuhkan `PostgresRunner` (Vanna tidak membawanya) |
| openai | 3.19.2 | dibutuhkan `OpenAILlmService` (provider ByNara OpenAI-compatible) |
| sqlglot | 30.19.0 | dibutuhkan `app.services.sql_guard` (verifier custom, M4) |
| python-dotenv | 1.2.3 | memuat `.env.poc` |

> **Deviasi dari rencana:** instruksi awal hanya `pip install vanna`. Itu **tidak cukup** —
> `vanna` tidak membawa driver Postgres maupun SDK LLM. Tambahan di atas diperlukan agar
> M2 (koneksi DB) dan M3 (generate SQL) bisa jalan. Diungkap agar bisa di-audit.

### Status CVE Vanna (per 2026-09-24)

| CVE | Skor | Komponen | Relevan untuk POC ini? |
|---|---|---|---|
| CVE-2026-4229 | 7.3 HIGH | SQLi `remove_training_data` (`legacy/google/bigquery_vector.py`) | ❌ tidak — POC pakai Postgres, bukan BigQuery |
| CVE-2026-5321 | 4.3–5.3 MED | CORS origin reflection (komponen FastAPI/Flask **server**) | ❌ tidak — POC pakai Vanna sebagai **library**, server tidak dijalankan |
| CVE-2026-5320 | belum diambil | `/api/vanna/v2/` chat endpoint tanpa autentikasi (≤ 2.0.2) | ❌ tidak — server tidak dijalankan |
| CVE-2026-6977 | belum diambil | Legacy Flask API improper authorization | ❌ tidak — API legacy tidak dipakai |
| CVE-2024-5826 | 9.8 CRITICAL | RCE prompt injection via `vanna.ask()` (`exec` tanpa sandbox) | ❌ tidak — `ask()` sudah tidak ada di Vanna 2.0 |
| CVE-2024-5565 | 8.1 HIGH | RCE via argumen `visualize` di `ask()` | ❌ tidak — idem |
| CVE-2024-5753 | 7.5 HIGH | SQLi `pg_read_file` (v0.3.4, Flask API) | ❌ tidak — versi lama |

**Temuan penting (bahan rekomendasi M5):** seluruh advisory 2026 menyebut
*"up to 2.0.2"* dan **vendor tidak merespons** (tidak ada patch). Artinya 2.0.2 =
versi terbaru **sekaligus** versi yang terdampak — tidak ada jalur upgrade.

Referensi:
[GHSA-FP27-Q2F5-PHX3 / CVE-2026-5321](https://vulnerability.circl.lu/vuln/ghsa-fp27-q2f5-phx3),
[advisories GitLab Pypi/Vanna](https://advisories.gitlab.io/pkg/pypi/vanna/),
[NVD](https://nvd.nist.gov/vuln/detail/cve-2026-4231).

---

## M2 — Vanna connect ke DB clone

_(belum dijalankan)_

## M3 — Vanna generate SQL + bandingkan

_(belum dijalankan)_

## M4 — Wrap verifier custom

_(belum dijalankan)_

## M5 — Rekomendasi

_(belum dijalankan)_
