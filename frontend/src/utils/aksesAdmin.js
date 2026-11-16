// Aturan siapa boleh melihat apa di panel admin.
//
// Satu tempat untuk aturan ini, karena sebelumnya tersebar: `App.jsx` memutuskan
// siapa yang masuk panel, `AdminLayout.jsx` memutuskan menu mana yang tampil,
// dan backend memutuskan siapa yang benar-benar dilayani. Tiga tempat, tiga
// kemungkinan berbeda.
//
// Tingkatan yang mengikat (keputusan pemilik):
// - admin sistem      : `role === 'admin'` (root) atau delegasi platform_admins
// - admin perusahaan  : penugasan company_admin_assignments
// - admin cabang      : TIDAK punya panel admin. Cakupan cabang hanya membatasi
//                       data yang boleh dilihat di chat, bukan memberi menu.
//
// Akun yang ditugaskan sebagai admin perusahaan diperlakukan sebagai admin
// PERUSAHAAN saja walaupun juga terdaftar di platform_admins, supaya satu akun
// tidak memegang dua tingkat sekaligus dan kehilangan batas perusahaannya.

export const TINGKAT = { SISTEM: 'sistem', PERUSAHAAN: 'perusahaan' };

// Cermin `_muat_akses_admin` di backend/app/routers/auth.py. Kalau aturan di
// sana berubah, ubah di sini juga; tes menandai bila keduanya berbeda.
export function tingkatAdmin(user) {
  if (!user) return null;
  if (user.is_company_admin === true) return TINGKAT.PERUSAHAAN;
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
  return aksesTab === 'perusahaan';
}

// Tab pertama yang boleh dibuka, dipakai sebagai tujuan saat slug tidak dikenal
// atau saat akun perusahaan membuka halaman yang bukan haknya.
export function tabPertama(user, daftarTab) {
  return daftarTab.find((tab) => bolehTab(user, tab.akses)) || null;
}
