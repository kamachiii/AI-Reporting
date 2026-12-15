// Penyimpanan sesi di browser (review 4.5). Token sesi ada di cookie HttpOnly yang tidak bisa dibaca skrip;
// localStorage hanya menyimpan profil tampilan (`user_data`) tanpa token apa pun.

// Kunci token versi lama: tidak lagi ditulis, hanya dibersihkan dari browser yang pernah login sebelumnya.
const KUNCI_TOKEN_LAMA = 'access_token';

export function profilTanpaToken(data) {
  if (!data || typeof data !== 'object') return data;
  const salinan = {...data};
  delete salinan.access_token;
  delete salinan.token_type;
  delete salinan.csrf_token;
  return salinan;
}

export function simpanSesi(storage, data) {
  storage.removeItem(KUNCI_TOKEN_LAMA);
  storage.setItem('user_data', JSON.stringify(profilTanpaToken(data)));
}

export function hapusSesi(storage) {
  storage.removeItem(KUNCI_TOKEN_LAMA);
  storage.removeItem('user_data');
}

// Profil tersimpan untuk tampilan awal; server tetap memutuskan lewat cookie (401 -> kembali ke login).
export function bacaProfilTersimpan(storage) {
  storage.removeItem(KUNCI_TOKEN_LAMA);
  const tersimpan = storage.getItem('user_data');
  if (!tersimpan) return null;
  try {
    const profil = profilTanpaToken(JSON.parse(tersimpan));
    if (!profil || typeof profil !== 'object') throw new Error('profil rusak');
    storage.setItem('user_data', JSON.stringify(profil));
    return profil;
  } catch {
    hapusSesi(storage);
    return null;
  }
}

// Sesi ditolak server (401): bersihkan, tandai untuk notifikasi, muat ulang ke halaman login.
// Beberapa permintaan paralel bisa sama-sama mendapat 401: hanya yang pertama memuat ulang.
/** @param {Window & { __sesiDiakhiri?: boolean }} [win] */
export function akhiriSesiKedaluwarsa(win = globalThis.window) {
  if (win.__sesiDiakhiri) return;
  win.__sesiDiakhiri = true;
  hapusSesi(win.localStorage);
  win.sessionStorage.setItem('session_expired', '1');
  win.location.reload();
}
