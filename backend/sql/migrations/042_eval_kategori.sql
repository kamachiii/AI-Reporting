-- 042: kategori kasus uji dan acuan jawaban beberapa blok (fase 1 RANCANGAN-DATASET-DAN-METRIK).
-- kategori dipakai untuk melaporkan tingkat lulus per jenis pertanyaan.
-- sql_harapan_blok berisi daftar SQL acuan bila jawaban yang benar terdiri dari beberapa blok hasil.
-- Kolom boleh kosong supaya kasus lama tetap berlaku tanpa diubah.

ALTER TABLE eval_cases
    ADD COLUMN IF NOT EXISTS kategori VARCHAR(30);

ALTER TABLE eval_cases
    ADD COLUMN IF NOT EXISTS sql_harapan_blok JSONB;
