---
name: dms-ai-backend
description: Project-specific guidance for maintaining and verifying the DMS AI report backend, its PostgreSQL/Redis core, tenant database adapters, migrations, tests, demos, and related frontend/docs. Use for backend features, debugging, database changes, integration tests, or repository cleanup in this project.
---

# DMS AI Backend Project Guide

Use this skill for work in the DMS AI / report-database repository. Treat repository state and the connected databases as user-owned. Prefer small, evidence-based changes and preserve existing work.

## Project map

- Backend API: `backend/app/main.py`.
- Core settings and infrastructure: `backend/app/core/config.py`, `backend/app/core/database.py`.
- FastAPI routes: `backend/app/routers/`; admin routes are grouped under `backend/app/routers/admin/`.
- Business logic and database adapters: `backend/app/services/`.
- Base schema: `backend/sql/1_SCHEMA_BASE.sql`.
- Incremental SQL: `backend/sql/migrations/`; `backend/init_db.py` is the migration/bootstrap runner.
- Backend tests and JSON fixtures: `backend/tests/` and `backend/tests/fixtures/`.
- Backend operational, fixture, diagnosis, and E2E scripts: `backend/scripts/`.
- Related React/Vite client: `frontend/`; product, setup, and dated evidence docs: `docs/`; root launchers: `scripts/`.
- Tenant connections are registered in core PostgreSQL and may point to different engines. Never assume a tenant source is local or safe merely because the core DB is local.

## Safe workflow

1. Before editing, inspect `git status --short` and the relevant call sites/tests. The repository has previously had extensive tracked modifications and untracked source/docs. Preserve them; never use `git reset`, `git clean`, checkout/revert, or broad formatting to obtain a clean tree.
2. For ambiguous requests, inspect first and state what is known versus inferred. Do not classify files as disposable based on names alone; search references and check whether scripts/docs depend on their paths.
3. Make the narrowest change that solves the request. Update focused tests and the relevant documentation when behavior, configuration, migration, or operational instructions change.
4. Do not create a commit or branch unless explicitly requested. Report the exact validation commands and results; distinguish unit tests, live service checks, and external AI/database tests.

## Credentials and data safety

- Never print, quote, or copy values from `backend/.env`, connection records, API keys, passwords, tokens, or customer/business rows. It is acceptable to report whether required settings are present or to classify an endpoint as loopback/non-loopback without revealing its address.
- Do not put `.env`, database dumps, KB exports, or other private data into Git, logs, screenshots, test output, or a source snapshot. Existing backups under `backend/backups/` are local/ignored and are not source-code backups; do not assume they are restorable until verified on a disposable target.
- Before any cleanup, backup, or migration task, inventory the files and explain possible effects. Do not delete/overwrite backups or local artifacts without explicit approval.
- Live chat/AI calls can create conversations/audit records and consume provider quota. Run them only with explicit authorization and a confirmed sandbox/fixture.

## Database and migration guardrails

- `backend/init_db.py` is not a harmless status command. It requires a non-empty `pg_dump` through Docker before migrating unless `ALLOW_DB_MIGRATION_WITHOUT_BACKUP=true` is explicitly set for a disposable database. Backup rotation is disabled by default; `ROTATE_DB_BACKUPS=true` enables deletion beyond the latest three. It applies base DDL and migrations and may seed users if the users table is empty. Seeding requires distinct `BOOTSTRAP_ADMIN_PASSWORD` and `BOOTSTRAP_USER_PASSWORD` values (16–72 UTF-8 bytes); never add defaults or print these values. Do not run it against a user database just to inspect migration status. Prefer read-only SQL for status checks.
- The runner tracks migration filenames, sorts SQL files, ignores `*_rollback.sql`, and splits statements on semicolons. Keep these constraints in mind when editing SQL or explaining rollback behavior. Test migration application and re-application on a disposable PostgreSQL database, not the active core DB.
- Read rollback scripts before describing reversibility. A rollback may be manual or incomplete for deleted data. Check extension/engine prerequisites (for example `pgvector`) before claiming a migration is deployable.
- Historical state observed on 2026-10-27: core DB had all 21 current main migrations recorded, plus an applied record for `019_reseed_kb_vector_basi.sql`, whose SQL file was absent from the active migration directory but exists in Git history. That historical SQL deletes KB rows by ID, and its rollback does not automatically restore them. Re-check the current filesystem and database before relying on this note. Do not restore that SQL into the auto-run directory or re-run it without explicit approval and a reviewed, disposable target. A same-numbered current migration is not necessarily the same migration.
- When an integration test calls `init_db()`, provisions users/tables, or writes conversations/messages, treat it as mutating even if its name says `test` or `verify`. Prefer isolated databases and unique test data with cleanup that also covers partial setup failures.

## Tests and local verification

From the repository's `backend/` directory on Windows, safe default backend tests are:

```powershell
.venv\Scripts\python.exe -m pytest -q -m "not integration"
```

The full pytest suite may run marked integration tests. Inspect those tests before running with live services: some call `init_db()`, one historical test inserts and removes conversations/messages, and tenant tests can connect to a separately configured tenant database. Do not run these against live data without explicit authorization and a disposable/confirmed fixture.

Frontend checks from `backend/` are:

```powershell
npm --prefix ..\frontend test
npm --prefix ..\frontend run lint
npm --prefix ..\frontend run build
```

For an API smoke test, use the real FastAPI lifespan only after confirming local core PostgreSQL and Redis are intended test services. `GET /` and `/openapi.json` verify startup/routing, not the chat/AI pipeline or tenant-source readiness. Keep read-only database health checks to `SELECT` statements and avoid returning row contents.

## Scripts, fixtures, demos, and documentation

- Audit each script's actual side effects before running it. `verify_*` scripts are not automatically read-only: some call chat APIs, write audit/history, consume AI quota, or save/overwrite output artifacts. Provisioning, registration, reader-preparation, and KB-curation scripts can change database state or permissions.
- JSON fixtures should be parsed and their consuming tests identified before cleanup. A fixture with no obvious textual reference may still be loaded dynamically or retained as evidence; do not delete without checking.
- Keep dated reports and POC material clearly distinguished from current operating instructions. Verify dates, paths, engine coverage, account setup, and current test counts before repeating a demo.
- Prefer adding an index/status note over moving many files initially. If reorganizing scripts/docs/tests, search and update every path reference and then run the relevant tests/build.
- A historical audit found some documentation stale (the development handbook understated current test/migration inventory). Re-check rather than perpetuating old counts.

## Completion checklist

Before reporting a backend task complete:

- Confirm the code change is focused and existing user changes remain untouched.
- Run the narrowest relevant unit test first; run broader tests only when safe.
- For migrations, distinguish static review from actual application on a disposable DB.
- For API work, distinguish mocked TestClient checks from startup against real local services and from live tenant/AI checks.
- Report skipped/deselected integration tests, warnings, environmental blockers, and any unverified data/engine assumptions.
- Do not claim production readiness or security assurance from unit tests, a successful build, or a root endpoint smoke test alone.
