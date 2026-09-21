-- ============================================================
-- 018 Rollback: Kembalikan kondisi sebelum sanitasi data KB
-- ============================================================

UPDATE tenant_vector_kb
SET content = 'SELECT SUM(hjakhir) FROM untt_penjualan WHERE batal = 0',
    updated_at = CURRENT_TIMESTAMP
WHERE id = 1;

UPDATE global_knowledge_base
SET sql_example = 'SELECT COUNT (srvt_faktur.nomor) FROM srvt_faktur LEFT JOIN srvt_wo ON srvt_faktur.nomor_wo = srvt_wo.nomor WHERE YEAR (srvt_faktur.tanggal) = 2026 AND srvt_wo.pemeriksaan LIKE ''%20.000%''',
    updated_at = CURRENT_TIMESTAMP
WHERE id = 16897;
