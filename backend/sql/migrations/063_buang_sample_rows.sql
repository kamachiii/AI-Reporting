-- 063: buang `sample_rows` (contoh baris data asli tenant) dari snapshot skema `tenants.schema_config_json`.
-- Introspeksi dulu menyalin 2 baris `SELECT *` per tabel ke DB inti, di luar verifier dan tanpa kontrol akses per role.
-- Tidak ada kode yang membaca kolom itu, dan kodenya sudah berhenti mengisinya. Kunci `sample_rows` tetap ada sebagai
-- daftar kosong agar bentuk snapshot tidak berubah. Hanya tabel yang benar-benar memuat contoh yang disentuh.
-- Efek samping: md5 snapshot (`kesiapan.revisi`) berubah sekali, sehingga cache kesiapan dihitung ulang satu kali.
UPDATE tenants t
SET schema_config_json = jsonb_set(
    t.schema_config_json,
    '{tables}',
    (SELECT COALESCE(jsonb_object_agg(e.key,
                CASE WHEN jsonb_typeof(e.value -> 'sample_rows') = 'array'
                          AND jsonb_array_length(e.value -> 'sample_rows') > 0
                     THEN jsonb_set(e.value, '{sample_rows}', '[]'::jsonb)
                     ELSE e.value END), '{}'::jsonb)
       FROM jsonb_each(t.schema_config_json -> 'tables') AS e(key, value)))
WHERE jsonb_typeof(t.schema_config_json -> 'tables') = 'object'
  AND EXISTS (SELECT 1 FROM jsonb_each(t.schema_config_json -> 'tables') AS x(key, value)
               WHERE jsonb_typeof(x.value -> 'sample_rows') = 'array'
                 AND jsonb_array_length(x.value -> 'sample_rows') > 0);
