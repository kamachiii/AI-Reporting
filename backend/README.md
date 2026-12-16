# DMS AI backend

Backend service for the DMS AI report platform. This page is the backend entry point; use it with the repository-level documentation rather than as a replacement for it.

## Map

- `app/main.py` — FastAPI application and lifespan.
- `app/core/` — configuration, core PostgreSQL/Redis connections, security.
- `app/routers/` — API routes; admin endpoints are grouped under `app/routers/admin/`.
- `app/services/` — chat pipeline, query planning/verification, tenant pools, KB, exports, metrics, and database adapters.
- `sql/1_SCHEMA_BASE.sql` — base schema.
- `sql/migrations/` — incremental migrations and manual rollback references.
- `tests/` and `tests/fixtures/` — backend tests and test data.
- `scripts/` — fixture, diagnostic, provisioning, and demo verification tools; see [`scripts/README.md`](scripts/README.md).
- `poc_vanna/` — older proof-of-concept material; do not assume it matches the active API.

Related project material is in [`../docs/`](../docs/), the React/Vite application is in [`../frontend/`](../frontend/), and repository-level launchers are in [`../scripts/`](../scripts/).

## Local setup and checks

1. Use the backend virtual environment and review `.env.example` for required local settings. Keep `.env` private; do not paste its values into logs, reports, or commits.
2. Start only the intended local PostgreSQL and Redis services. The API startup needs core PostgreSQL and attempts Redis connectivity; tenant database connections are configured separately.
3. Safe default backend test command on Windows, from this directory:

   ```powershell
   .venv\Scripts\python.exe -m pytest -q -m "not integration"
   ```

   Inspect integration tests before running them with live services. Some invoke `init_db()`, write core rows, or contact a tenant database.
4. Frontend checks from this directory:

   ```powershell
   npm --prefix ..\frontend test
   npm --prefix ..\frontend run lint
   npm --prefix ..\frontend run build
   ```

A successful root/OpenAPI smoke test verifies API startup and routing only. It does not prove that tenant sources, AI providers, or every database engine are ready.

## Database safety

`init_db.py` is a mutating bootstrap/migration command, not a status check. It aborts when a verified backup (compressed `pg_dump -Fc`, checked with `pg_restore --list`) cannot be made before pending migrations, unless `ALLOW_DB_MIGRATION_WITHOUT_BACKUP=true` is explicitly set; that bypass is only for disposable databases. No backup is made when no migration is pending. Rotation is on by default and keeps the latest `BACKUP_KEEP` (default 3) files in `backend/backups`; `ROTATE_DB_BACKUPS=false` turns it off. The runner can apply schema/migrations and seed accounts when the users table is empty.

Audit log backfill: after migration 057 and 059 the head columns `audit_logs.kategori`, `kelas`, `provider`, `model`, `jalur_jawaban`, `hasil` and the child tables `audit_llm_panggilan` / `audit_sql_percobaan` must be filled for old rows by running `python scripts/isi_audit_log.py [--ukuran N]` from `backend/`. The head columns are only filled where NULL and never overwritten. The script now also synchronizes the child tables (`isi_anak`): for every log it compares the row count per (log, tab) produced by the parser with the child tables, and when they differ it deletes that log's child rows and re-inserts them from the JSON (a second run changes nothing). It is idempotent and safe to repeat. It works in batches (default 500), prints `log terisi:` (head columns filled), `log anak diperbaiki:` (logs whose child rows were rebuilt), and the remainders `sisa kepala_kosong`, `sisa tindakan_admin_kurang` and `sisa anak_kurang`, and exits 0 only when all three remainders are 0; re-run it if older code wrote rows in between. To verify afterwards without writing anything, run `python scripts/periksa_audit_anak.py` (read-only: SELECT only, inside a READ ONLY transaction): it compares every log's JSON, through the same parser, with the child tables (per-(log, tab) counts and per-row content) and with the stored 056 columns, prints the number of mismatching logs with the first examples and the child-row totals per kind split into `tab = ''` and fan-out `tab <> ''`, and exits 0 only when there is no mismatch. Migration 061 refuses to run (guard) while any row is still unfilled. New logs are written complete by `tulis_audit` (`app/services/audit_tulis.py`), so the backfill is only needed for rows that predate the writer. After 061 the head columns can no longer be NULL, so `isi_kepala` has nothing left to fill; the script stays for repairing child rows (`isi_anak`).

Empty-database seeding requires distinct `BOOTSTRAP_ADMIN_PASSWORD` and `BOOTSTRAP_USER_PASSWORD` values, each at least 16 characters and no more than 72 UTF-8 bytes. Do not use source-code defaults or print these values. Store them only in a protected local secret store or environment; remove them after bootstrap if no longer needed. Apply and re-apply migrations only against a disposable database unless the user explicitly authorizes a confirmed target.

The migration runner skips `*_rollback.sql` files and tracks migrations by filename. See [`sql/migrations/README.md`](sql/migrations/README.md) for ordering, prerequisites, and the historical migration-record discrepancy observed during the 2026-10-27 audit. Re-check live state before relying on that dated note.
