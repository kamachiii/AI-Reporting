-- Rollback 063: tidak ada yang dipulihkan. Contoh baris yang dibuang adalah salinan data tenant yang sengaja
-- tidak disimpan lagi, dan tidak ada pencadangan terpisah untuknya. Isi ulang hanya lewat introspeksi ulang dari kode
-- lama (tidak disarankan). Memulihkan dari dump `pg_dump` sebelum migrasi bila memang diperlukan.
SELECT 1;
