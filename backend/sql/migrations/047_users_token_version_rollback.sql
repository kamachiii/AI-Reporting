-- Rollback 047: kembalikan juga kode yang membaca users.token_version sebelum menjalankan ini.
ALTER TABLE users DROP COLUMN IF EXISTS token_version;
