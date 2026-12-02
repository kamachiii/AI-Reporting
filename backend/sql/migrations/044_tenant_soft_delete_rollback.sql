-- Rollback 044: tenant yang berstatus diputus akan terlihat kembali sebagai tenant nonaktif.
-- Hapus dulu baris diputus bila memang ingin perilaku lama (DELETE FROM tenants WHERE diputus_pada IS NOT NULL).
ALTER TABLE tenants DROP COLUMN IF EXISTS diputus_oleh;
ALTER TABLE tenants DROP COLUMN IF EXISTS diputus_pada;
