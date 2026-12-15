import { apiClient, aturTokenCsrf } from './http';

// Sesi: masuk, keluar, dan identitas pengguna.
export const apiAuth = {
  getMe: async (signal) => {
    const data = (await apiClient.get('/auth/me',{signal})).data;
    if (data?.csrf_token) aturTokenCsrf(data.csrf_token);
    return data;
  },
  // Hapus cookie sesi di server. Gagal jaringan tidak menahan logout lokal.
  logout: async () => {
    try { await apiClient.post('/auth/logout'); } catch { /* sesi lokal tetap dibersihkan */ }
    aturTokenCsrf(null);
  },
  login: async (username, password) => {
    const response = await apiClient.post('/auth/login', /** @type {import('../../types/api').Skema['LoginRequest']} */ ({ username, password }));
    aturTokenCsrf(response.data?.csrf_token);
    return response.data;
  },
};
