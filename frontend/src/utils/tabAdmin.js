// Daftar tab panel admin tanpa ikon, supaya bisa dipakai di tempat yang tidak
// perlu (dan tidak boleh) memuat seluruh komponen panel. Ikon dipetakan di
// AdminLayout berdasarkan `id`.
//
// `akses` menentukan tingkat minimum yang boleh membukanya:
// - 'platform'   : hanya admin sistem
// - 'perusahaan' : admin perusahaan dan admin cabang
// - 'semua'      : semua tingkat admin; isinya menyesuaikan cakupan akun
//
// `subjek` menyebut CATATAN atau PEKERJAAN yang disentuh tab itu, bukan
// namanya. Dua tab dengan subjek sama berarti dua layar untuk pekerjaan yang
// sama — itulah yang dulu terjadi pada Dashboard dan lalu pada Pengguna. Nama
// tab tidak bisa dipakai sebagai penjaga karena duplikat berikutnya akan
// muncul dengan nama berbeda; `tests/tabSubjek.test.js` menolak dua tab
// bersubjek sama yang bisa dibuka tingkat admin yang sama.
//
// Dashboard memakai 'semua': dulu ada dua entri berlabel "Dashboard" (satu
// untuk admin sistem, satu untuk admin perusahaan) sehingga admin sistem
// melihat keduanya sekaligus. Sekarang satu tab, satu laporan; yang berbeda
// hanya cakupan wilayah yang diiris server.
export const TAB_ADMIN = [
  { id: 'dashboard', path: 'dashboard', label: 'Dashboard', desc: 'Aktivitas, pemakaian AI, dan kuota', akses: 'semua', subjek: 'ringkasan-aktivitas' },
  { id: 'company', path: 'perusahaan-cabang', label: 'Perusahaan & Cabang', desc: 'Kelola perusahaan dan cabang/dealer', akses: 'platform', subjek: 'perusahaan-cabang' },
  { id: 'tenants', path: 'database-tenant', label: 'Database & Tenant', desc: 'Registry database & relasi cabang', akses: 'platform', subjek: 'tenant' },
  { id: 'kb', path: 'basis-pengetahuan', label: 'Knowledge Base', desc: 'Glosarium & contoh SQL per cabang dan global', akses: 'platform', subjek: 'knowledge-base' },
  { id: 'katalog', path: 'katalog-data', label: 'Katalog Data', desc: 'Deskripsi tabel/kolom, dataset, dan metrik yang disahkan untuk AI', akses: 'platform', subjek: 'katalog-data' },
  { id: 'ai', path: 'ai-config', label: 'Penyedia & Model AI', desc: 'Koneksi provider & pemilihan model AI', akses: 'platform', subjek: 'penyedia-ai' },
  { id: 'ai-quotas', path: 'kuota-ai', label: 'Kuota & Langganan AI', desc: 'Pemakaian, batas kuota, dan masa langganan AI per cabang', akses: 'platform', subjek: 'kuota-ai' },
  { id: 'users', path: 'pengguna', label: 'Pengguna', desc: 'Akun dan akses cabang sesuai cakupan Anda', akses: 'semua', subjek: 'pengguna' },
  { id: 'kategori', path: 'kategori-akses', label: 'Kategori Akses', desc: 'Kelompokkan tabel database ke dalam kategori untuk mengatur akses data', akses: 'platform', subjek: 'kategori-akses' },
  { id: 'delegasi', path: 'delegasi-admin', label: 'Delegasi Admin', desc: 'Admin platform & admin perusahaan', akses: 'platform', subjek: 'delegasi-admin' },
  { id: 'perusahaan', path: 'role-perusahaan', label: 'Role Perusahaan', desc: 'Tentukan data apa yang boleh dilihat tiap role di perusahaan Anda', akses: 'perusahaan', subjek: 'role-perusahaan' },
  { id: 'eval', path: 'evaluasi', label: 'Evaluasi', desc: 'Uji akurasi jawaban AI dengan pertanyaan acuan per cabang', akses: 'platform', subjek: 'evaluasi-akurasi' },
  { id: 'audit', path: 'audit-log', label: 'Log', desc: 'Aktivitas, panggilan LLM, query SQL, dan tindakan admin', akses: 'platform', subjek: 'log-audit' },
  { id: 'errors', path: 'error-alert', label: 'Error & Alert', desc: 'Kegagalan aplikasi yang perlu ditinjau admin', akses: 'platform', subjek: 'insiden' },
];
