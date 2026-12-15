// Server MSW bersama. Tes menambah handler per skenario lewat `server.use(...)`; handler di sini hanya untuk
// permintaan yang selalu terjadi (token CSRF dari /auth/me).
import { setupServer } from 'msw/node';
import { http, HttpResponse } from 'msw';

export const API = 'http://api.test';
export const server = setupServer(
  http.get(`${API}/auth/me`, () => HttpResponse.json({ csrf_token: 'csrf-uji' })),
);
export { http, HttpResponse };

// Catat permintaan yang mengubah data supaya tes bisa memeriksa isi persisnya.
export function rekam(metode, path, balasan = {}) {
  const dicatat = [];
  server.use(http[metode](`${API}${path}`, async ({ request }) => {
    let badan = null;
    try { badan = await request.clone().json(); } catch { /* tanpa badan */ }
    dicatat.push({ url: new URL(request.url), badan, csrf: request.headers.get('x-csrf-token') });
    return HttpResponse.json(balasan);
  }));
  return dicatat;
}
