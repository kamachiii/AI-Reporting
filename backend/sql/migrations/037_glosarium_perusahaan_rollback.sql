-- Rollback 037: hapus lapisan glosarium perusahaan.
DROP INDEX IF EXISTS idx_glosarium_perusahaan_company;
DROP INDEX IF EXISTS uq_glosarium_perusahaan_istilah;
DROP TABLE IF EXISTS glosarium_perusahaan;
