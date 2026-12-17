// Pintu tunggal ke backend. Fungsi per domain ada di `endpoint/`; objek `api` tetap satu agar pemanggil tidak berubah.
// Klien HTTP, CSRF, dan penanganan 401 ada di `endpoint/http.ts`. Daftar kunci `api` dikunci oleh tests/komponen/api.
import { apiAuth } from './endpoint/auth';
import { apiPerusahaan } from './endpoint/perusahaan';
import { apiEvaluasi } from './endpoint/evaluasi';
import { apiPengguna } from './endpoint/pengguna';
import { apiAiConfig } from './endpoint/aiConfig';
import { apiChat } from './endpoint/chat';
import { apiTemplat } from './endpoint/templat';
import { apiKb } from './endpoint/kb';
import { apiIzinRole } from './endpoint/izinRole';
import { apiKategori } from './endpoint/kategori';
import { apiKatalog } from './endpoint/katalog';

export { aturTokenCsrf } from './endpoint/http';

export const api = {
  ...apiAuth,
  ...apiPerusahaan,
  ...apiEvaluasi,
  ...apiPengguna,
  ...apiAiConfig,
  ...apiChat,
  ...apiTemplat,
  ...apiKb,
  ...apiIzinRole,
  ...apiKategori,
  ...apiKatalog,
};
