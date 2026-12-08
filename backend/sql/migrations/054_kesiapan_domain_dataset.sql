-- 054: kesiapan per domain (Fase 2.5-2.6).
-- dataset.domain     : domain kesiapan yang diwakili dataset (NULL = tidak dihitung untuk kesiapan).
-- dataset.sidik_tipe : tipe kolom yang dipakai dataset saat terakhir diterima admin; tipe berubah -> Sebagian.
-- kesiapan_domain.revisi_skema/revisi_katalog: sidik saat status dihitung, untuk tahu kapan perlu dihitung ulang.
ALTER TABLE dataset ADD COLUMN IF NOT EXISTS domain VARCHAR(40)
    CHECK (domain IS NULL OR domain IN ('penjualan_unit', 'pembelian', 'servis', 'stok'));
ALTER TABLE dataset ADD COLUMN IF NOT EXISTS sidik_tipe JSONB;
ALTER TABLE kesiapan_domain ADD COLUMN IF NOT EXISTS revisi_skema VARCHAR(64);
ALTER TABLE kesiapan_domain ADD COLUMN IF NOT EXISTS revisi_katalog VARCHAR(64);
