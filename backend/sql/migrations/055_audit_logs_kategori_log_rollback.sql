-- Rollback 055: hapus kolom turunan kategori_log. Tidak ada data hilang; nilainya selalu dapat dihitung ulang dari
-- ai_json_filter. Kode sesudah 055 membaca kolom ini, jadi turunkan kode lebih dulu sebelum rollback.
ALTER TABLE audit_logs DROP COLUMN IF EXISTS kategori_log;
