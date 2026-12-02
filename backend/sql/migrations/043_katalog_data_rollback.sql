-- Rollback 043: hapus katalog data buatan admin (deskripsi objek, dataset, metrik, riwayat versi).
-- Data definisi ikut hilang. Cadangkan tabelnya dulu bila sudah berisi.
DROP TABLE IF EXISTS katalog_versi;
DROP TABLE IF EXISTS metrik;
DROP TABLE IF EXISTS dataset;
DROP TABLE IF EXISTS objek_deskripsi;
