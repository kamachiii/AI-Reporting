import { test, expect } from '@playwright/test';

async function performLogin(page, username, password) {
  await page.goto('/');
  await page.evaluate(() => {
    localStorage.clear();
    sessionStorage.clear();
  });
  await page.goto('/');
  await page.locator('input[type="text"], input:not([type])').first().fill(username);
  await page.locator('input[type="password"]').fill(password);
  // Tunggu respons login dan profil tersimpan, bukan jeda tetap: pindah halaman
  // sebelum login selesai membatalkan permintaannya.
  const respons = page.waitForResponse((r) => r.url().includes('/auth/login'));
  await page.getByRole('button', { name: /masuk/i }).click();
  expect((await respons).ok()).toBe(true);
  await page.waitForFunction(() => Boolean(localStorage.getItem('user_data')));
}

test.describe('Comprehensive End-to-End Page Testing', () => {

  test('1. Halaman Login: validasi login gagal & sukses admin', async ({ page }) => {
    await page.goto('/');
    await page.evaluate(() => {
      localStorage.clear();
      sessionStorage.clear();
    });
    await page.goto('/');
    await expect(page.getByRole('heading', { name: /dms ai platform/i })).toBeVisible();

    // Password salah
    await page.locator('input[type="text"], input:not([type])').first().fill('admin');
    await page.locator('input[type="password"]').fill('passwordsalah123');
    await page.getByRole('button', { name: /masuk/i }).click();
    await expect(page.getByText(/gagal|salah|invalid|unauthorized/i)).toBeVisible({ timeout: 5000 });

    // Password benar
    await page.locator('input[type="password"]').fill('admin123');
    await page.getByRole('button', { name: /masuk/i }).click();
    // Admin sistem mendarat di Dashboard.
    await expect(page).toHaveURL(/admin\/dashboard/, { timeout: 10000 });
    await expect(page.locator('aside')).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
  });

  test('2. Admin: Halaman Perusahaan & Cabang', async ({ page }) => {
    await performLogin(page, 'admin', 'admin123');
    await page.goto('/admin/perusahaan-cabang');
    await expect(page.getByRole('heading', { name: 'Perusahaan & Cabang' })).toBeVisible();

    // Modal Tambah Perusahaan
    await page.getByRole('button', { name: /tambah perusahaan/i }).click();
    await expect(page.locator('.fixed.inset-0').last()).toBeVisible();
    await page.keyboard.press('Escape');

    // Switch ke Tab Cabang / Dealer
    await page.getByRole('tab', { name: /Cabang \/ Dealer/ }).click();
    await expect(page.getByRole('button', { name: /tambah cabang/i })).toBeVisible();
  });

  test('3. Admin: Halaman Database & Tenant', async ({ page }) => {
    await performLogin(page, 'admin', 'admin123');
    await page.goto('/admin/database-tenant');
    await expect(page.getByRole('heading', { name: 'Database & Tenant' })).toBeVisible();
    await expect(page.getByText(/database/i).first()).toBeVisible();
  });

  test('4. Admin: Halaman Penyedia & Model AI', async ({ page }) => {
    await performLogin(page, 'admin', 'admin123');
    await page.goto('/admin/ai-config');
    await expect(page.getByRole('heading', { name: 'Penyedia & Model AI' })).toBeVisible();
    await expect(page.getByRole('button', { name: /tambah konfigurasi/i })).toBeVisible();
    await expect(page.locator('#aiconfig-search')).toBeVisible();
  });

  test('5. Admin: Halaman Pengguna', async ({ page }) => {
    await performLogin(page, 'admin', 'admin123');
    await page.goto('/admin/pengguna');
    await expect(page.getByRole('heading', { name: 'Pengguna', exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: /tambah pengguna/i })).toBeVisible();
    await expect(page.locator('#user-search')).toBeVisible();
  });

  test('6. Admin: Halaman Log (Aktivitas, Panggilan LLM, Query SQL, Tindakan Admin)', async ({ page }) => {
    await performLogin(page, 'admin', 'admin123');
    await page.goto('/admin/audit-log');
    await expect(page.getByRole('heading', { name: 'Log', exact: true })).toBeVisible();
    await expect(page.getByText('Riwayat aktivitas')).toBeVisible({ timeout: 15000 });

    const jenis = page.getByRole('navigation', { name: 'Jenis log' });
    for (const [label, path, daftar] of [
      ['Panggilan LLM', 'llm', 'Daftar panggilan llm'],
      ['Query SQL', 'sql', 'Daftar query sql'],
      ['Tindakan Admin', 'admin', 'Daftar tindakan admin'],
    ]) {
      await jenis.getByRole('link', { name: label, exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`/admin/audit-log/${path}`));
      await expect(page.getByRole('region', { name: daftar })).toBeVisible({ timeout: 15000 });
    }
  });

  test('7. User Workspace: cabang aktif, kolom pertanyaan, template, & logout', async ({ page }) => {
    // Sesi pengguna biasa ditiru: akun chat di basis data berbeda per lingkungan.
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
      const bodies = {
        '/auth/me': { role: 'user', username: 'e2e-user', branch_code: 'JKT_01', csrf_token: 'e2e-csrf' },
        '/chat/branches': { branches: [{ code: 'JKT_01', name: 'Jakarta' }] },
        '/chat/conversations': [],
        '/chat/templates': [],
      };
      await route.fulfill({ status: 200, headers, body: JSON.stringify(bodies[path] ?? {}) });
    });
    await page.goto('/');

    await expect(page.getByPlaceholder('Ajukan pertanyaan…')).toBeVisible({ timeout: 10000 });
    await expect(page.getByText('Terhubung ke Jakarta (JKT_01)')).toBeVisible();
    await expect(page.getByRole('button', { name: /template/i }).first()).toBeVisible();

    await page.getByRole('button', { name: /keluar/i }).click();
    await expect(page.getByRole('button', { name: /masuk/i })).toBeVisible({ timeout: 5000 });
  });

});
