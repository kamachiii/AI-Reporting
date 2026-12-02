-- 042 rollback manual: membatalkan 042_eval_kategori.sql.
-- Menghapus kolom berarti kehilangan kategori kasus dan acuan beberapa blok.

ALTER TABLE eval_cases
    DROP COLUMN IF EXISTS sql_harapan_blok;

ALTER TABLE eval_cases
    DROP COLUMN IF EXISTS kategori;
