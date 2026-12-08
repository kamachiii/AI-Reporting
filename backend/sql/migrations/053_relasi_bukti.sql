-- 053: bukti dan pembuat relasi dataset (Fase 2.4).
-- bukti: hitungan baca-saja saat relasi disimpan (baris/kunci asal dan tujuan, baris asal yang cocok).
ALTER TABLE relasi_dataset ADD COLUMN IF NOT EXISTS bukti JSONB;
ALTER TABLE relasi_dataset ADD COLUMN IF NOT EXISTS dibuat_oleh INTEGER REFERENCES users(id) ON DELETE SET NULL;
