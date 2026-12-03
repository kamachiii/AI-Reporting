# 🤖 DMS AI Platform — AI-Powered Report & Database Management System

> Platform multi-tenant untuk mengelola database dan menghasilkan laporan berbasis AI. Admin dapat mengkonfigurasi koneksi database per cabang (branch), memilih AI provider (OpenAI / Anthropic / ByNara / Ollama), dan user cukup bertanya dalam bahasa natural untuk mendapatkan data.

> [!IMPORTANT]
> **Struktur Versi & Git Branching:**
> - **Branch `master` (Vanna resmi, pilihan utama sejak 13 Oktober 2026)**: Chat memakai Agent SDK Vanna resmi, tool `run_sql`, tool KB, serta konteks percakapan. Provider/model mengikuti konfigurasi web. SQL Memory dan mesin Tier 1/Tier 2 sudah dihapus (migrasi 032); pemeriksa makna SQL terpisah dari pengaman akses/read-only/EXPLAIN. Backend lokal 8000, frontend 5173. Branch `feat/vanna-poc` menyimpan jalur pengembangan Vanna.
> - **Branch `v2` (Arsitektur Dua-Tier Legacy)**: Diarsipkan secara terpisah sebagai jaring pengaman sistem. Berisi implementasi penuh Tier 1 (Planner JSON deterministik) dan Tier 2 (LLM query bebas dengan Verifier 6 Gerbang AST dan Golden-Set Eval Harness). Tersimpan aman di branch `v2` dan dapat diakses dengan `git checkout v2`.

> README ini ringkasan. Acuan implementasi aktif dan batas pengujian ada di [AGENTS.md](AGENTS.md),
> [catatan progres](docs/PROGRES-IMPLEMENTASI.md) dan [indeks docs](docs/README.md).
> Push ke master bukan deployment atau jaminan kesiapan production.

---

## 📋 Daftar Isi

- [Arsitektur](#-arsitektur)
- [Tech Stack](#-tech-stack)
- [Prasyarat](#-prasyarat)
- [Instalasi & Setup](#-instalasi--setup)
- [Menjalankan Aplikasi](#-menjalankan-aplikasi)
- [Struktur Project](#-struktur-project)
- [Database](#-database)
- [API Endpoints](#-api-endpoints)
- [Akun dan Role](#-akun-dan-role)
- [Environment Variables](#-environment-variables)

---

## 🏗 Arsitektur

```
React + Vite (5173) ──▶ FastAPI (8000) ──▶ PostgreSQL core "ai-dms" (5433): pengguna, cabang, KB, audit, percakapan
                            │
                            ├──▶ Redis 7 (6379): rate limit chat
                            ├──▶ AI provider (OpenAI-compatible / Anthropic), dipilih per pengguna > tenant > global
                            └──▶ Database tenant per cabang (PostgreSQL / MySQL / MariaDB / SQL Server / ClickHouse),
                                 hanya baca, lewat tenant_pool
```

Chat memakai Agent SDK Vanna (`app/services/agen/`) dengan tool `run_sql` dan tool KB. Semua SQL hasil AI
melewati verifier default-deny (read-only, whitelist tabel, batas baris, EXPLAIN) sebelum dijalankan di
database tenant. Setiap cabang terhubung ke satu entri registry database; satu database boleh dipakai banyak cabang.

---

## 🛠 Tech Stack

Versi persis ada di `backend/requirements.txt` (produksi), `backend/requirements-dev.txt` (tes),
`backend/constraints.txt` (lock) dan `frontend/package.json`.

| Lapisan | Teknologi |
|---|---|
| Backend | Python 3.12, FastAPI, Uvicorn, asyncpg, Pydantic, PyJWT, bcrypt, cryptography (Fernet), sqlglot, vanna 2, SDK openai dan anthropic, openpyxl |
| Driver tenant | asyncpg, aiomysql, pyodbc (SQL Server), clickhouse-connect |
| Frontend | React 19, Vite, Tailwind CSS 4, React Router, Axios, Recharts, Framer Motion, Lucide, React Hot Toast |
| Infrastruktur | Docker Compose: PostgreSQL 15 (image pgvector, port lokal 5433) dan Redis 7 |
| Tes | pytest (+ pytest-cov), `node --test`, Playwright (e2e) |

---

## 📦 Prasyarat

- Python 3.12
- Node.js 20 LTS
- Docker Desktop (PostgreSQL dan Redis)
- Git

---

## 🚀 Instalasi & Setup

### 1. Database dan Redis

```bash
docker compose up -d
```

PostgreSQL di `127.0.0.1:5433` (database `ai-dms`) dan Redis di `127.0.0.1:6379`. Port hanya terbuka untuk
localhost. Di server bersama isi `REDIS_PASSWORD` dan samakan dengan `REDIS_URL`.

### 2. Backend

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate            # Windows. macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt -c constraints.txt
```

Salin `backend/.env.example` menjadi `backend/.env`, lalu isi minimal `JWT_SECRET_KEY` (acak, minimal 32 karakter)
dan `FERNET_KEY`:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Semua variabel beserta defaultnya terdokumentasi di `.env.example` (tes `test_env_example_sinkron.py` menjaga
keduanya tetap sinkron dengan `app/core/config.py`).

### 3. Skema dan migrasi

```bash
cd backend
BOOTSTRAP_ADMIN_PASSWORD=<min 16 karakter> BOOTSTRAP_USER_PASSWORD=<min 16 karakter> python init_db.py
```

`init_db.py` membuat skema dasar, menjalankan migrasi `sql/migrations/NNN_*.sql` yang belum tercatat di
`_migrations`, dan saat tabel `users` masih kosong membuat akun `admin` dan `user_jkt` dengan password dari dua
variabel di atas. Tidak ada password default. Sebelum migrasi skrip membuat backup `pg_dump` dan berhenti bila backup gagal
(`ALLOW_DB_MIGRATION_WITHOUT_BACKUP=true` hanya untuk database sekali pakai).

### 4. Frontend

```bash
cd frontend
npm install
```

---

## ▶ Menjalankan Aplikasi

```bash
cd backend
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Swagger UI ada di http://localhost:8000/docs bila `API_DOCS_ENABLED=true` di `backend/.env`. Default kode tertutup.

---

## 📁 Struktur Project

```
backend/
  app/
    core/            config, pool database core, JWT/Fernet/guard
    routers/         auth, chat, chat_templates, admin/* (satu modul per domain)
    services/        verifier SQL, tenant_pool, KB, katalog, kuota, audit, penyaji jawaban
      agen/          Agent Vanna platform (vanna_agen, jawaban_agen, kb_context, kb_injector_tool)
  sql/1_SCHEMA_BASE.sql, sql/migrations/   migrasi bernomor + *_rollback.sql
  scripts/           utilitas pemeliharaan (mis. uji_siklus_migrasi.py)
  poc_vanna/         harness demo 9000 dan generator KB (bukan jalur platform)
  tests/             pytest unit (tanpa DB) dan integration (penanda integration)
frontend/
  src/components/Admin, src/components/User, src/services/api.js, src/hooks, src/utils
  tests/             node --test
  e2e/               Playwright
docs/                indeks di docs/README.md
```

Konvensi:
- Router baru satu file per domain. Rute API dijaga snapshot `backend/tests/snapshots/api_routes.txt`.
- Migrasi baru: `NNN_<deskripsi>.sql` plus `NNN_<deskripsi>_rollback.sql`, idempotent. CI menjalankan
  naik, turun, lalu naik lagi.

---

## 🗄 Database

Skema core terdiri dari skema dasar plus lebih dari 40 migrasi (pengguna dan cabang, registry database,
tenant dan KB, konfigurasi dan kuota AI, audit, percakapan, role dan kategori akses, katalog data, evaluasi).
Acuan skema adalah `backend/sql/1_SCHEMA_BASE.sql` ditambah `backend/sql/migrations/`, bukan diagram di README.

---

## 🔌 API Endpoints

Daftar lengkap rute ada di `backend/tests/snapshots/api_routes.txt` (diperiksa CI) dan Swagger UI lokal.
Kelompok utama:

| Prefix | Isi |
|---|---|
| `/auth` | login, `/auth/me` (hak dibaca ulang dari DB) |
| `/chat` | `query`, `query-stream` (SSE), `conversations`, `history`, `export-excel`, `templates`, `template-runs`, `usage`, `runtime-config` |
| `/admin/companies`, `/admin/branches`, `/admin/users` | perusahaan, cabang, pengguna |
| `/admin/db-connections`, `/admin/tenants` | registry database dan relasi cabang. Memutus tenant bersifat soft delete; hapus permanen hanya admin root |
| `/admin/global-kb`, `/admin/tenants/{branch}/knowledge-base`, `/admin/katalog` | KB global, KB tenant, katalog data |
| `/admin/ai-configs`, `/admin/ai-quotas`, `/admin/ai-metrics` | konfigurasi, kuota, dan metrik AI |
| `/admin/roles`, `/admin/kategori`, `/admin/platform-admins`, `/admin/company-admins`, `/admin/perusahaan` | role, kategori akses, admin dua tingkat |
| `/admin/audit-logs`, `/admin/errors`, `/admin/tenants/{branch}/eval-cases` | audit, insiden galat, evaluasi golden set |

---

## 👤 Akun dan Role

`init_db.py` membuat `admin` dan `user_jkt` (role user, cabang JKT_01) dengan password dari
`BOOTSTRAP_*_PASSWORD`. Tingkatan admin root/platform/perusahaan dijelaskan di
[docs/TINGKAT-ADMIN.md](docs/TINGKAT-ADMIN.md).

| Aturan | Penjelasan |
|---|---|
| Admin tanpa akses chat | Chat AI hanya untuk role bisnis/user. Admin memantau lewat panel dan audit log. |
| Scope AI global tunggal | Hanya satu konfigurasi scope `global` (partial unique index). Global kedua ditolak 409. |
| Password minimal 8 karakter | Untuk akun baru dan perubahan password. Mengganti password atau menonaktifkan akun membatalkan sesi lama. |

---

## ⚙ Environment Variables

Lihat `backend/.env.example`. Yang wajib: `CORE_DB_*`, `JWT_SECRET_KEY`, `FERNET_KEY`. Backend menolak start bila
JWT secret masih placeholder atau terlalu pendek.

---

## 🔒 Keamanan

- JWT HS256, masa berlaku default 24 jam (`ACCESS_TOKEN_EXPIRE_MINUTES`), dibatalkan lewat `token_version`.
- Password bcrypt. Kredensial database tenant dan API key AI dienkripsi Fernet.
- Koneksi tenant baca-saja dengan TLS `verify` secara default. Koneksi lokal memakai `disable` eksplisit.
- Guard role dari dependency `app/core/security.py`, dibaca ulang dari DB.
- CORS hanya dari `CORS_ORIGINS`.
- Login: maksimal 5 percobaan gagal per username+IP per 60 detik (in-memory). Chat: rate limit lewat Redis.

---

## 📄 Lisensi

Project ini dibuat sebagai bagian dari program **PKL (Praktik Kerja Lapangan)**.

---

<p align="center">
  Dibuat dengan menggunakan FastAPI + React
</p>
