-- Rollback 051: aplikasi kembali memakai Asia/Jakarta untuk semua tenant (kode membaca kolom secara opsional).
ALTER TABLE tenants DROP COLUMN IF EXISTS zona_waktu_data
