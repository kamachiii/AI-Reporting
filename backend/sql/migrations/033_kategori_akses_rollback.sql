-- Rollback manual untuk 033_kategori_akses.sql.
-- TIDAK dijalankan otomatis oleh init_db (file *_rollback.sql selalu di-skip).
-- Urutan: tabel turunan dulu (FK), lalu kolom role_registry, terakhir kategori.
-- Catatan: rollback ini menghapus katalog kategori, pemetaan objek, pemberian
-- kategori ke role, dan status aktivasi per sumber. Data izin lama
-- (role_permissions/role_source_permissions) TIDAK tersentuh.
--
-- platform_admins dan company_admin_assignments SENGAJA TIDAK dihapus:
-- kedua tabel sudah hidup di sistem PKL (migrasi 031/037 di sana) dan bisa
-- berisi data delegasi nyata; migrasi 033 hanya memastikan bentuknya ada.

DROP TABLE IF EXISTS role_kategori;
DROP TABLE IF EXISTS kategori_objek;
DROP TABLE IF EXISTS sumber_kategori_aktif;

DROP INDEX IF EXISTS idx_role_registry_company;
ALTER TABLE role_registry DROP COLUMN IF EXISTS company_code;

DROP TABLE IF EXISTS kategori;
