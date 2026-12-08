# Deploy DMS AI Platform

Tiga lingkungan, dibedakan `APP_ENV`:

| Lingkungan | Cara jalan | Catatan |
|---|---|---|
| `development` | `docker-compose.yml` di akar (Postgres + Redis), backend dan frontend jalan langsung (lihat `AGENTS.md`) | Nilai bawaan lokal diterima |
| `staging` | `deploy/compose.yml` + `deploy/compose.staging.yml` | Aturan server berlaku; `/docs` boleh dibuka |
| `production` | `deploy/compose.yml` + `deploy/compose.production.yml` | Aturan server + HSTS wajib, `/docs` wajib tertutup |

## Menjalankan staging atau production

1. Salin `deploy/env.contoh` menjadi `deploy/staging.env` atau `deploy/production.env` (diabaikan git), isi
   `APP_ENV`, password, `JWT_SECRET_KEY`, `FERNET_KEY`, dan password bootstrap.
2. Jalankan:

   ```powershell
   docker compose -f deploy/compose.yml -f deploy/compose.production.yml --env-file deploy/production.env up -d --build
   ```

3. Pasang reverse proxy TLS di host ke `127.0.0.1:${DMS_HTTP_PORT}` (bawaan 8080).

Urutan start: `postgres` sehat → `migrate` (pg_dump ke volume `db_backups`, lalu `init_db.py`) → `backend` sehat →
`frontend`. Bila backup gagal, migrasi batal dan backend tidak naik.

## Bentuk tumpukan

- `frontend` (nginx) menyajikan hasil build Vite dan meneruskan `/api/*` ke `backend:8000/*`. Browser hanya melihat
  satu asal, jadi cookie sesi ikut tanpa CORS. Streaming chat tidak dibuffer nginx.
- `backend` jalan sebagai pengguna non-root, `ROOT_PATH=/api`, jumlah worker dari `UVICORN_WORKERS`.
- Postgres dan Redis tidak membuka port ke host. Redis selalu berpassword.
- `TRUSTED_PROXY_IPS` backend = subnet compose (`DMS_SUBNET`), jadi hanya nginx yang boleh menentukan IP klien.

## Validasi saat startup

Backend berhenti dengan pesan `FATAL: Konfigurasi backend tidak valid (APP_ENV=...)` bila aturan berikut dilanggar
(`app/core/config.py`, `periksa_konfigurasi`):

- semua lingkungan: `JWT_SECRET_KEY` kuat dan bukan contoh, `FERNET_KEY` valid, `APP_ENV` dikenal;
- staging dan production: `AUTH_COOKIE_SECURE=true`, `CORE_DB_PASSWORD` minimal 12 karakter dan bukan bawaan,
  `RATE_LIMIT_BACKEND=redis`, `REDIS_URL` berpassword, `SECURITY_HEADERS_ENABLED` tidak dimatikan,
  `CORS_ORIGINS` hanya `https://`;
- production: `SECURITY_HSTS_ENABLED=true` dan `API_DOCS_ENABLED=false`.

Sumber SQL Server butuh driver ODBC 18 yang dipasang di image backend (`--build-arg ODBC_SQLSERVER=false` untuk
melewatinya).
