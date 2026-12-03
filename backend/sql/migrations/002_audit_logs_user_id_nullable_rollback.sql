-- Rollback 002: audit_logs.user_id kembali NOT NULL.
-- Gagal bila ada log milik user yang sudah dihapus (user_id NULL). FK audit memakai ON DELETE SET NULL,
-- jadi mengembalikan NOT NULL bertentangan dengan FK itu. Hanya untuk database yang belum pernah menghapus user.
ALTER TABLE audit_logs ALTER COLUMN user_id SET NOT NULL;
