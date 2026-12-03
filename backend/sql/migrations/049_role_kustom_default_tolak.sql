-- Review 3.19, keputusan K4 (2026-12-02): role kustom tanpa aturan untuk satu sumber
-- sekarang default tolak, menggantikan default lama yang memberi semua tabel.
-- Supaya akses role yang sudah ada tidak berubah diam-diam, setiap pasangan role kustom dan
-- sumber yang belum punya aturan diberi aturan eksplisit 'unrestricted' (perilaku lamanya).
-- Baris isian ditandai agar rollback bisa menghapus tepat baris ini saja.
-- Role dan sumber yang dibuat setelah migrasi ini tidak diisi otomatis, jadi default tolak.

ALTER TABLE role_source_permissions
    ADD COLUMN IF NOT EXISTS diisi_migrasi_049 BOOLEAN NOT NULL DEFAULT FALSE;

INSERT INTO role_source_permissions
    (role, db_connection_id, permission_mode, allowed_tables, denied_tables, denied_columns, diisi_migrasi_049)
SELECT r.role, dc.id, 'unrestricted', '{}', '{}', '{}', TRUE
FROM role_registry r
CROSS JOIN db_connections dc
WHERE r.requires_source_mapping = TRUE
ON CONFLICT (role, db_connection_id) DO NOTHING;
