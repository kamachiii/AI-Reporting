-- 056: kolom turunan jumlah baris log turunan pada audit_logs.
-- Tab Panggilan LLM dan Query SQL menghitung total dan memilih halaman dengan membuka JSON ai_json_filter seluruh baris
-- log (belasan KB per log uji); di periode Semua itu sekitar 3 detik untuk 20 ribu log. Dua kolom ini menyimpan
-- berapa baris yang dihasilkan tiap log, sehingga total cukup menjumlahkan kolom dan halaman hanya membuka JSON
-- log yang tampil. Aturannya sama dengan services/audit_log_turunan.py:
--   jumlah_baris_llm : elemen berbentuk objek di stage_timing.llm_call_trace (bukan larik -> 0).
--   jumlah_baris_sql : elemen objek di sql_attempts bila larik itu tidak kosong; bila kosong atau bukan larik,
--                      1 baris tunggal jika generated_sql berisi teks, selain itu 0.
-- STORED menulis ulang tabel dan menahan kunci eksklusif sebentar saat diterapkan (satu kali untuk kedua kolom);
-- baris baru terisi otomatis.
ALTER TABLE audit_logs
    ADD COLUMN IF NOT EXISTS jumlah_baris_llm INTEGER
        GENERATED ALWAYS AS (
            CASE WHEN jsonb_typeof(ai_json_filter->'stage_timing'->'llm_call_trace') = 'array'
                 THEN jsonb_array_length(jsonb_path_query_array(
                          ai_json_filter->'stage_timing'->'llm_call_trace', 'strict $[*] ? (@.type() == "object")'))
                 ELSE 0 END
        ) STORED,
    ADD COLUMN IF NOT EXISTS jumlah_baris_sql INTEGER
        GENERATED ALWAYS AS (
            CASE WHEN jsonb_typeof(ai_json_filter->'sql_attempts') = 'array'
                      AND jsonb_array_length(ai_json_filter->'sql_attempts') > 0
                 THEN jsonb_array_length(jsonb_path_query_array(
                          ai_json_filter->'sql_attempts', 'strict $[*] ? (@.type() == "object")'))
                 WHEN NULLIF(btrim(generated_sql), '') IS NOT NULL THEN 1
                 ELSE 0 END
        ) STORED;
