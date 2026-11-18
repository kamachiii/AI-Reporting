// Penjaga navigasi panel admin: tab mana yang sedang punya perubahan belum
// disimpan.
//
// Sebelumnya modul ini hanya mengenal editor basis pengetahuan: fungsinya
// memeriksa satu pathname tetap dan AdminLayout menyimpan satu kantong state.
// Menambah layar kedua dengan cara itu berarti menyalin pemeriksaan pathname
// sekali lagi, dan layar ketiga menyalin sekali lagi — persis pola dua aturan
// untuk satu pekerjaan yang sudah dua kali menimbulkan bug di panel ini.
//
// Sekarang keadaan disimpan per pathname. Tab yang punya perubahan melapor
// lewat `ingatKeadaanNavigasi(location.pathname, { dirty, busy })` dan wajib
// membersihkannya saat unmount. Penjaga cukup membaca kantong milik halaman
// yang sedang dibuka.
const keadaan = new Map();

export function ingatKeadaanNavigasi(pathname, state) {
  if (!pathname) return;
  if (!state) {
    keadaan.delete(pathname);
    return;
  }
  keadaan.set(pathname, state);
}

export function lupakanKeadaanNavigasi(pathname) {
  keadaan.delete(pathname);
}

export function keadaanNavigasi(pathname) {
  return keadaan.get(pathname) || null;
}

// `editing` ikut dihitung: editor basis pengetahuan memakai penanda itu untuk
// rancangan yang sedang disusun walau belum ada perubahan tersimpan.
export function adaYangBelumDisimpan(pathname) {
  const state = keadaan.get(pathname);
  return Boolean(state && (state.dirty || state.busy || state.editing));
}

export function shouldBlockNavigation({ currentLocation, nextLocation }) {
  if (!currentLocation || !nextLocation) return false;
  if (currentLocation.pathname === nextLocation.pathname) return false;
  return adaYangBelumDisimpan(currentLocation.pathname);
}

// Hanya untuk tes: keadaan modul hidup selama proses, jadi tiap tes harus
// mulai dari kantong kosong.
export function lupakanSemuaKeadaan() {
  keadaan.clear();
}