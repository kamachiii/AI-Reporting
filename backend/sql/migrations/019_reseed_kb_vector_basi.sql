-- ============================================================
-- 019: Reseed KB Vektor — Hapus 9 Baris Basi
-- Rujukan: fix(thesaurus) 370238f + fix(vanna_engine) e5ddf3d
--
-- LATAR MASALAH
-- Kolom srvt_wo.totalestimasibiaya bernilai 0 di SELURUH baris DB tenant,
-- sehingga baris KB vektor yang masih menyimpan rumus lama
-- SUM(totalestimasibiaya) membuat LLM meniru rumus Rp 0. Gejala nyata:
-- pertanyaan "rincian transaksi servis 2025" dijawab Rp 0 padahal omzet
-- servis 2025 (SUM(srvt_faktur.grandtotal) JOIN srvt_wo) = 14.650.498.858.
--
-- YANG DIHAPUS (9 baris)
-- 1. global_knowledge_base ID 9631, 9633, 9642 — contoh (kind='example')
--    yang memakai SUM(srvt_wo.totalestimasibiaya) sebagai omzet servis
-- 2. tenant_vector_kb ID 2416, 2418, 2477 — salinan sql_example dari 3 contoh
--    global di atas (branch_code='GLOBAL') yang tersimpan sebagai vektor
-- 3. tenant_vector_kb ID 2506, 2507, 2512 — aturan domain_thesaurus versi
--    LAMA (masih menyebut kolom estimasi biaya sebagai sumber omzet servis)
--
-- IDEMPOTENT: DELETE by ID — aman dijalankan berulang. Bila baris sudah
-- tidak ada (mis. DB baru / sudah di-reseed manual), hasilnya 0 baris.
--
-- WAJIB DILANJUTKAN SETELAH MIGRATION INI (tidak bisa via SQL — butuh
-- perhitungan embedding 384 dimensi lewat sentence-transformers):
--   Re-injeksi aturan thesaurus versi fix agar 3 aturan yang dihapus di
--   butir 3 tergantikan versi baru yang MEWAJIBKAN
--   SUM(srvt_faktur.grandtotal) dan MELARANG kolom estimasi biaya.
--   Jalankan salah satu:
--     a. POST /admin/vanna/sync-thesaurus  (memanggil
--        injeksi_thesaurus_ke_pgvector — selalu bersihkan lalu tulis ulang
--        seluruh aturan domain_thesaurus GLOBAL, jadi tidak menumpuk)
--     b. skrip Python yang mengimpor injeksi_thesaurus_ke_pgvector dari
--        app.services.vanna_pgvector lalu memanggilnya dengan pool core
--   JANGAN jalankan seed_kb_3s.py: konstanta GOLDEN_TEMPLATES di dalamnya
--   MASIH memuat SUM(totalestimasibiaya) sehingga 3 contoh basi akan
--   tertanam kembali (lihat catatan "sisa kerja" di PROGRES §3bm).
--
-- BATASAN RUNNER (init_db.py): pernyataan dipisah naif per titik-koma —
-- JANGAN memakai titik-koma di dalam komentar maupun string literal file ini
-- ============================================================

-- 1. Hapus 3 contoh SQL global yang memakai kolom mati
DELETE FROM global_knowledge_base
WHERE id IN (9631, 9633, 9642);

-- 2. Hapus 3 salinan vektor sql_example (branch_code = 'GLOBAL')
DELETE FROM tenant_vector_kb
WHERE id IN (2416, 2418, 2477);

-- 3. Hapus 3 aturan thesaurus versi lama
DELETE FROM tenant_vector_kb
WHERE id IN (2506, 2507, 2512);
