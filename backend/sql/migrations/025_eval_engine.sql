-- 025: Identify the engine used by each evaluation snapshot.
-- Existing snapshots remain NULL and are reported as legacy by the API.

ALTER TABLE eval_runs
    ADD COLUMN IF NOT EXISTS engine VARCHAR(20);
