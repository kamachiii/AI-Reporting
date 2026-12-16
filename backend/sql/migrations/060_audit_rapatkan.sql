-- 060: merapatkan audit_logs (Fase B, tahap penutup). Kolom kepala 057 menjadi wajib terisi dan bernilai sah, kolom turunan
-- 055/056 dibuang karena pembacanya sudah memakai kolom kepala dan tabel anak 059.
-- Penjaga di awal menolak migrasi (galat, semua berubah kembali) bila datanya belum siap: ada baris tanpa kategori/kelas/hasil,
-- nilai kelas/hasil di luar himpunan sah, atau log yang jumlah baris anaknya (tab '') berbeda dari kolom turunan 056.
-- Jalan keluarnya satu: jalankan `scripts/isi_audit_log.py` sampai semua sisanya 0, lalu ulangi init_db.py.
-- provider, model, dan jalur_jawaban sengaja tetap boleh NULL (log tanpa panggilan model).
DO $$
DECLARE
    n BIGINT;
BEGIN
    SELECT count(*) INTO n FROM audit_logs WHERE kategori IS NULL OR kelas IS NULL OR hasil IS NULL;
    IF n > 0 THEN
        RAISE EXCEPTION 'Migrasi 060 ditolak: % baris audit_logs belum punya kolom kepala (kategori/kelas/hasil). Jalankan scripts/isi_audit_log.py sampai semua sisanya 0, lalu ulangi init_db.py.', n;
    END IF;

    SELECT count(*) INTO n FROM audit_logs
    WHERE kelas NOT IN ('pengguna', 'uji', 'admin') OR hasil NOT IN ('success', 'partial', 'error', 'rejected', 'other');
    IF n > 0 THEN
        RAISE EXCEPTION 'Migrasi 060 ditolak: % baris audit_logs punya kelas atau hasil di luar himpunan sah (kelas: pengguna/uji/admin; hasil: success/partial/error/rejected/other).', n;
    END IF;

    SELECT count(*) INTO n FROM audit_logs a
    WHERE a.jumlah_baris_llm IS DISTINCT FROM
              (SELECT count(*) FROM audit_llm_panggilan p WHERE p.audit_id = a.id AND p.tab = '')
       OR a.jumlah_baris_sql IS DISTINCT FROM
              (SELECT count(*) FROM audit_sql_percobaan p WHERE p.audit_id = a.id AND p.tab = '');
    IF n > 0 THEN
        RAISE EXCEPTION 'Migrasi 060 ditolak: % log punya baris anak (tab kosong) yang tidak sama dengan jumlah baris 056. Jalankan scripts/isi_audit_log.py sampai sisa anak_kurang 0, lalu ulangi init_db.py.', n;
    END IF;
END
$$;

ALTER TABLE audit_logs
    ALTER COLUMN kategori SET NOT NULL,
    ALTER COLUMN kelas SET NOT NULL,
    ALTER COLUMN hasil SET NOT NULL;

ALTER TABLE audit_logs
    ADD CONSTRAINT audit_logs_kelas_cek CHECK (kelas IN ('pengguna', 'uji', 'admin')),
    ADD CONSTRAINT audit_logs_hasil_cek CHECK (hasil IN ('success', 'partial', 'error', 'rejected', 'other'));

ALTER TABLE audit_logs
    DROP COLUMN IF EXISTS kategori_log,
    DROP COLUMN IF EXISTS jumlah_baris_llm,
    DROP COLUMN IF EXISTS jumlah_baris_sql;
