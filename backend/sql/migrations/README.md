# Core PostgreSQL migrations

This directory contains incremental core-database SQL plus manual rollback references. The base schema is separate: `../1_SCHEMA_BASE.sql`.

## How the runner behaves

`backend/init_db.py` ensures the base schema, then sorts `.sql` filenames, skips filenames already recorded in `_migrations`, ignores files ending in `_rollback.sql`, and applies each remaining file transactionally while recording its filename. SQL statements are split on semicolons; avoid semicolons inside comments/literals unless the runner is changed and tested.

This is not a safe inspection command. `init_db.py` requires a non-empty Docker `pg_dump` before migrating. `ALLOW_DB_MIGRATION_WITHOUT_BACKUP=true` bypasses that protection and is only appropriate for a disposable database. Backup rotation is disabled unless `ROTATE_DB_BACKUPS=true`; enabling it deletes SQL backups beyond the latest three. On an empty users table, bootstrap seeding requires separate `BOOTSTRAP_ADMIN_PASSWORD` and `BOOTSTRAP_USER_PASSWORD` values; each must be at least 16 characters and at most 72 UTF-8 bytes. Do not use it against an important database merely to inspect status. Test application and re-application on a disposable PostgreSQL database.

Rollback files are not executed by the runner. Review each rollback before relying on it; some changes involve data and are not automatically reversible.

## Current migration sequence

The current main files are 001–015 and 017–024. There is no 016 file in this directory; the gap is not, by itself, evidence of a runner failure because the runner tracks filenames. Migrations 023–024 add tenant AI USD quota windows and subscription controls; their presence here does not mean they have been applied to a database.

| Migration | Purpose |
| --- | --- |
| 001 | User active-state field |
| 002 | Nullable audit-log user reference |
| 003 | Database connection registry |
| 004 | Admin role semantics and global scope |
| 005 | Knowledge base schema |
| 006 | SQL memory |
| 007 | SQL memory summaries |
| 008 | Tenant chat tier 2 |
| 009–010 | Evaluation cases and runs |
| 011 | Global KB and few-shot support |
| 012 | Tenant chat mode |
| 013 | pgvector setup; requires compatible PostgreSQL/pgvector support |
| 014 | Tenant narration mode |
| 015 | Promotion KB |
| 017 | RBAC |
| 018 | KB/thesaurus sanitization; inspect rollback carefully because deleted data is not necessarily restored |
| 019 | Vanna conversation state |
| 020 | Chat templates and usage |
| 021 | Template period/cache support |
| 022 | Database engine support |
| 023 | Tenant daily USD quota |
| 024 | Tenant AI quota windows and subscription state |

## Historical migration-record discrepancy

During the local audit on 2026-10-27, the connected core database reported all 21 main migration files currently present as applied, plus an applied `_migrations` record for `019_reseed_kb_vector_basi.sql`. That historical SQL file is absent from this active directory but exists in Git history. It deletes KB rows by ID; its rollback is documentation/manual recovery, not an automatic restoration. Do not put the old file back into the auto-run directory or execute it again without reviewing the target and approving a safe recovery plan. Re-check both the directory and live `_migrations` table before any future deployment; this note is a dated observation, not a permanent status assertion.

The historical migration required re-injecting corrected thesaurus rules. A non-zero count of current `domain_thesaurus` rows is not proof that all content, scope, embeddings, or business definitions are correct; validate those separately against approved source definitions.
