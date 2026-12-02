-- Rollback 045: kembalikan opsi kosong untuk koneksi lokal yang diberi disable oleh migrasi 045.
-- Hanya relevan bila kode tenant_pool juga dikembalikan ke perilaku lama (opsi kosong = asyncpg prefer).
UPDATE db_connections SET connection_options = '{}'::jsonb
WHERE connection_options = '{"tls_mode": "disable", "ca_file": null, "server_hostname": null}'::jsonb
  AND db_engine = 'postgresql'
  AND lower(db_host) IN ('localhost', '127.0.0.1', '::1', 'host.docker.internal')
