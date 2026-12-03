-- Rollback 050: run yang masih berjalan atau terhenti tetap ada sebagai baris biasa tanpa status.
DROP INDEX IF EXISTS uq_eval_runs_satu_berjalan;

ALTER TABLE eval_runs
    DROP COLUMN IF EXISTS selesai_at,
    DROP COLUMN IF EXISTS diperbarui_at,
    DROP COLUMN IF EXISTS alasan_berhenti,
    DROP COLUMN IF EXISTS rencana_total,
    DROP COLUMN IF EXISTS status;
