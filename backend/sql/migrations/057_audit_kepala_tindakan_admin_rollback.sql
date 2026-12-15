-- Rollback 057: buang tabel tindakan admin, indeks, dan enam kolom kepala audit_logs.
-- Isinya turunan: bisa dihitung ulang dari ai_json_filter dan kolom lama, jadi tidak ada data sumber yang hilang.
-- Kode sesudah 057 menulis kolom ini, jadi turunkan kode lebih dulu. Tabel anak dibuang sebelum audit_logs diubah.
DROP INDEX IF EXISTS idx_audit_tindakan_admin_aksi;
DROP TABLE IF EXISTS audit_tindakan_admin;
DROP INDEX IF EXISTS idx_audit_logs_kelas_created;
DROP INDEX IF EXISTS idx_audit_logs_kategori_created;
DROP INDEX IF EXISTS idx_audit_logs_provider;
ALTER TABLE audit_logs
    DROP COLUMN IF EXISTS kategori,
    DROP COLUMN IF EXISTS kelas,
    DROP COLUMN IF EXISTS provider,
    DROP COLUMN IF EXISTS model,
    DROP COLUMN IF EXISTS jalur_jawaban,
    DROP COLUMN IF EXISTS hasil;
