-- 044: memutus koneksi cabang tidak lagi menghapus baris tenants (review 1.5).
-- Baris tenants menyimpan knowledge_base, kuota, dan langganan cabang. Dulu DELETE membuang semuanya
-- tanpa jalan kembali. Kini putus = tandai diputus_pada + nonaktifkan. Hapus permanen hanya oleh admin root.
ALTER TABLE tenants ADD COLUMN IF NOT EXISTS diputus_pada TIMESTAMP WITH TIME ZONE;
ALTER TABLE tenants ADD COLUMN IF NOT EXISTS diputus_oleh INTEGER;
