// Klien HTTP bersama: axios, token CSRF di memori, dan penanganan sesi kedaluwarsa. Modul per domain memakai ini.
import axios, { type AxiosError } from 'axios';
import { DEFAULT_CHAT_BUDGET } from '../../utils/chatRequestBudget';
import { akhiriSesiKedaluwarsa } from '../../utils/sesi';

// Sesi browser memakai cookie HttpOnly (review 4.5). Cookie SameSite=Lax hanya ikut bila host halaman dan host API
// satu situs, jadi bawaan dev mengikuti host halaman (localhost tetap localhost, 127.0.0.1 tetap 127.0.0.1).
const HOST_HALAMAN = globalThis.location?.hostname || '127.0.0.1';
export const API_BASE_URL = import.meta.env.VITE_API_URL || `http://${HOST_HALAMAN}:8000`;

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Token CSRF hanya di memori: diterima dari /auth/login, dimuat ulang dari /auth/me setelah halaman dimuat ulang.
let tokenCsrf: string | null = null;
let muatCsrfBerjalan: Promise<string | null> | null = null;
const METODE_AMAN = new Set(['get', 'head', 'options']);

export function aturTokenCsrf(nilai?: string | null) { tokenCsrf = nilai || null; }

export async function pastikanTokenCsrf(): Promise<string | null> {
  if (tokenCsrf) return tokenCsrf;
  muatCsrfBerjalan ??= apiClient.get('/auth/me')
    .then((r) => { aturTokenCsrf(r.data?.csrf_token); return tokenCsrf; })
    .finally(() => { muatCsrfBerjalan = null; });
  return muatCsrfBerjalan;
}

export async function loadChatBudget(signal?: AbortSignal) {
  try {
    return (await apiClient.get('/chat/runtime-config',{timeout:5000,signal})).data;
  } catch(error) {
    if(error.response?.status===404)return DEFAULT_CHAT_BUDGET;
    throw error;
  }
}

// Permintaan yang mengubah data membawa X-CSRF-Token; login dan logout tidak memerlukannya.
apiClient.interceptors.request.use(async (config) => {
  const metode = (config.method || 'get').toLowerCase();
  const tanpaCsrf = /\/auth\/(login|logout)$/.test(config.url || '');
  if (!METODE_AMAN.has(metode) && !tanpaCsrf) {
    const csrf = await pastikanTokenCsrf();
    if (csrf) config.headers['X-CSRF-Token'] = csrf;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    const isLoginCall = error.config?.url?.includes('/auth/login');
    if (error.response?.status === 401 && !isLoginCall) akhiriSesiKedaluwarsa();
    return Promise.reject(error);
  }
);
