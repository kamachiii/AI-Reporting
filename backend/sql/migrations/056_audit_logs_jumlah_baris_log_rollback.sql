-- Rollback 056: hapus dua kolom turunan jumlah baris log. Tidak ada data hilang; nilainya selalu dapat dihitung
-- ulang dari ai_json_filter dan generated_sql. Kode sesudah 056 membaca kolom ini, jadi turunkan kode lebih dulu.
ALTER TABLE audit_logs DROP COLUMN IF EXISTS jumlah_baris_llm, DROP COLUMN IF EXISTS jumlah_baris_sql;
