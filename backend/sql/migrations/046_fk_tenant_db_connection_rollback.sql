-- Rollback 046: lepas FK dan indeks tenants.db_connection_id.
DROP INDEX IF EXISTS idx_tenants_db_connection;
ALTER TABLE tenants DROP CONSTRAINT IF EXISTS fk_tenants_db_connection;
