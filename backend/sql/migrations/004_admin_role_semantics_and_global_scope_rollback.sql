-- Rollback 004: hanya indeks global tunggal yang dapat dilepas.
-- Bagian data TIDAK dapat dibalik otomatis: penugasan cabang admin yang dihapus dan konfigurasi AI global
-- yang dipindah ke tenant tidak tercatat nilai lamanya. Pulihkan dari backup bila diperlukan.
DROP INDEX IF EXISTS uq_ai_configs_global;
