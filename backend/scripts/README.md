# Backend scripts index

This directory contains tools for fixture setup, diagnosis, database/KB administration, and end-to-end verification. They are not a single test suite. **A `verify_` prefix does not guarantee read-only behavior.** Inspect the script, target, required environment, output path, and cleanup before running it.

## Local matrix helpers

- `accuracy_matrix_cases.py` — accuracy cases/oracles.
- `accuracy_matrix_validation.py` — compare candidate results against the matrix contract.

## Provisioning, registration, and fixture changes

These can create or alter databases, tables, indexes, users, permissions, tenants, or registry rows. Use only against an explicitly confirmed disposable fixture.

- `extend_accuracy_fixture.py`
- `extend_multidb_fixture_indexes.py`
- `provision_clickhouse_fixture.py`
- `provision_multidb_fixture.py`
- `register_clickhouse_fixture.py`
- `register_multidb_browser_users.py`
- `register_multidb_fixture.py`

## Reader, registry, and KB administration

These may alter database permissions, connection registry, tenant settings, or KB contents. Check flags and preview/apply behavior in the source before use.

- `configure_otobitz_registry.py`
- `curate_otobitz_kb.py`
- `prepare_clickhouse_demo_reader.py`
- `prepare_otobitz_reader.py`

## Diagnostics

These require the relevant source/database configuration. Some write reports under `output/`, even if their database queries are read-only.

- `diagnose_fixture_sqlserver_metadata.py`
- `diagnose_otobitz_catalog.py`
- `diagnose_otobitz_latency.py`

## Source, fixture, permission, and registry verification

Confirm the target and inspect for writes before running. In particular, registry and fixture checks may apply migrations or write output.

- `verify_accuracy_sources.py`
- `verify_chart_191_source.py`
- `verify_clickhouse_fixture.py`
- `verify_multidb_fixture.py`
- `verify_multidb_namespaces.py`
- `verify_multidb_registry.py`
- `verify_multidb_security.py`
- `verify_sqlserver_fixture_permissions.py`
- `verify_sqlserver_object_permission.py`
- `verify_otobitz_introspection.py`
- `verify_otobitz_reader.py`
- `verify_otobitz_service.py`
- `verify_otobitz_presentation.py`

## AI, chat, history, and accuracy end-to-end checks

These may call the live API/provider, create conversations or audit/history records, consume quota, and write/overwrite artifacts. Run only with explicit approval, a sandbox tenant/provider, and a reviewed output location.

- `smoke_chat.py` — **checklist regresi cepat** untuk jalur chat: dua putaran (tahun dasar → "Kalau tahun X?"), angka dibandingkan dengan ground truth (query SQL langsung bila `SMOKE_TENANT_DSN` diisi, konstanta dataset demo bila tidak), ringkasan lintas-putaran tidak ditolak, dan audit dicek bila `SMOKE_CORE_DSN` diisi. Autentikasi lewat `SMOKE_USERNAME`/`SMOKE_PASSWORD`, atau `--token`/`SMOKE_TOKEN` untuk CI. `--matriks-frasa` mengulang skenario dengan beberapa frasa lanjutan (`--frasa "Kalau {tahun}?,Kalau {tahun} bagaimana?"`), tiap frasa memakai percakapan baru — ini menangkap bug guard yang hanya muncul pada bentuk pertanyaan tertentu (mis. jawaban rincian per bulan). `--abaikan-ringkasan` memisahkan kegagalan kualitas model dari kegagalan wiring.
- `verify_accuracy_ai.py`
- `verify_multidb_ai.py`
- `verify_multidb_fanout_ai.py`
- `verify_multidb_history.py`
- `verify_multidomain_years.py`
- `verify_otobitz_chat.py`
- `verify_otobitz_curated_kb.py`
- `verify_otobitz_followup.py`
- `verify_otobitz_latency_followup.py`
- `verify_otobitz_model_history.py`

## Related launchers and demos

- [`../../scripts/Start-Demo-ClickHouse.ps1`](../../scripts/Start-Demo-ClickHouse.ps1) — starts local demo processes/containers and writes logs.
- [`../../scripts/Start-SqlServer2022-Test.ps1`](../../scripts/Start-SqlServer2022-Test.ps1) — Docker-based SQL Server fixture; requires its local fixture configuration and explicit license acceptance.
- [`../../scripts/Prepare-Otobitz-ReadOnly.sql`](../../scripts/Prepare-Otobitz-ReadOnly.sql) — despite the name, creates/configures users and permissions; do not re-apply without checking the target and approval.
- [`../../docs/DEMO-CLICKHOUSE.md`](../../docs/DEMO-CLICKHOUSE.md) and [`../../docs/DUKUNGAN-MULTI-DATABASE.md`](../../docs/DUKUNGAN-MULTI-DATABASE.md) — current-oriented demo and engine references; verify their dates and prerequisites before use.

## Running policy

- First inspect the script's imports, `main`/entry point, argparse flags, HTTP requests, SQL writes, and output files.
- Do not assume `--help`, `verify`, `diagnose`, or `read-only` is side-effect free without checking the code path.
- Never print `.env`, database passwords, tokens, or business row contents in logs.
- Prefer unit tests for routine changes. For live fixture tests, use disposable databases and unique test identities, and verify cleanup even when setup fails partway through.
