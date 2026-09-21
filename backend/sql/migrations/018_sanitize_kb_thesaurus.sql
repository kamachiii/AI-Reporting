-- ============================================================
-- 018: Pembersihan Data Pelatihan KB dan Imunisasi Thesaurus
-- Rujukan: Audit Komprehensif Hari-1 Task 1
--
-- 1. Perbaiki entri ID 1 di tenant_vector_kb (batal = 0 menjadi batal = false)
-- 2. Hapus aturan beracun domain_thesaurus ID 2411, 2412, 2413, 2431 (tabel palsu womt/invt)
-- 3. Hapus seluruh varian aturan usang yang merujuk tabel fiktif womt atau invt_item
-- 4. Perbaiki query rusak MySQL YEAR() dan tahun 2026 pada global_knowledge_base ID 16897
--
-- BATASAN RUNNER: pernyataan dipisah naif per titik-koma — JANGAN pakai
-- titik-koma di dalam komentar maupun string literal file ini
-- ============================================================

-- 1. Koreksi filter boolean pada tenant_vector_kb ID 1
UPDATE tenant_vector_kb
SET content = 'SELECT SUM(hjakhir) FROM untt_penjualan WHERE batal = false',
    updated_at = CURRENT_TIMESTAMP
WHERE id = 1 AND content LIKE '%batal = 0%';

-- 2. Hapus entri beracun ID 2411, 2412, 2413, 2431
DELETE FROM tenant_vector_kb
WHERE id IN (2411, 2412, 2413, 2431);

-- 3. Bersihkan sisa aturan usang yang memuat tabel palsu womt atau invt_item
DELETE FROM tenant_vector_kb
WHERE item_type = 'domain_thesaurus'
  AND (content LIKE '%womt_%' OR content LIKE '%invt_item%');

-- 4. Perbaiki sintaks PostgreSQL pada global_knowledge_base ID 16897
UPDATE global_knowledge_base
SET sql_example = 'SELECT COUNT(srvt_faktur.nomor) FROM srvt_faktur LEFT JOIN srvt_wo ON srvt_faktur.nomor_wo = srvt_wo.nomor WHERE EXTRACT(YEAR FROM srvt_faktur.tanggal) = 2024 AND srvt_wo.pemeriksaan LIKE ''%20.000%''',
    updated_at = CURRENT_TIMESTAMP
WHERE id = 16897 AND sql_example LIKE '%YEAR%';
