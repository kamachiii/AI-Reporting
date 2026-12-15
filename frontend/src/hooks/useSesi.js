import { useEffect } from 'react';
import { api } from '../services/api';
import { profilTanpaToken } from '../utils/sesi';

// Pemanggilan sesi (login, logout, segarkan profil) untuk App dan LoginModal. Fungsi yang dikembalikan stabil.
const masuk = (username, password) => api.login(username, password);
const keluar = () => api.logout();

/** Login: dipakai LoginModal. Mengembalikan data pengguna dari server; galat dilempar apa adanya. */
export function useLogin() {
  return { masuk };
}

/**
 * Sesi aplikasi. Bila profil tersimpan ada, segarkan hak admin dari server setiap kali aplikasi dimuat
 * (`user_data` di localStorage adalah keadaan saat login, jadi tanpa ini menu panel mengikuti hak lama setelah
 * akses dicabut). Bila cookie sesi sudah tidak sah atau akun nonaktif, interceptor 401 menangani logout.
 * Panggilan ini juga memuat token CSRF. `setUser` menerima profil tanpa token.
 */
export default function useSesi(setUser) {
  useEffect(() => {
    if (!localStorage.getItem('user_data')) return;
    let batal = false;
    api.getMe()
      .then((segar) => {
        if (batal || !segar) return;
        const profil = profilTanpaToken(segar);
        setUser(profil);
        localStorage.setItem('user_data', JSON.stringify(profil));
      })
      .catch(() => { /* biarkan sesi berjalan; guard server tetap menolak bila hak sudah hilang */ });
    return () => { batal = true; };
  }, [setUser]);
  return { keluar };
}
