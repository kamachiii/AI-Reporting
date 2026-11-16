-- Rollback 036: hapus kolom wilayah admin.
--
-- Aman dijalankan: kolom ini hanya MEMPERSEMPIT wewenang admin perusahaan.
-- Setelah dihapus, semua admin perusahaan kembali ke seluruh cabang
-- perusahaannya (perilaku sebelum 036). Karena itu rollback ini melonggarkan
-- akses admin cabang menjadi admin perusahaan, bukan sebaliknya.

DROP INDEX IF EXISTS idx_company_admin_branches;
ALTER TABLE company_admin_assignments DROP COLUMN IF EXISTS branch_codes;
