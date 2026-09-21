-- ============================================================
-- 017: RBAC 7 role bisnis + tabel role_permissions (Fase C Revisi v3)
-- Rujukan: docs/ANALISIS-DOMAIN-ROLE-DEALER.md §7.2,
--          docs/PERANCANGAN-REVISI-v3.md §Fase C.
--
-- 1. Perluas constraint check_role (1_SCHEMA_BASE.sql:25) dari
--    ('admin','user') ke 7 role bisnis. 'admin' tetap pengatur sistem
--    (tanpa cabang dan tanpa chat). 'user' legacy = tanpa restriksi role
--    (paritas perilaku lama dan KB allowlist tetap berlaku).
-- 2. Tabel role_permissions: izin tabel & kolom per role + mode cabang.
--    denied_columns boleh berisi pola prefix "tabel_*" (mis. "untt_*")
--    yang diperluas saat load (role_guard.perluas_denied) — disimpan
--    apa adanya agar audit selaras dokumen rancangan.
-- 3. Seed 7 role sesuai matriks §7.2. Idempoten (ON CONFLICT DO NOTHING)
--    agar aman dijalankan ulang oleh runner migrasi.
-- Diterapkan otomatis oleh init_db.run_migrations saat backend restart.
-- BATASAN RUNNER: pernyataan dipisah naif per titik-koma — JANGAN pakai
-- titik-koma di dalam komentar maupun string literal file ini.
-- ============================================================

-- 1. Perluas role yang diizinkan
ALTER TABLE users DROP CONSTRAINT IF EXISTS check_role;
ALTER TABLE users ADD CONSTRAINT check_role CHECK (
    role IN ('admin', 'user',
             'direksi', 'sales_manager', 'sales_supervisor',
             'service_manager', 'finance_manager', 'accounting_manager',
             'admin_head')
);

-- 2. Tabel izin per role
CREATE TABLE IF NOT EXISTS role_permissions (
    role VARCHAR(30) PRIMARY KEY,
    allowed_tables TEXT[] NOT NULL DEFAULT '{}',
    denied_columns TEXT[] NOT NULL DEFAULT '{}',
    allowed_branches_mode VARCHAR(10) NOT NULL DEFAULT 'own'
        CHECK (allowed_branches_mode IN ('own', 'all')),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 3. Seed 7 role (matriks §7.2)
INSERT INTO role_permissions (role, allowed_tables, denied_columns, allowed_branches_mode) VALUES
('direksi',
 ARRAY['untt_penjualan','srvt_wo','srvt_wodetail','srvt_stockparts','cari_daftarumurpiutangsemuajenis','srv_vw_laporanservicephonesurvey','untm_model','glbm_cabang'],
 '{}',
 'all'),
('finance_manager',
 ARRAY['untt_penjualan','srvt_wo','srvt_wodetail','srvt_stockparts','cari_daftarumurpiutangsemuajenis','cari_daftarumurhutangsemuajenis','cari_tagihanleasing','srv_vw_pelunasanleasing'],
 ARRAY['glbm_customer.alamat','glbm_customer.telp','glbm_customer.hp'],
 'own'),
('accounting_manager',
 ARRAY['acctt_entrydatajournal','acctt_entrydatajournaldetail','acctt_trialbalancedepartemen','TaxInvoice','TaxInvoice_ori','acctm_interfacejournal','untt_penjualan','srvt_wo','srvt_wodetail'],
 ARRAY['glbm_customer.alamat','glbm_customer.hp'],
 'own'),
('admin_head',
 ARRAY['spk_belummatching_dashboard','cari_listdataregistrasispk','srv_vw_cetak_orderpengajuanstnkbpkb','srv_vw_bpkbselesaileasing','srv_vw_cetak_suratjalangudangout','srv_vw_cetak_permohonanrevisispk','untt_pesanankendaraan','srvt_wo'],
 ARRAY['untt_penjualan.hjpokok','srvt_stockparts.cogs','untt_pembelian.hpdpp','untt_pembelian.hpunit'],
 'own'),
('sales_manager',
 ARRAY['untt_penjualan','untt_pesanankendaraan','untt_aplikasikredit','untt_historyaplikasikredit','untm_model','untm_tipe','untm_karyawan','api_salesmandata'],
 ARRAY['untt_penjualan.hjpokok','untt_pembelian.hpunit'],
 'own'),
('sales_supervisor',
 ARRAY['untt_penjualan','untt_pesanankendaraan','untm_karyawan','api_salesmandata','cari_listdataregistrasispk'],
 ARRAY['untt_penjualan.hjpokok','untt_penjualan.diskon_khusus'],
 'own'),
('service_manager',
 ARRAY['srvt_wo','srvt_wodetail','srvt_stockparts','srvm_mechanic','srvm_foreman','cari_dataclosewo','srv_vw_laporanservicephonesurvey','srvm_komposisibahanbody'],
 ARRAY['untt_*'],
 'own')
ON CONFLICT (role) DO NOTHING;
