-- 036: Wilayah admin — satu penugasan, dua tingkat.
--
-- Keputusan pemilik (2026-11-16): admin cabang dan admin perusahaan adalah
-- peran yang SAMA, hanya wilayahnya berbeda.
--   branch_codes kosong  -> admin perusahaan (seluruh cabang perusahaannya)
--   branch_codes terisi  -> admin cabang (tepat cabang-cabang itu)
-- Tanpa tabel baru: satu mekanisme untuk dua tingkat, satu guard, tidak ada
-- tabel kedua yang harus disinkronkan.
--
-- Baris yang sudah ada (mis. adminOp di LCL) otomatis menjadi admin perusahaan
-- karena DEFAULT '{}' berarti "semua cabang".

ALTER TABLE company_admin_assignments
    ADD COLUMN IF NOT EXISTS branch_codes text[] NOT NULL DEFAULT '{}';

COMMENT ON COLUMN company_admin_assignments.branch_codes IS
    'Wilayah admin. Kosong = seluruh cabang perusahaan (admin perusahaan); '
    'terisi = hanya cabang-cabang itu (admin cabang). Kode cabang wajib milik '
    'company_code baris ini.';

-- Kode cabang harus milik perusahaan baris itu. Dicek di aplikasi (butuh
-- subquery ke tabel branches), bukan CHECK, karena CHECK tidak boleh membaca
-- tabel lain. Indeks kecil di bawah hanya membantu pencarian per cabang.
CREATE INDEX IF NOT EXISTS idx_company_admin_branches
    ON company_admin_assignments USING GIN (branch_codes);
