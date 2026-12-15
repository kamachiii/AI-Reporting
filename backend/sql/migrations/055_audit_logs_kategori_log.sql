-- 055: kolom turunan kategori log pada audit_logs.
-- Kategori (admin, golden_set_eval, data_query, ...) tadinya dihitung dari JSON ai_json_filter di setiap kueri daftar
-- log, sehingga filter Sumber dan kategori membuka JSON seluruh baris (sekitar 1 detik di 20 ribu log). Kolom ini
-- menyimpan hasil ekspresi yang sama, jadi kelas log (pengguna/uji/admin) cukup membaca satu kolom teks pendek.
-- Aturan kelas tetap di kode (services/audit_kelas.py); migrasi ini hanya menyimpan kategorinya.
-- STORED menulis ulang tabel dan menahan kunci eksklusif sebentar saat diterapkan; baris baru terisi otomatis.
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS kategori_log TEXT
    GENERATED ALWAYS AS (COALESCE(ai_json_filter->>'category', ai_json_filter->>'mode', 'data_query')) STORED;
