-- Rollback 035: hak kategori kembali hanya berupa izin (tanpa tolak).
-- PERINGATAN: baris efek tolak DIHAPUS, sehingga kategori yang dicabut per cabang kembali diizinkan oleh baris
-- perusahaan. Tinjau dulu: SELECT * FROM role_kategori WHERE efek = 'tolak'
DELETE FROM role_kategori WHERE efek = 'tolak';
DROP INDEX IF EXISTS idx_role_kategori_efek;
DROP INDEX IF EXISTS uq_role_kategori;
ALTER TABLE role_kategori DROP CONSTRAINT IF EXISTS role_kategori_efek_check;
ALTER TABLE role_kategori DROP COLUMN IF EXISTS efek;
CREATE UNIQUE INDEX IF NOT EXISTS uq_role_kategori
    ON role_kategori (role, company_code, coalesce(branch_code, '*'), kategori_id);
