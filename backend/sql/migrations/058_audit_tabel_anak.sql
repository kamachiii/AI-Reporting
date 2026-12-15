-- 058: tabel anak audit_logs untuk panggilan LLM dan percobaan SQL (Fase B2, tahap perluas).
-- Satu baris per elemen larik JSON log induk: audit_llm_panggilan per elemen llm_call_trace, audit_sql_percobaan per
-- elemen sql_attempts. Kolom elemen menyimpan objek JSON aslinya utuh, kolom lain hanya turunan yang dibutuhkan filter.
-- (audit_id, tab, indeks) adalah kunci: tab menandai asal baris (kosong untuk log biasa, nama tab untuk baris fan-out)
-- dan indeks urutan elemen di larik asalnya. Baris anak ikut terhapus bersama log induknya.
-- Hanya objek baru: audit_logs dan kolom lamanya tidak disentuh, jadi kode lama tetap jalan. Tabel masih kosong sampai
-- skrip backfill dan penulisan kode (B2) mengisinya.
-- pg_trgm dipasang untuk pencarian ILIKE pada provider_model dan sql. Rollback tidak membuang ekstensi karena bisa
-- dipakai objek lain.
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS audit_llm_panggilan (
    audit_id INTEGER NOT NULL REFERENCES audit_logs(id) ON DELETE CASCADE,
    tab TEXT NOT NULL DEFAULT '',
    indeks INTEGER NOT NULL,
    fase TEXT,
    hasil TEXT,
    provider_model TEXT,
    durasi_ms NUMERIC,
    token_prompt BIGINT,
    token_completion BIGINT,
    token_cached BIGINT,
    token_total BIGINT,
    elemen JSONB NOT NULL,
    PRIMARY KEY (audit_id, tab, indeks)
);

CREATE TABLE IF NOT EXISTS audit_sql_percobaan (
    audit_id INTEGER NOT NULL REFERENCES audit_logs(id) ON DELETE CASCADE,
    tab TEXT NOT NULL DEFAULT '',
    indeks INTEGER NOT NULL,
    sql TEXT,
    final_sql TEXT,
    gate TEXT,
    hasil TEXT NOT NULL,
    alasan TEXT,
    meta BOOLEAN NOT NULL DEFAULT false,
    duplikat BOOLEAN NOT NULL DEFAULT false,
    tunggal BOOLEAN NOT NULL DEFAULT false,
    elemen JSONB NOT NULL,
    PRIMARY KEY (audit_id, tab, indeks)
);

CREATE INDEX IF NOT EXISTS idx_audit_llm_panggilan_fase ON audit_llm_panggilan (fase);
CREATE INDEX IF NOT EXISTS idx_audit_llm_panggilan_hasil ON audit_llm_panggilan (hasil);
CREATE INDEX IF NOT EXISTS idx_audit_llm_panggilan_durasi ON audit_llm_panggilan (durasi_ms);
CREATE INDEX IF NOT EXISTS idx_audit_llm_panggilan_provider_model_trgm ON audit_llm_panggilan USING gin (provider_model gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_audit_sql_percobaan_hasil ON audit_sql_percobaan (hasil);
CREATE INDEX IF NOT EXISTS idx_audit_sql_percobaan_gate ON audit_sql_percobaan (gate);
CREATE INDEX IF NOT EXISTS idx_audit_sql_percobaan_sql_trgm ON audit_sql_percobaan USING gin (sql gin_trgm_ops);
