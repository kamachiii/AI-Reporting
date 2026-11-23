-- 038 rollback manual: membatalkan 038_cache_tulis_usage.sql.
-- Menghapus kolom berarti kehilangan angka token tulis-cache yang sudah tercatat.

ALTER TABLE ai_usage_calls
    DROP COLUMN IF EXISTS cache_write_input_tokens;
