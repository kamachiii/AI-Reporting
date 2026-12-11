// QA Tahap 1-D (Admin): render 5 tab + 0 console error + screenshot +
// modal non-destruktif + RBAC UI + budget performa.
import { test, expect } from '@playwright/test';
import fs from 'fs';

const SHOT = 'test-results/qa-admin';
fs.mkdirSync(SHOT, { recursive: true });

const TABS = [
  ['perusahaan-cabang', 'Perusahaan & Cabang'],
  ['database-tenant', 'Database & Tenant'],
  ['ai-config', 'Penyedia & Model AI'],
  ['pengguna', 'Pengguna'],
  ['audit-log', 'Log Aktivitas'],
];

async function loginAdmin(page) {
  await page.goto('/admin/perusahaan-cabang');
  await page.evaluate(() => { localStorage.clear(); sessionStorage.clear(); });
  await page.goto('/admin/perusahaan-cabang');
  await page.locator('input[type="text"], input:not([type])').first().fill('admin');
  await page.locator('input[type="password"]').fill('admin123');
  const t0 = Date.now();
  await page.getByRole('button', { name: /masuk/i }).click();
  await expect(page.locator('aside')).toBeVisible({ timeout: 15000 });
  return Date.now() - t0;
}

test.describe.serial('QA-1D: Admin aman & sehat', () => {
  let consoleErrors;
  let pageErrors;

  test.beforeEach(async ({ page }) => {
    consoleErrors = [];
    pageErrors = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text().slice(0, 200));
    });
    page.on('pageerror', (err) => pageErrors.push(String(err).slice(0, 200)));
  });

  test.afterEach(async () => {
    expect(pageErrors, 'tidak boleh ada pageerror').toEqual([]);
    expect(consoleErrors.filter((e) => !e.includes('favicon')), 'tidak boleh ada console error').toEqual([]);
  });

  test('QA-A01 login admin dalam budget + 5 tab render tanpa error', async ({ page }) => {
    const dtLogin = await loginAdmin(page);
    console.log(`login admin: ${dtLogin}ms (budget 5000ms)`);
    expect(dtLogin).toBeLessThan(5000);
    for (const [slug, heading] of TABS) {
      const t0 = Date.now();
      await page.goto(`/admin/${slug}`);
      await expect(page.getByRole('heading', { name: heading }).first()).toBeVisible({ timeout: 15000 });
      const dt = Date.now() - t0;
      console.log(`tab ${slug}: ${dt}ms`);
      await page.screenshot({ path: `${SHOT}/tab-${slug}.png` });
    }
  });

  test('QA-A02 modal utama terbuka & tertutup tanpa simpan', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/perusahaan-cabang');
    await page.getByRole('button', { name: /tambah perusahaan/i }).click();
    await expect(page.locator('.fixed.inset-0').last()).toBeVisible();
    await page.keyboard.press('Escape');
    await page.getByRole('tab', { name: /Cabang \/ Dealer/ }).click();
    await page.getByRole('button', { name: /tambah cabang/i }).click();
    await expect(page.locator('.fixed.inset-0').last()).toBeVisible();
    await page.keyboard.press('Escape');
    await page.goto('/admin/pengguna');
    await page.getByRole('button', { name: /tambah (pengguna|user)/i }).click();
    await expect(page.locator('.fixed.inset-0').last()).toBeVisible();
    await page.keyboard.press('Escape');
  });

  test('QA-A02b halaman Pengetahuan: 3 sub-tab tampil', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/basis-pengetahuan');
    await expect(page.getByRole('heading', { name: 'Knowledge Base' }).first()).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /^Glosarium Perusahaan$/i }).click();
    await expect(page.getByRole('heading', { name: /Glosarium Perusahaan/ })).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /^KB Global$/i }).click();
    await expect(page.getByText('Global Knowledge Base')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /^KB per Tenant$/i }).click();
    await expect(page.getByRole('heading', { name: 'Pengetahuan cabang' })).toBeVisible({ timeout: 15000 });
    await page.screenshot({ path: `${SHOT}/tab-pengetahuan.png` });
  });

  test('QA-A04 aksi admin tercatat di Log Aktivitas (QA1-01)', async ({ page }) => {
    await loginAdmin(page);
    // Review 4.5: token ada di cookie HttpOnly. page.request berbagi cookie dengan halaman; token CSRF dari /auth/me.
    const api = new URL(page.url()).hostname === 'localhost' ? 'http://localhost:8000' : 'http://127.0.0.1:8000';
    const { csrf_token: csrf } = await (await page.request.get(`${api}/auth/me`)).json();
    const hdr = { 'X-CSRF-Token': csrf };
    await page.request.post(`${api}/admin/companies`, { headers: hdr, data: { code: 'QAE2E', name: 'QA E2E Co' } });
    await page.request.delete(`${api}/admin/companies/QAE2E`, { headers: hdr });
    await page.goto('/admin/audit-log');
    await expect(page.getByRole('heading', { name: 'Log Aktivitas' }).first()).toBeVisible({ timeout: 15000 });
    await page.getByRole('searchbox', { name: 'Cari log aktivitas' }).or(page.getByLabel('Cari log aktivitas')).first().fill('QAE2E');
    await page.getByRole('button', { name: 'Cari', exact: true }).click();
    await expect(page.getByText('[company-create] QAE2E').first()).toBeVisible({ timeout: 15000 });
    await expect(page.getByText('[company-delete] QAE2E').first()).toBeVisible();
    await page.screenshot({ path: `${SHOT}/tab-audit-admin.png` });
  });

  test('QA-A05 tab Knowledge Base terpisah + editor termuat', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/basis-pengetahuan');
    await expect(page.getByRole('heading', { name: 'Knowledge Base' }).first()).toBeVisible({ timeout: 15000 });
    await expect(page.getByRole('button', { name: /KB per Tenant/i })).toBeVisible();
    await page.getByRole('button', { name: /^KB Global$/i }).click();
    await expect(page.getByText('Global Knowledge Base')).toBeVisible({ timeout: 15000 });
    await page.screenshot({ path: `${SHOT}/tab-basis-pengetahuan.png` });
  });

  test('QA-A06 Database & Tenant bersih dari KB', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/database-tenant');
    await page.waitForTimeout(1200);
    const main = (await page.locator('main').innerText()).toLowerCase();
    expect(main).not.toContain('global kb');
    expect(main).not.toContain('knowledge base');
    await page.screenshot({ path: `${SHOT}/tab-database-tenant-bersih.png` });
  });

  test('QA-A03 role user tidak bisa membuka halaman admin (RBAC UI)', async ({ page }) => {
    // Sesi pengguna biasa ditiru: server tetap menolak lewat guard, yang diuji di sini adalah UI.
    await page.addInitScript(() => {
      localStorage.setItem('user_data', JSON.stringify({ role: 'user', username: 'e2e-user', branch_code: 'JKT_01' }));
    });
    await page.route(/^http:\/\/(127\.0\.0\.1|localhost):8000\//, async (route) => {
      const request = route.request();
      const headers = {
        'access-control-allow-origin': request.headers().origin || 'http://localhost:5173',
        'access-control-allow-headers': 'content-type,x-csrf-token', 'access-control-allow-credentials': 'true',
        'access-control-allow-methods': 'GET,POST,PUT,PATCH,DELETE,OPTIONS',
        'content-type': 'application/json',
      };
      if (request.method() === 'OPTIONS') { await route.fulfill({ status: 204, headers }); return; }
      const path = new URL(request.url()).pathname;
      const body = path === '/auth/me' ? { role: 'user', username: 'e2e-user', branch_code: 'JKT_01', csrf_token: 'e2e-csrf' }
        : path === '/chat/branches' ? { branches: [{ code: 'JKT_01', name: 'Jakarta' }] }
          : path === '/chat/conversations' || path === '/chat/templates' ? [] : {};
      await route.fulfill({ status: 200, headers, body: JSON.stringify(body) });
    });
    await page.goto('/admin/pengguna');
    await expect(page.getByPlaceholder('Ajukan pertanyaan…')).toBeVisible({ timeout: 10000 });
    const body = (await page.locator('body').innerText()).toLowerCase();
    expect(body).not.toContain('panel admin');
    expect(body).not.toContain('tambah pengguna');
    await page.screenshot({ path: `${SHOT}/rbac-user-blokir.png` });
  });

  test('QA-A07 Role Perusahaan: pilih role, cari kategori, 0 console error', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/role-perusahaan');
    await expect(page.getByRole('heading', { name: 'Role perusahaan' })).toBeVisible({ timeout: 15000 });
    await expect(page.getByRole('heading', { name: /^Hak kategori/ })).toBeVisible({ timeout: 15000 });
    const cari = page.getByLabel('Cari kategori');
    await cari.fill('keuangan');
    await expect(page.getByText(/Keuangan/i).first()).toBeVisible();
    await cari.fill('');
    await page.screenshot({ path: `${SHOT}/tab-role-perusahaan.png` });
  });

  test('QA-A08 Pengguna: cari pengguna dan buka-tutup modal Tambah pengguna', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/pengguna');
    await expect(page.locator('#user-search')).toBeVisible({ timeout: 15000 });

    await page.locator('#user-search').fill('tester');
    await expect(page.getByText('tester01').first()).toBeVisible();
    await page.locator('#user-search').fill('');

    // Admin sistem diangkat lewat Delegasi Admin; modal ini hanya untuk akun dan role cabang.
    await page.getByRole('button', { name: /Tambah pengguna/i }).click();
    const modal = page.getByRole('dialog');
    await expect(modal).toBeVisible();
    await expect(modal.getByRole('button', { name: /Buat User/i })).toBeVisible();
    await modal.getByRole('button', { name: /Batal/i }).click();
    await expect(modal).toBeHidden();
  });
});
