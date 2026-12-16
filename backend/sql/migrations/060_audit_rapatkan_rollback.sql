-- Rollback 060: lepaskan CHECK dan NOT NULL, lalu pasang kembali tiga kolom turunan dengan ekspresi yang sama persis
-- seperti 055 dan 056 (nilainya dihitung ulang dari ai_json_filter dan generated_sql, jadi tidak ada data yang hilang).
-- Kolom yang dipasang kembali memutar ulang tabel audit_logs satu kali (puluhan ribu baris: beberapa detik).
ALTER TABLE audit_logs
    DROP CONSTRAINT IF EXISTS audit_logs_kelas_cek,
    DROP CONSTRAINT IF EXISTS audit_logs_hasil_cek;

ALTER TABLE audit_logs
    ALTER COLUMN kategori DROP NOT NULL,
    ALTER COLUMN kelas DROP NOT NULL,
    ALTER COLUMN hasil DROP NOT NULL;

ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS kategori_log TEXT
    GENERATED ALWAYS AS (COALESCE(ai_json_filter->>'category', ai_json_filter->>'mode', 'data_query')) STORED;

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
