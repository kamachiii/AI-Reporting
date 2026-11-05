-- Rollback 025: Remove evaluation engine metadata.

ALTER TABLE eval_runs
    DROP COLUMN IF EXISTS engine;
