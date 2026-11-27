-- 041: penguji sebenarnya pada run eval.
--
-- Kolom dijalankan_oleh mencatat siapa yang memicu run: untuk run dari CLI itu penguji, tetapi
-- untuk run dari halaman admin itu admin yang menekan tombol. Hasil eval bergantung pada penguji
-- karena cakupan role berbeda, jadi penguji perlu tercatat terpisah agar run dapat dibandingkan
-- dan penguji bawaan di dialog Jalankan tidak bergeser ke akun admin.
--
-- Run lama dibiarkan NULL (tampilan memakai dijalankan_oleh). Hanya menambah kolom boleh-kosong,
-- jadi kode lama tetap berjalan. Rollback manual tersedia di 041_eval_penguji_rollback.sql.

ALTER TABLE eval_runs
    ADD COLUMN IF NOT EXISTS penguji VARCHAR(100);
