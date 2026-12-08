-- Rollback 053: hapus kolom bukti dan dibuat_oleh relasi dataset.
ALTER TABLE relasi_dataset DROP COLUMN IF EXISTS dibuat_oleh;
ALTER TABLE relasi_dataset DROP COLUMN IF EXISTS bukti;
