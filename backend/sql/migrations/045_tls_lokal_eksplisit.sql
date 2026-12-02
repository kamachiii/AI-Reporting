-- 045: TLS PostgreSQL kini selalu mengikuti tls_mode (default verify), juga untuk connection_options kosong (review 1.13).
-- Koneksi ke host lokal (docker di mesin yang sama) yang opsinya masih kosong diberi tls_mode disable secara eksplisit
-- agar tetap tersambung. Koneksi remote dengan opsi kosong sengaja TIDAK diubah: kini wajib verifikasi sertifikat.
-- Admin perlu memilih mode Require atau Verify (dengan CA) untuk server remote yang belum punya sertifikat tepercaya.
UPDATE db_connections
SET connection_options = '{"tls_mode": "disable", "ca_file": null, "server_hostname": null}'::jsonb
WHERE (connection_options IS NULL OR connection_options = '{}'::jsonb)
  AND lower(db_host) IN ('localhost', '127.0.0.1', '::1', 'host.docker.internal')
