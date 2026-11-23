// Aturan siapa boleh melihat apa di panel admin.
//
// Satu tempat untuk aturan ini, karena sebelumnya tersebar: `App.jsx` memutuskan
// siapa yang masuk panel, `AdminLayout.jsx` memutuskan menu mana yang tampil,
// dan backend memutuskan siapa yang benar-benar dilayani. Tiga tempat, tiga
// kemungkinan berbeda.
//
// Tingkatan yang mengikat (keputusan pemilik):
// - admin sistem      : `role === 'admin'` (root) atau delegasi platform_admins
// - admin perusahaan  : penugasan company_admin_assignments tanpa wilayah cabang
// - admin cabang      : penugasan yang sama, dengan wilayah cabang tertentu
//
// Admin perusahaan dan admin cabang adalah peran yang SAMA; yang berbeda hanya
// luas wilayahnya. Jangan memberi admin cabang menu yang lebih sedikit.
//
// Akun yang ditugaskan sebagai admin perusahaan diperlakukan sebagai admin
// PERUSAHAAN saja walaupun juga terdaftar di platform_admins, supaya satu akun
// tidak memegang dua tingkat sekaligus dan kehilangan batas perusahaannya.

export const TINGKAT = { SISTEM: 'sistem', PERUSAHAAN: 'perusahaan', CABANG: 'cabang' };

// Cermin `muat_akses_admin` di backend/app/services/akses_admin.py. Kalau aturan
// di sana berubah, ubah di sini juga; tes menandai bila keduanya berbeda.
export function tingkatAdmin(user) {
  if (!user) return null;
  if (user.is_company_admin === true) {
    // Wilayah kosong berarti seluruh perusahaan; terisi berarti satu/lebih cabang.
    return (user.admin_branches || []).length ? TINGKAT.CABANG : TINGKAT.PERUSAHAAN;
  }
  if (user.role === 'admin' || user.is_platform_admin === true) return TINGKAT.SISTEM;
  return null;
}

export function bolehPanelAdmin(user) {
  return tingkatAdmin(user) !== null;
}

export function bolehTab(user, aksesTab) {
  const tingkat = tingkatAdmin(user);
  if (!tingkat) return false;
  if (tingkat === TINGKAT.SISTEM) return true;
  // Tab 'semua' menyesuaikan cakupan akun, bukan menampilkan isi admin sistem
  // (dashboard mengiris wilayahnya sendiri di server).
  return aksesTab === 'perusahaan' || aksesTab === 'semua';
}

// Tab pertama yang boleh dibuka, dipakai sebagai tujuan saat slug tidak dikenal
// atau saat akun perusahaan membuka halaman yang bukan haknya.
export function tabPertama(user, daftarTab) {
  return daftarTab.find((tab) => bolehTab(user, tab.akses)) || null;
}

// Label tingkat untuk sidebar dan lencana.
export function labelTingkat(user) {
  const tingkat = tingkatAdmin(user);
  if (tingkat === TINGKAT.SISTEM) return 'Admin Sistem';
  if (tingkat === TINGKAT.PERUSAHAAN) return 'Admin Perusahaan';
  if (tingkat === TINGKAT.CABANG) return 'Admin Cabang';
  return 'Pengguna';
}

// Wilayah yang boleh dipilih di UI. null berarti seluruh cabang perusahaan.
// Ini hanya untuk tampilan: server tetap memakai wilayahnya sendiri.
export function wilayahAdmin(user, companyCode) {
  if (!user) return null;
  if (tingkatAdmin(user) === TINGKAT.SISTEM) return null;
  if (!(user.companies || []).includes(companyCode)) return [];
  const cabang = user.admin_branches || [];
  return cabang.length ? [...cabang].sort() : null;
}

// Cabang yang boleh muncul sebagai pilihan di dalam wilayah user.
export function cabangTerpilih(user, companyCode, semuaCabang) {
  const wilayah = wilayahAdmin(user, companyCode);
  if (wilayah === null) return semuaCabang;
  const izin = new Set(wilayah);
  return semuaCabang.filter((c) => izin.has(c.code));
}

// Siapa yang boleh membuka workspace chat.
// - pengguna biasa: ya (alur lama).
// - admin perusahaan / admin cabang: ya. Mereka juga pengguna data perusahaannya;
//   cakupan cabang dan role datanya tetap diputuskan guard chat di server dari
//   penugasan akun, bukan dari status adminnya.
// - admin sistem: tidak. Server menolak role 'admin' di jalur chat, dan akun
//   delegasi platform adalah pengatur sistem tanpa cabang.
export function bolehChat(user) {
  if (!user) return false;
  return tingkatAdmin(user) !== TINGKAT.SISTEM;
}
