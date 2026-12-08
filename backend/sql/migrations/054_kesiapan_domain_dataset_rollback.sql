-- Rollback 054: hapus kolom domain/sidik dataset dan sidik revisi kesiapan.
ALTER TABLE kesiapan_domain DROP COLUMN IF EXISTS revisi_katalog;
ALTER TABLE kesiapan_domain DROP COLUMN IF EXISTS revisi_skema;
ALTER TABLE dataset DROP COLUMN IF EXISTS sidik_tipe;
ALTER TABLE dataset DROP COLUMN IF EXISTS domain;
