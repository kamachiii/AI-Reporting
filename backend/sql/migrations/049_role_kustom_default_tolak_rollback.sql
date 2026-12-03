-- Rollback 049: hapus hanya aturan isian migrasi 049 lalu kolom penandanya.
-- Kode lama memperlakukan pasangan tanpa aturan sebagai semua tabel, jadi akses kembali seperti sebelumnya.
-- Aturan yang sudah diubah admin setelah migrasi (penanda FALSE) tetap dipertahankan.

DELETE FROM role_source_permissions WHERE diisi_migrasi_049 = TRUE;

ALTER TABLE role_source_permissions DROP COLUMN IF EXISTS diisi_migrasi_049;
