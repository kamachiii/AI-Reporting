-- Rollback 058: buang kedua tabel anak beserta indeksnya.
-- Isinya turunan dari llm_call_trace dan sql_attempts di audit_logs (kolom itu tidak disentuh 058), jadi tidak ada
-- data sumber yang hilang dan skrip backfill dapat mengisinya ulang. Ekstensi pg_trgm sengaja dibiarkan terpasang.
-- Kode sesudah 058 menulis tabel ini, jadi turunkan kode lebih dulu.
DROP INDEX IF EXISTS idx_audit_llm_panggilan_fase;
DROP INDEX IF EXISTS idx_audit_llm_panggilan_hasil;
DROP INDEX IF EXISTS idx_audit_llm_panggilan_durasi;
DROP INDEX IF EXISTS idx_audit_llm_panggilan_provider_model_trgm;
DROP INDEX IF EXISTS idx_audit_sql_percobaan_hasil;
DROP INDEX IF EXISTS idx_audit_sql_percobaan_gate;
DROP INDEX IF EXISTS idx_audit_sql_percobaan_sql_trgm;
DROP TABLE IF EXISTS audit_llm_panggilan;
DROP TABLE IF EXISTS audit_sql_percobaan;
