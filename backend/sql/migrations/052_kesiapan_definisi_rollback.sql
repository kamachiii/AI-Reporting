-- Rollback 052: hapus tabel kesiapan definisi dan kolom tenants.kesiapan_wajib.
-- Profil, uji silang, relasi, dan status kesiapan ikut hilang, katalog dataset/metrik (043) tidak tersentuh.
ALTER TABLE tenants DROP COLUMN IF EXISTS kesiapan_wajib;
DROP TABLE IF EXISTS kesiapan_domain;
DROP TABLE IF EXISTS relasi_dataset;
DROP TABLE IF EXISTS uji_silang_dataset;
DROP TABLE IF EXISTS profil_data
