# Core PostgreSQL migrations

This directory contains incremental core-database SQL plus manual rollback references. The base schema is separate: `../1_SCHEMA_BASE.sql`.

## How the runner behaves

`backend/init_db.py` ensures the base schema, then sorts `.sql` filenames, skips filenames already recorded in `_migrations`, ignores files ending in `_rollback.sql`, and applies each remaining file transactionally while recording its filename. SQL statements are split on semicolons; avoid semicolons inside comments/literals unless the runner is changed and tested.

This is not a safe inspection command. `init_db.py` requires a verified `pg_dump` before it applies pending migrations, and skips the backup when nothing is pending. The dump uses PostgreSQL custom format (`-Fc`, compressed, about a tenth of plain SQL) and is accepted only if `pg_restore --list` can read it; it is written to `backend/backups/<db>_<timestamp>.dump` (git-ignored). Rotation is on by default and keeps the latest `BACKUP_KEEP` backups (default 3); `ROTATE_DB_BACKUPS=false` turns it off. `ALLOW_DB_MIGRATION_WITHOUT_BACKUP=true` bypasses the requirement and is only appropriate for a disposable database. Restore with `pg_restore --clean --if-exists -d <db> <file>.dump`, first into a scratch database to check it. On an empty users table, bootstrap seeding requires separate `BOOTSTRAP_ADMIN_PASSWORD` and `BOOTSTRAP_USER_PASSWORD` values; each must be at least 16 characters and at most 72 UTF-8 bytes. Do not use it against an important database merely to inspect status. Test application and re-application on a disposable PostgreSQL database.

Rollback files are not executed by the runner. Review each rollback before relying on it; some changes involve data and are not automatically reversible.

## Current migration sequence

The current main files are 001–015, 017–057, 059, 061 and 062. There is no 016 file in this directory; the gap is not, by itself, evidence of a runner failure because the runner tracks filenames. Migrations 023–024 add tenant AI USD quota windows and subscription controls; 025 identifies Vanna versus legacy evaluation snapshots; 026 adds a deduplicated admin error inbox; 030 adds the role table-policy modes. Their presence here does not mean they have been applied to a database.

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
| 009–010 | Golden-set cases and historical evaluation runs |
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
| 025 | Evaluation engine metadata; existing snapshots remain NULL/legacy |
| 026 | Deduplicated admin error incidents; excludes partial results and stores safe summaries |
| 027 | Dynamic scoped role registry and explicit role table permissions per registered database |
| 028 | Idempotently add missing role registry descriptions to databases where 027 predated that field |
| 029 | Additive per-user, per-company role assignments and explicit configuration state; existing assignments are not copied or changed |
| 030 | Add unrestricted, allow-only, and deny-only table policy modes per role/source; existing non-empty allowlists are unchanged, empty rules become unrestricted per the agreed default |
| 031 | Default tenant quota sized for native-context prompts |
| 032 | Remove the old SQL-memory engine and KB promotion queue |
| 033 | Tiered access categories, object mapping, and per-role category permissions |
| 034 | Category names without emoji |
| 035 | Per-branch category rights may revoke (deny), not only grant |
| 036 | Admin regions: one assignment, two tiers |
| 037 | Company-level glossary shared by all branches |
| 038 | Per-call cache-write token usage |
| 039 | Follow-up eval cases: clarification and refusal |
| 040 | Eval run health status |
| 041 | Actual examiner recorded on eval runs |
| 042 | Eval case categories and multi-block reference answers |
| 043 | Admin-built data catalog (datasets and metrics) |
| 044 | Disconnecting a branch connection no longer deletes `tenants` rows |
| 045 | PostgreSQL TLS always follows `tls_mode` (default verify) |
| 046 | `tenants.db_connection_id` must reference an existing registry entry |
| 047 | Per-account token version (JWT claim `tv`) |
| 048 | Indexes for chat history and audit log |
| 049 | Custom roles with no rule for a source default to deny |
| 050 | Eval runs as background jobs with per-case results |
| 051 | Per-tenant data time zone |
| 052 | Readiness of definitions per data source |
| 053 | Evidence and author of dataset relations |
| 054 | Readiness per domain |
| 055 | Derived column `audit_logs.kategori_log` (log category without opening JSON) |
| 056 | Derived columns `audit_logs.jumlah_baris_llm` / `jumlah_baris_sql` (row counts for the LLM and SQL log tabs) |
| 057 | Header columns `audit_logs.kategori/kelas/provider/model/jalur_jawaban/hasil` (NULL, no default) and table `audit_tindakan_admin` (expand step; NOT NULL/CHECK came in 061) |
| 059 | Child tables `audit_llm_panggilan` / `audit_sql_percobaan` (one row per element of `llm_call_trace` / `sql_attempts`, `ON DELETE CASCADE` to `audit_logs`; installs `pg_trgm` for ILIKE search; expand step, tables start empty) |
| 061 | Tightens `audit_logs` (closing step): `kategori/kelas/hasil` NOT NULL, CHECK on `kelas` and `hasil`, drops derived columns `kategori_log` (055), `jumlah_baris_llm`/`jumlah_baris_sql` (056). A guard at the start raises an error (nothing changes) if any head column is NULL, a value is outside the allowed set, or a log's child rows (`tab=''`) differ from the 056 counts; fix with `scripts/isi_audit_log.py`, then rerun `init_db.py`. Rollback restores the three columns as `GENERATED` with the same expressions |
| 062 | Trigram GIN index `idx_audit_logs_prompt_trgm` on `audit_logs.prompt_text` for the log-tab search `q` (`IndeksQ` in `audit_log_filter.py` splits `q` per branch into a set of log ids so this index is used). Code stays correct without it, only slower. Rollback drops the index |

## Historical migration-record discrepancy

During the local audit on 2026-10-27, the connected core database reported all 21 main migration files currently present as applied, plus an applied `_migrations` record for `019_reseed_kb_vector_basi.sql`. That historical SQL file is absent from this active directory but exists in Git history. It deletes KB rows by ID; its rollback is documentation/manual recovery, not an automatic restoration. Do not put the old file back into the auto-run directory or execute it again without reviewing the target and approving a safe recovery plan. Re-check both the directory and live `_migrations` table before any future deployment; this note is a dated observation, not a permanent status assertion.

The historical migration required re-injecting corrected thesaurus rules. A non-zero count of current `domain_thesaurus` rows is not proof that all content, scope, embeddings, or business definitions are correct; validate those separately against approved source definitions.
