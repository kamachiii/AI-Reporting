/**
 * Metadata dan Preset untuk Izin Role Bisnis (RBAC Fase C).
 * Menyelaraskan nama teknis database dengan terminologi bisnis dealer.
 */

export const ROLE_METADATA = {
  direksi: {
    title: 'Direksi & BOD',
    category: 'Eksekutif & Strategis',
    department: 'executive',
    desc: 'Pengawasan analitik makro, kinerja gabungan lintas cabang, dan laporan pendapatan total.',
    badgeClass: 'bg-primary/10 text-primary border-primary/25',
    defaultScope: 'all',
  },
  sales_manager: {
    title: 'Sales Manager',
    category: 'Penjualan Unit Kendaraan',
    department: 'sales',
    desc: 'Monitoring operasional penjualan unit, aplikasi kredit leasing, dan target salesman cabang.',
    badgeClass: 'bg-surface-soft text-body-strong border-hairline',
    defaultScope: 'own',
  },
  sales_supervisor: {
    title: 'Sales Supervisor',
    category: 'Penjualan Unit Kendaraan',
    department: 'sales',
    desc: 'Supervisi tim wiraniaga, registrasi dokumen SPK, dan progres prospek penjualan.',
    badgeClass: 'bg-surface-soft text-body-strong border-hairline',
    defaultScope: 'own',
  },
  service_manager: {
    title: 'Service Manager',
    category: 'Purna Jual & Bengkel (Aftersales)',
    department: 'service',
    desc: 'Operasional bengkel, monitoring Work Order (WO), utilitas mekanik, dan perputaran suku cadang.',
    badgeClass: 'bg-surface-soft text-body-strong border-hairline',
    defaultScope: 'own',
  },
  finance_manager: {
    title: 'Finance Manager',
    category: 'Keuangan & Kas',
    department: 'finance',
    desc: 'Manajemen likuiditas, aging schedule piutang/utang, penagihan leasing, dan arus kas dealer.',
    badgeClass: 'bg-surface-soft text-body-strong border-hairline',
    defaultScope: 'own',
  },
  accounting_manager: {
    title: 'Accounting Manager',
    category: 'Akuntansi & Perpajakan',
    department: 'finance',
    desc: 'Pembukuan umum, jurnal voucher, neraca saldo antar-departemen, dan pelaporan faktur pajak.',
    badgeClass: 'bg-surface-soft text-body-strong border-hairline',
    defaultScope: 'own',
  },
  admin_head: {
    title: 'Admin Head',
    category: 'Administrasi & Gudang',
    department: 'admin',
    desc: 'Administrasi faktur STNK/BPKB, pengeluaran surat jalan gudang, dan matching alokasi unit.',
    badgeClass: 'bg-surface-soft text-body-strong border-hairline',
    defaultScope: 'own',
  },
};

export const DEPARTMENT_FILTERS = [
  { id: 'all', label: 'Semua Departemen' },
  { id: 'sales', label: 'Penjualan Unit' },
  { id: 'service', label: 'Bengkel & Servis' },
  { id: 'finance', label: 'Keuangan & Akunting' },
  { id: 'admin', label: 'Administrasi & Gudang' },
  { id: 'executive', label: 'Eksekutif / BOD' },
];

/**
 * Katalog tabel standar DMS dealer per kategori modul bisnis.
 */
export const STANDARD_MODULES = [
  {
    id: 'unit',
    name: 'Penjualan & Unit Kendaraan',
    prefix: 'untt_',
    tables: [
      { name: 'untt_penjualan', label: 'Faktur Penjualan Kendaraan' },
      { name: 'untt_pesanankendaraan', label: 'Surat Pesanan Kendaraan (SPK)' },
      { name: 'untt_pembelian', label: 'Faktur Pembelian / Kulakan Unit' },
      { name: 'untt_aplikasikredit', label: 'Pengajuan Aplikasi Kredit Leasing' },
      { name: 'untt_historyaplikasikredit', label: 'Riwayat Persetujuan Leasing' },
      { name: 'untt_datakendaraan', label: 'Data Fisik Unit (No Rangka/Mesin)' },
      { name: 'spk_belummatching_dashboard', label: 'Antrean Matching Alokasi Unit' },
      { name: 'cari_listdataregistrasispk', label: 'Registrasi Dokumen SPK' },
      { name: 'untm_model', label: 'Master Model Kendaraan' },
      { name: 'untm_tipe', label: 'Master Varian & Tipe Kendaraan' },
      { name: 'untm_karyawan', label: 'Master Wiraniaga / Sales' },
      { name: 'api_salesmandata', label: 'Katalog Tenaga Penjual' },
    ],
  },
  {
    id: 'service',
    name: 'Bengkel & Layanan Servis',
    prefix: 'srvt_',
    tables: [
      { name: 'srvt_wo', label: 'Perintah Kerja Bengkel (Work Order / PKB)' },
      { name: 'srvt_wodetail', label: 'Rincian Jasa & Part Perintah Kerja' },
      { name: 'srvt_stockparts', label: 'Inventori Stok Suku Cadang' },
      { name: 'srvm_mechanic', label: 'Master Teknisi / Mekanik' },
      { name: 'srvm_foreman', label: 'Master Kepala Regu (Foreman)' },
      { name: 'cari_dataclosewo', label: 'Riwayat WO Selesai & Tutup Kasir' },
      { name: 'srv_vw_laporanservicephonesurvey', label: 'Survey Kepuasan Pelanggan (CSI)' },
      { name: 'srvm_komposisibahanbody', label: 'Standar Bahan Body & Cat' },
    ],
  },
  {
    id: 'finance',
    name: 'Keuangan & Akuntansi',
    prefix: 'acctt_',
    tables: [
      { name: 'acctt_entrydatajournal', label: 'Buku Jurnal Umum (General Ledger)' },
      { name: 'acctt_entrydatajournaldetail', label: 'Rincian Baris Transaksi Debit/Kredit' },
      { name: 'acctt_trialbalancedepartemen', label: 'Neraca Saldo per Departemen' },
      { name: 'TaxInvoice', label: 'Faktur Pajak Standar PPN' },
      { name: 'TaxInvoice_ori', label: 'Arsip Faktur Pajak Original' },
      { name: 'acctm_interfacejournal', label: 'Aturan Mapping Akun Otomatis' },
      { name: 'cari_daftarumurpiutangsemuajenis', label: 'Aging Schedule Piutang Usaha' },
      { name: 'cari_daftarumurhutangsemuajenis', label: 'Aging Schedule Hutang Dealer' },
      { name: 'cari_tagihanleasing', label: 'Daftar Tagihan Pencairan Leasing' },
      { name: 'srv_vw_pelunasanleasing', label: 'Monitoring Pelunasan Piutang Leasing' },
    ],
  },
  {
    id: 'admin_master',
    name: 'Administrasi, Dokumen & Master',
    prefix: 'glbm_',
    tables: [
      { name: 'srv_vw_cetak_orderpengajuanstnkbpkb', label: 'Order Pengajuan STNK & BPKB' },
      { name: 'srv_vw_bpkbselesaileasing', label: 'Penerimaan BPKB dari Leasing' },
      { name: 'srv_vw_cetak_suratjalangudangout', label: 'Surat Jalan Pengeluaran Unit' },
      { name: 'srv_vw_cetak_permohonanrevisispk', label: 'Permohonan Revisi Dokumen SPK' },
      { name: 'glbm_customer', label: 'Master Data Pelanggan (Customer)' },
      { name: 'glbm_cabang', label: 'Master Data Cabang Dealer' },
    ],
  },
];

/**
 * Peta cepat nama tabel -> label bahasa Indonesia.
 */
export const TABLE_LABEL_MAP = STANDARD_MODULES.reduce((acc, mod) => {
  mod.tables.forEach((t) => {
    acc[t.name] = t.label;
  });
  return acc;
}, {});

/**
 * Preset Keamanan Data Sensitif (Kolom Ditolak / Deny List).
 * Tombol preset memudahkan admin memproteksi data tanpa perlu menghafal syntax.
 */
export const SECURITY_PRESETS = [
  {
    id: 'hpp',
    title: 'Proteksi HPP & Modal (COGS)',
    desc: 'Sembunyikan harga pokok beli dealer agar margin laba tidak terekspos.',
    columns: [
      'untt_penjualan.hjpokok',
      'srvt_stockparts.cogs',
      'untt_pembelian.hpdpp',
      'untt_pembelian.hpunit',
    ],
  },
  {
    id: 'pii',
    title: 'Proteksi Privasi Pelanggan (PII)',
    desc: 'Sensor alamat rumah, nomor HP, dan telepon pelanggan (kepatuhan UU PDP).',
    columns: [
      'glbm_customer.alamat',
      'glbm_customer.telp',
      'glbm_customer.hp',
    ],
  },
  {
    id: 'diskon',
    title: 'Proteksi Diskon Khusus',
    desc: 'Sembunyikan diskon diskresi pimpinan cabang pada penjualan unit.',
    columns: [
      'untt_penjualan.diskon_khusus',
    ],
  },
  {
    id: 'iso_unit',
    title: 'Isolasi Modul Unit (untt_*)',
    desc: 'Tutup seluruh kolom modul penjualan kendaraan bagi personel non-sales.',
    columns: ['untt_*'],
  },
  {
    id: 'iso_servis',
    title: 'Isolasi Modul Servis (srvt_*)',
    desc: 'Tutup seluruh kolom modul bengkel bagi personel non-bengkel.',
    columns: ['srvt_*'],
  },
  {
    id: 'iso_akunting',
    title: 'Isolasi Modul Jurnal (acctt_*)',
    desc: 'Tutup seluruh buku jurnal akuntansi bagi staf operasional.',
    columns: ['acctt_*'],
  },
];

// Regex validasi sesuai backend: `backend/app/routers/admin/roles.py`
const NAMA_TABEL_RE = /^[A-Za-z_][A-Za-z0-9_]*$/;
const NAMA_KOLOM_RE = /^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?$/;

/**
 * Validasi sintaks nama tabel.
 */
export function validateTableName(name) {
  const clean = (name || '').trim();
  if (!clean) return { valid: false, error: 'Nama tabel tidak boleh kosong.' };
  if (!NAMA_TABEL_RE.test(clean)) {
    return {
      valid: false,
      error: `Nama tabel '${clean}' tidak valid. Hanya huruf, angka, dan underscore (_).`,
    };
  }
  return { valid: true, error: null };
}

/**
 * Validasi sintaks kolom ditolak (bisa 'tabel.kolom' atau 'prefix_*').
 */
export function validateColumnPattern(pattern) {
  const clean = (pattern || '').trim();
  if (!clean) return { valid: false, error: 'Nama kolom tidak boleh kosong.' };
  if (clean.endsWith('_*') && (clean.match(/\*/g) || []).length === 1) {
    const prefix = clean.slice(0, -1);
    if (!NAMA_TABEL_RE.test(prefix)) {
      return { valid: false, error: `Pola prefix '${clean}' tidak valid.` };
    }
    return { valid: true, error: null };
  }
  if (!NAMA_KOLOM_RE.test(clean)) {
    return {
      valid: false,
      error: `Format kolom '${clean}' tidak valid. Gunakan 'tabel.kolom' atau 'prefix_*'.`,
    };
  }
  return { valid: true, error: null };
}
