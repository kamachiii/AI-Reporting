-- 039: kasus eval lanjutan, klarifikasi, dan penolakan.
--
-- Golden set hanya memuat satu pertanyaan per kasus dengan satu SQL acuan, sehingga
-- tidak dapat mengukur pertanyaan lanjutan (cakupan yang diwarisi), permintaan yang
-- seharusnya dijawab dengan klarifikasi, atau permintaan yang seharusnya ditolak.
--
-- jenis_harapan: data (bawaan, dinilai dengan sql_harapan), klarifikasi (AI harus
-- bertanya balik), atau penolakan (AI harus menolak). Untuk dua jenis terakhir
-- sql_harapan boleh kosong.
-- giliran_awal: daftar pertanyaan (JSON array teks) yang dijalankan lebih dulu dalam
-- percakapan yang sama. Hanya pertanyaan pada kolom pertanyaan yang dinilai.
--
-- Hanya menambah kolom dengan nilai bawaan, jadi kasus lama tetap berjalan seperti
-- sebelumnya. Rollback manual tersedia di 039_eval_lanjutan_rollback.sql.

ALTER TABLE eval_cases
    ADD COLUMN IF NOT EXISTS jenis_harapan VARCHAR(20) NOT NULL DEFAULT 'data'
        CHECK (jenis_harapan IN ('data', 'klarifikasi', 'penolakan'));

ALTER TABLE eval_cases
    ADD COLUMN IF NOT EXISTS giliran_awal JSONB;
