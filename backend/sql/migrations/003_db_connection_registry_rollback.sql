-- Rollback 003: kredensial kembali disimpan per baris tenants, registry db_connections dihapus.
-- Jalankan setelah rollback 046 (FK tenants.db_connection_id) dan migrasi lain yang merujuk db_connections
-- (043 katalog, 044 soft delete). Kolom tambahan db_connections (engine, skema, opsi TLS) hilang.
ALTER TABLE tenants ADD COLUMN IF NOT EXISTS db_host VARCHAR(255);
ALTER TABLE tenants ADD COLUMN IF NOT EXISTS db_port INTEGER;
ALTER TABLE tenants ADD COLUMN IF NOT EXISTS db_name VARCHAR(100);
ALTER TABLE tenants ADD COLUMN IF NOT EXISTS db_username VARCHAR(100);
ALTER TABLE tenants ADD COLUMN IF NOT EXISTS db_password TEXT;
UPDATE tenants t SET db_host = dc.db_host, db_port = dc.db_port, db_name = dc.db_name,
    db_username = dc.db_username, db_password = dc.db_password
FROM db_connections dc WHERE dc.id = t.db_connection_id;
ALTER TABLE tenants DROP COLUMN IF EXISTS db_connection_id;
DROP TABLE IF EXISTS db_connections;
