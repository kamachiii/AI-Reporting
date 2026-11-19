-- 037: glosarium tingkat perusahaan (berlaku untuk semua cabangnya).
--
-- Sampai migrasi ini glosarium hanya punya dua lapisan: global (platform) dan
-- per cabang. Istilah yang sama untuk seluruh cabang satu perusahaan harus
-- disalin ke setiap cabang, dan salinannya menyimpang seiring waktu. Tabel ini
-- menjadi lapisan tengah: global < perusahaan < cabang.

CREATE TABLE IF NOT EXISTS glosarium_perusahaan (
    id SERIAL PRIMARY KEY,
    company_code VARCHAR(50) NOT NULL REFERENCES companies(code) ON DELETE CASCADE,
    istilah VARCHAR(120) NOT NULL,
    arti TEXT NOT NULL,
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Satu istilah satu arti per perusahaan; pembandingnya casefold supaya
-- "Piutang" dan "piutang" tidak menjadi dua definisi yang berbeda.
CREATE UNIQUE INDEX IF NOT EXISTS uq_glosarium_perusahaan_istilah
    ON glosarium_perusahaan (company_code, lower(istilah));

CREATE INDEX IF NOT EXISTS idx_glosarium_perusahaan_company
    ON glosarium_perusahaan (company_code);
