-- 038: catat token tulis-cache per panggilan AI.
--
-- Anthropic menagih penulisan cache 1,25x tarif input, tetapi jumlah token yang
-- ditulis belum disimpan: hanya token yang dibaca dari cache (cached_input_tokens).
-- Akibatnya biaya panggilan dingin tidak bisa dicocokkan dengan angka token di
-- tabel ini. Kolom baru nullable: NULL berarti laporan provider tidak konsisten
-- atau panggilan lama sebelum migrasi ini, 0 berarti provider tidak menulis cache.
--
-- Hanya menambah kolom tanpa nilai bawaan, jadi tidak menulis ulang tabel.
-- Rollback manual tersedia di 038_cache_tulis_usage_rollback.sql.

ALTER TABLE ai_usage_calls
    ADD COLUMN IF NOT EXISTS cache_write_input_tokens BIGINT;
