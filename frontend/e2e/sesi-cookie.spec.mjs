// Review 4.5 (CR-M18): E2E sesi cookie HttpOnly + CSRF terhadap backend lokal (uvicorn 8000) dan Vite 5173.
// Kredensial sama dengan qa_admin.spec.mjs (akun admin lokal). Tidak mengubah data: permintaan tulis yang dipakai
// sengaja berisi body tidak valid (422) supaya hanya lapisan auth/CSRF yang diuji.
import { test, expect } from '@playwright/test';

const WEB = 'http://127.0.0.1:5173';
const API = 'http://127.0.0.1:8000';
// PW_CHANNEL=msedge memakai Edge terpasang bila browser bawaan Playwright belum diunduh.
test.use({ baseURL: WEB, ...(process.env.PW_CHANNEL ? { channel: process.env.PW_CHANNEL } : {}) });

async function login(page) {
  await page.goto('/');
  await page.evaluate(() => { localStorage.clear(); sessionStorage.clear(); });
  await page.goto('/');
  await page.locator('input[type="text"], input:not([type])').first().fill('admin');
  await page.locator('input[type="password"]').fill('admin123');
  await page.getByRole('button', { name: /masuk/i }).click();
  await expect(page.locator('aside')).toBeVisible({ timeout: 15000 });
}

const cookieSesi = async (page) => (await page.context().cookies(API)).find((c) => c.name === 'dms_sesi');

test('login memakai cookie HttpOnly, tanpa token di localStorage, dan bertahan setelah muat ulang', async ({ page }) => {
  await login(page);
  const cookie = await cookieSesi(page);
  expect(cookie?.httpOnly).toBe(true);
  expect(cookie?.sameSite).toBe('Lax');
  const isi = await page.evaluate(() => JSON.stringify({ ...localStorage }));
  expect(isi).not.toContain(cookie.value);
  expect(isi).not.toContain('access_token');
  expect(isi).not.toContain('csrf_token');
  expect(await page.evaluate(() => document.cookie)).not.toContain('dms_sesi');
  await page.reload();
  await expect(page.locator('aside')).toBeVisible({ timeout: 15000 });
});

test('permintaan tulis lewat cookie butuh X-CSRF-Token', async ({ page }) => {
  await login(page);
  const hasil = await page.evaluate(async (api) => {
    const kirim = (headers) => fetch(`${api}/admin/companies`, {
      method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json', ...headers }, body: '{}' });
    const me = await (await fetch(`${api}/auth/me`, { credentials: 'include' })).json();
    const tanpa = await kirim({});
    const palsu = await kirim({ 'X-CSRF-Token': '0'.repeat(64) });
    const benar = await kirim({ 'X-CSRF-Token': me.csrf_token });
    return { ada: Boolean(me.csrf_token), tanpa: tanpa.status, palsu: palsu.status, benar: benar.status };
  }, API);
  // 422 = lolos auth dan CSRF, ditolak validasi body kosong (tidak ada data yang dibuat).
  expect(hasil).toEqual({ ada: true, tanpa: 403, palsu: 403, benar: 422 });
});

test('aksi tulis dari UI tetap berjalan setelah muat ulang (token CSRF dimuat ulang dari /auth/me)', async ({ page }) => {
  await login(page);
  await page.reload();
  await expect(page.locator('aside')).toBeVisible({ timeout: 15000 });
  const respons = page.waitForResponse((r) => r.url() === `${API}/admin/companies` && r.request().method() === 'POST');
  await page.evaluate(async () => {
    const { api } = await import('/src/services/api.js');
    await api.createCompany({}).catch(() => {});
  });
  const r = await respons;
  expect(r.status()).toBe(422);
  expect(r.request().headers()['x-csrf-token']).toMatch(/^[0-9a-f]{64}$/);
});

test('logout menghapus cookie dan kembali ke halaman login', async ({ page }) => {
  await login(page);
  const keluar = page.waitForResponse((r) => r.url() === `${API}/auth/logout`);
  await page.getByRole('button', { name: /keluar|logout/i }).first().click();
  expect((await keluar).status()).toBe(200);
  await expect(page.getByRole('button', { name: /masuk/i })).toBeVisible();
  expect(await cookieSesi(page)).toBeUndefined();
  expect(await page.evaluate(() => localStorage.getItem('user_data'))).toBeNull();
  const me = await page.evaluate(async (api) => (await fetch(`${api}/auth/me`, { credentials: 'include' })).status, API);
  expect(me).toBe(403);
});

test('sesi tidak sah (kedaluwarsa/rusak) mengembalikan ke login dengan pemberitahuan', async ({ page }) => {
  await login(page);
  await page.context().addCookies([{ name: 'dms_sesi', value: 'token-kedaluwarsa', url: API, httpOnly: true, sameSite: 'Lax' }]);
  await page.reload();
  await expect(page.getByRole('button', { name: /masuk/i })).toBeVisible({ timeout: 15000 });
  await expect(page.getByText(/sesi kamu sudah berakhir/i)).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem('user_data'))).toBeNull();
});
