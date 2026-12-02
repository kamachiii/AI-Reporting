-- 046: tenants.db_connection_id wajib menunjuk entri registry yang ada (review 1.6).
-- Tanpa FK, entri db_connections bisa terhapus lewat jalur selain endpoint admin dan meninggalkan tenant yatim
-- yang gagal saat chat. ON DELETE RESTRICT: registry yang masih dipakai tenant (termasuk tenant diputus) tidak bisa dihapus.
-- Migrasi gagal bila sudah ada tenant yatim. Perbaiki dulu dengan:
-- SELECT t.branch_code FROM tenants t LEFT JOIN db_connections dc ON dc.id = t.db_connection_id WHERE dc.id IS NULL
ALTER TABLE tenants DROP CONSTRAINT IF EXISTS fk_tenants_db_connection;
ALTER TABLE tenants ADD CONSTRAINT fk_tenants_db_connection
    FOREIGN KEY (db_connection_id) REFERENCES db_connections(id) ON DELETE RESTRICT;
CREATE INDEX IF NOT EXISTS idx_tenants_db_connection ON tenants(db_connection_id);
