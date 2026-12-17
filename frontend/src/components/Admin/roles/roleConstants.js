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
