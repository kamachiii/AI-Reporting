-- 040 rollback manual: membatalkan 040_eval_kesehatan.sql.
-- Menghapus kolom berarti kehilangan status kesehatan run yang sudah tersimpan.

ALTER TABLE eval_runs
    DROP COLUMN IF EXISTS kesehatan;
