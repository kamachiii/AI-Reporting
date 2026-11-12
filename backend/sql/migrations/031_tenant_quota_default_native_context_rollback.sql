-- Rollback migrasi 031: kembalikan default kolom ke nilai lama.
-- Nilai kuota tenant yang sudah dinaikkan sengaja TIDAK diturunkan otomatis
-- agar penurunan default tidak memutus layanan yang sedang berjalan.
ALTER TABLE tenants ALTER COLUMN daily_token_quota SET DEFAULT 50000;
