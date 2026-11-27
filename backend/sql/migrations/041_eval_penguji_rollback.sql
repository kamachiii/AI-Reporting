-- 041 rollback manual: membatalkan 041_eval_penguji.sql.
-- Menghapus kolom berarti kehilangan catatan penguji pada run yang sudah tersimpan.

ALTER TABLE eval_runs
    DROP COLUMN IF EXISTS penguji;
