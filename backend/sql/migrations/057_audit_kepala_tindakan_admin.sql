-- 057: kolom kepala audit_logs dan tabel detail tindakan admin (Fase B1, tahap perluas).
-- Enam kolom kepala menyimpan apa yang selama ini diturunkan dari JSON ai_json_filter setiap kali dibaca:
--   kategori      : kategori mentah log (ai_json_filter.category, atau mode).
--   kelas         : pengguna | uji | admin.
--   provider/model: penyedia dan model AI yang menjawab.
--   jalur_jawaban : jalur yang menghasilkan jawaban.
--   hasil         : success | partial | error | rejected | other.
-- Semuanya NULL, tanpa default dan tanpa CHECK, jadi ADD COLUMN hanya mengubah katalog (tabel tidak ditulis ulang)
-- dan kode lama tetap jalan. Isi baris lama diisi skrip backfill; NOT NULL dan CHECK baru dipasang oleh migrasi 059.
-- audit_tindakan_admin memegang detail log admin satu-satu (aksi dan objek); baris ikut terhapus bersama log induknya.
ALTER TABLE audit_logs
    ADD COLUMN IF NOT EXISTS kategori TEXT,
    ADD COLUMN IF NOT EXISTS kelas TEXT,
    ADD COLUMN IF NOT EXISTS provider TEXT,
    ADD COLUMN IF NOT EXISTS model TEXT,
    ADD COLUMN IF NOT EXISTS jalur_jawaban TEXT,
    ADD COLUMN IF NOT EXISTS hasil TEXT;

CREATE TABLE IF NOT EXISTS audit_tindakan_admin (
    audit_id INTEGER PRIMARY KEY REFERENCES audit_logs(id) ON DELETE CASCADE,
    aksi TEXT NOT NULL,
    objek TEXT
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_kelas_created ON audit_logs (kelas, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_kategori_created ON audit_logs (kategori, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_provider ON audit_logs (provider) WHERE provider IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_audit_tindakan_admin_aksi ON audit_tindakan_admin (aksi);
