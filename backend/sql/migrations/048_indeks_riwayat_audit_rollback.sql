-- Rollback 048: lepas indeks riwayat chat dan audit. Data tidak berubah.
DROP INDEX IF EXISTS idx_audit_logs_pengguna;
DROP INDEX IF EXISTS idx_audit_logs_cabang_waktu;
DROP INDEX IF EXISTS idx_audit_logs_waktu;
DROP INDEX IF EXISTS idx_conversations_pemilik;
DROP INDEX IF EXISTS idx_messages_percakapan;
