-- 035: Hak kategori per cabang boleh MENCABUT (deny), bukan hanya menambah.
--
-- Keputusan pemilik (2026-11-13): cabang boleh mencabut kategori yang sudah
-- diberikan untuk semua cabang. Baris cabang menimpa baris perusahaan.
-- Deny selalu menang (fail-closed), termasuk atas izin yang lebih spesifik.

ALTER TABLE role_kategori
    ADD COLUMN IF NOT EXISTS efek VARCHAR(6) NOT NULL DEFAULT 'izin';

ALTER TABLE role_kategori DROP CONSTRAINT IF EXISTS role_kategori_efek_check;
ALTER TABLE role_kategori
    ADD CONSTRAINT role_kategori_efek_check CHECK (efek IN ('izin', 'tolak'));

DROP INDEX IF EXISTS uq_role_kategori;
CREATE UNIQUE INDEX IF NOT EXISTS uq_role_kategori
    ON role_kategori (role, company_code, coalesce(branch_code, '*'),
                      kategori_id, efek);
CREATE INDEX IF NOT EXISTS idx_role_kategori_efek
    ON role_kategori (role, company_code, efek);