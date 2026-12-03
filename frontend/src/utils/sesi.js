// Penyimpanan sesi di browser. Token hanya disimpan di `access_token`, tidak digandakan di `user_data`.

export function profilTanpaToken(data) {
  if (!data || typeof data !== 'object') return data;
  const salinan = {...data};
  delete salinan.access_token;
  delete salinan.token_type;
  return salinan;
}

export function simpanSesi(storage, data) {
  if (data?.access_token) storage.setItem('access_token', data.access_token);
  storage.setItem('user_data', JSON.stringify(profilTanpaToken(data)));
}

export function hapusSesi(storage) {
  storage.removeItem('access_token');
  storage.removeItem('user_data');
}

// Sesi ditolak server (401): bersihkan, tandai untuk notifikasi, muat ulang ke halaman login.
// Beberapa permintaan paralel bisa sama-sama mendapat 401: hanya yang pertama memuat ulang.
export function akhiriSesiKedaluwarsa(win = globalThis.window) {
  if (win.__sesiDiakhiri) return;
  win.__sesiDiakhiri = true;
  hapusSesi(win.localStorage);
  win.sessionStorage.setItem('session_expired', '1');
  win.location.reload();
}
