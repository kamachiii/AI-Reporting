-- 048: indeks untuk riwayat chat dan log audit (review CR-H5). Sebelumnya ketiga tabel hanya punya indeks PK,
-- sehingga daftar percakapan, riwayat pesan, dan filter audit memindai seluruh tabel.
-- Runner berjalan dalam transaksi sehingga CONCURRENTLY tidak dipakai. Di produksi dengan tabel besar, buat dulu
-- indeks yang sama secara manual dengan CREATE INDEX CONCURRENTLY, lalu migrasi ini hanya melewatinya.
CREATE INDEX IF NOT EXISTS idx_messages_percakapan ON messages (conversation_id, id);
CREATE INDEX IF NOT EXISTS idx_conversations_pemilik ON conversations (user_id, branch_code, updated_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_waktu ON audit_logs (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_cabang_waktu ON audit_logs (branch_code, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_pengguna ON audit_logs (user_id, branch_code, id DESC);
