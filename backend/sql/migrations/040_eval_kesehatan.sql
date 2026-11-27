-- 040: status kesehatan run eval.
--
-- Run eval yang tercemar gangguan provider (kegagalan layanan AI atau kegagalan generasi
-- massal) tampak seperti akurasi rendah padahal bukan. Kolom kesehatan menyimpan penilaian
-- app/services/eval_runner.nilai_kesehatan_run saat run disimpan: sah, perhatian, diragukan,
-- atau tidak_sah. Run lama dibiarkan NULL (belum dinilai) dan tidak dihitung ulang.
--
-- Hanya menambah kolom boleh-kosong, jadi kode lama tetap berjalan. Rollback manual tersedia
-- di 040_eval_kesehatan_rollback.sql.

ALTER TABLE eval_runs
    ADD COLUMN IF NOT EXISTS kesehatan VARCHAR(20)
        CHECK (kesehatan IS NULL OR kesehatan IN ('sah', 'perhatian', 'diragukan', 'tidak_sah'));
