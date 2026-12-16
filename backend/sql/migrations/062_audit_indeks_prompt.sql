-- 062: indeks trigram untuk pencarian `q` pada audit_logs.prompt_text (ILIKE '%kata%').
-- Kode pencarian (`IndeksQ` di app/services/audit_log_filter.py) memecah `q` per cabang menjadi kumpulan id log; cabang
-- prompt_text memakai indeks ini. Kolomnya polos (bukan COALESCE) karena kuerinya `prompt_text ILIKE`, dan NULL tidak
-- pernah cocok. Kode tetap benar tanpa indeks ini (hanya lebih lambat), jadi urutan penerapan kode dan migrasi bebas.
-- pg_trgm sudah dipasang migrasi 059. Membangun indeks menahan penulisan ke audit_logs selama beberapa detik (puluhan
-- ribu baris); itu sebabnya tidak memakai CONCURRENTLY: runner menjalankan migrasi dalam transaksi.
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX IF NOT EXISTS idx_audit_logs_prompt_trgm ON audit_logs USING gin (prompt_text gin_trgm_ops);
