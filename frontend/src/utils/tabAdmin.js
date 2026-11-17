// Daftar tab panel admin tanpa ikon, supaya bisa dipakai di tempat yang tidak
// perlu (dan tidak boleh) memuat seluruh komponen panel. Ikon dipetakan di
// AdminLayout berdasarkan `id`.
//
// `akses` menentukan tingkat minimum yang boleh membukanya:
// - 'platform'   : hanya admin sistem
// - 'perusahaan' : admin perusahaan dan admin cabang
// - 'semua'      : semua tingkat admin; isinya menyesuaikan cakupan akun
//
// Dashboard memakai 'semua': dulu ada dua entri berlabel "Dashboard" (satu
// untuk admin sistem, satu untuk admin perusahaan) sehingga admin sistem
// melihat keduanya sekaligus. Sekarang satu tab, satu laporan; yang berbeda
// hanya cakupan wilayah yang diiris server.
export const TAB_ADMIN = [
  { id: 'dashboard', path: 'dashboard', label: 'Dashboard', desc: 'Aktivitas, pemakaian AI, dan kuota', akses: 'semua' },
  { id: 'company', path: 'perusahaan-cabang', label: 'Perusahaan & Cabang', desc: 'Kelola perusahaan dan cabang/dealer', akses: 'platform' },
  { id: 'tenants', path: 'database-tenant', label: 'Database & Tenant', desc: 'Registry database & relasi cabang', akses: 'platform' },
  { id: 'kb', path: 'basis-pengetahuan', label: 'Knowledge Base', desc: 'Glosarium & contoh SQL per cabang dan global', akses: 'platform' },
  { id: 'ai', path: 'ai-config', label: 'Penyedia & Model AI', desc: 'Koneksi provider & pemilihan model AI', akses: 'platform' },
  { id: 'ai-quotas', path: 'kuota-ai', label: 'Kuota & Langganan AI', desc: 'Pemakaian, batas kuota, dan masa langganan AI per cabang', akses: 'platform' },
  { id: 'users', path: 'pengguna', label: 'Pengguna & Izin', desc: 'Akun, role, dan akses cabang', akses: 'platform' },
  { id: 'kategori', path: 'kategori-akses', label: 'Kategori Akses', desc: 'Pohon kategori, pemetaan objek, dan mode izin per sumber', akses: 'platform' },
  { id: 'delegasi', path: 'delegasi-admin', label: 'Delegasi Admin', desc: 'Admin platform & admin perusahaan', akses: 'platform' },
  { id: 'cabang-pengguna', path: 'pengguna-cabang', label: 'Pengguna', desc: 'Akun, role, dan cabang di wilayah Anda', akses: 'perusahaan' },
  { id: 'perusahaan', path: 'role-perusahaan', label: 'Role Perusahaan', desc: 'Susun role & pilih kategori untuk perusahaan Anda', akses: 'perusahaan' },
  { id: 'audit', path: 'audit-log', label: 'Log Aktivitas', desc: 'Riwayat permintaan dan tindakan admin', akses: 'platform' },
  { id: 'errors', path: 'error-alert', label: 'Error & Alert', desc: 'Kegagalan aplikasi yang perlu ditinjau admin', akses: 'platform' },
];
