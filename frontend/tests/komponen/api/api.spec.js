// Lapisan HTTP bersama (services/api.js): kontrak permukaan, token CSRF, dan penanganan sesi kedaluwarsa.
// Daftar kunci dikunci supaya pemecahan api.js per domain tidak menghilangkan atau mengganti nama satu fungsi pun.
import { beforeEach, describe, expect, it } from 'vitest';
import tercatat from './kunci-api.json';
import { api, aturTokenCsrf } from '../../../src/services/api.js';
import { API, HttpResponse, http, rekam, server } from '../server.js';

describe('permukaan api', () => {
  it('memuat persis fungsi yang tercatat (tidak ada yang hilang atau berganti nama)', () => {
    expect(Object.keys(api).sort()).toEqual(tercatat);
  });

  it('setiap anggota adalah fungsi', () => {
    for (const [nama, nilai] of Object.entries(api)) expect(typeof nilai, nama).toBe('function');
  });
});

describe('token CSRF dan sesi', () => {
  beforeEach(() => {
    aturTokenCsrf(null);
    delete window.__sesiDiakhiri;
  });

  it('permintaan baca tidak membawa X-CSRF-Token', async () => {
    let header = 'belum';
    server.use(http.get(`${API}/admin/perusahaan/ringkasan`, ({ request }) => {
      header = request.headers.get('x-csrf-token');
      return HttpResponse.json({ items: [] });
    }));
    await api.getPerusahaanRingkasan();
    expect(header).toBeNull();
  });

  it('permintaan tulis memuat token dari /auth/me lebih dulu lalu mengirimnya sebagai X-CSRF-Token', async () => {
    const dicatat = rekam('put', '/admin/roles/:role/cakupan', {});
    await api.updateRoleCakupan('kasir', { allowed_branches_mode: 'own', denied_columns: [] });
    expect(dicatat).toHaveLength(1);
    expect(dicatat[0].csrf).toBe('csrf-uji');
  });

  it('login tidak membutuhkan token dan menyimpan token baru untuk permintaan tulis berikutnya', async () => {
    let csrfLogin = 'belum';
    let adaMe = false;
    server.use(
      http.post(`${API}/auth/login`, ({ request }) => {
        csrfLogin = request.headers.get('x-csrf-token');
        return HttpResponse.json({ csrf_token: 'dari-login', user: { username: 'a' } });
      }),
      http.get(`${API}/auth/me`, () => { adaMe = true; return HttpResponse.json({ csrf_token: 'dari-me' }); }),
    );
    await api.login('a', 'b');
    expect(csrfLogin).toBeNull();
    const dicatat = rekam('put', '/admin/roles/:role/cakupan', {});
    await api.updateRoleCakupan('kasir', { allowed_branches_mode: 'own', denied_columns: [] });
    expect(dicatat[0].csrf).toBe('dari-login');
    expect(adaMe).toBe(false);
  });

  it('401 pada permintaan biasa mengakhiri sesi: profil lokal dihapus dan penanda kedaluwarsa dipasang', async () => {
    localStorage.setItem('user_data', '{"username":"a"}');
    server.use(http.get(`${API}/admin/perusahaan/ringkasan`, () => HttpResponse.json({ detail: 'x' }, { status: 401 })));
    await expect(api.getPerusahaanRingkasan()).rejects.toBeTruthy();
    expect(localStorage.getItem('user_data')).toBeNull();
    expect(sessionStorage.getItem('session_expired')).toBe('1');
  });

  it('401 pada login (kata sandi salah) tidak dianggap sesi kedaluwarsa', async () => {
    localStorage.setItem('user_data', '{"username":"a"}');
    server.use(http.post(`${API}/auth/login`, () => HttpResponse.json({ detail: 'salah' }, { status: 401 })));
    await expect(api.login('a', 'salah')).rejects.toBeTruthy();
    expect(localStorage.getItem('user_data')).toBe('{"username":"a"}');
    expect(sessionStorage.getItem('session_expired')).toBeNull();
  });

  it('logout tetap membersihkan token lokal walau jaringan gagal', async () => {
    aturTokenCsrf('lama');
    server.use(http.post(`${API}/auth/logout`, () => HttpResponse.error()));
    await expect(api.logout()).resolves.toBeUndefined();
    const dicatat = rekam('put', '/admin/roles/:role/cakupan', {});
    await api.updateRoleCakupan('kasir', { allowed_branches_mode: 'own', denied_columns: [] });
    expect(dicatat[0].csrf).toBe('csrf-uji'); // token lama dibuang, dimuat ulang dari /auth/me
  });
});
