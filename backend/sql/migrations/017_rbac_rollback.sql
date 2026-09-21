-- ============================================================
-- ROLLBACK manual 017_rbac.sql (TIDAK dijalankan otomatis runner).
-- PERINGATAN destruktif: user ber-role bisnis dikembalikan ke 'user'
-- agar constraint lama valid dan seed role_permissions dihapus.
-- Urutan: turunkan role -> kembalikan constraint -> drop tabel.
-- ============================================================

UPDATE users SET role = 'user'
WHERE role NOT IN ('admin', 'user');

ALTER TABLE users DROP CONSTRAINT IF EXISTS check_role;
ALTER TABLE users ADD CONSTRAINT check_role CHECK (role IN ('admin', 'user'));

DROP TABLE IF EXISTS role_permissions;
