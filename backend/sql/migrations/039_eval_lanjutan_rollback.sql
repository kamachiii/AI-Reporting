-- 039 rollback manual: membatalkan 039_eval_lanjutan.sql.
-- Menghapus kolom berarti kehilangan jenis harapan dan giliran awal kasus lanjutan.
-- Kasus bukan-data (klarifikasi, penolakan) sebaiknya dihapus dulu karena sql_harapan
-- kosong akan gagal diverifikasi oleh runner versi lama.

ALTER TABLE eval_cases
    DROP COLUMN IF EXISTS giliran_awal;

ALTER TABLE eval_cases
    DROP COLUMN IF EXISTS jenis_harapan;
