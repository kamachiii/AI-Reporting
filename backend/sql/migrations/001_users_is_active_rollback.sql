-- Rollback 001: hapus users.is_active.
-- PERINGATAN: akun yang sedang dinonaktifkan akan kembali bisa login karena kolomnya hilang.
-- Nonaktifkan akun tersebut dengan cara lain (mis. hapus) sebelum menjalankan ini.
ALTER TABLE users DROP COLUMN IF EXISTS is_active;
