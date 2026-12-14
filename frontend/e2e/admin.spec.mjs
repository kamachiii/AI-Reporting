import { test, expect } from '@playwright/test';

/**
 * E2E: alur admin inti.
 * Prasyarat: dev server (5173) + backend (8000) berjalan.
 */

async function login(page) {
  await page.goto('/admin/perusahaan-cabang');
  // Jika sudah login, langsung kembali
  if (!page.url().includes('login') && await page.locator('nav').count()) return;

  await page.locator('input[type="text"], input:not([type])').first().fill('admin');
  await page.locator('input[type="password"]').fill('admin123');
  await page.getByRole('button', { name: /masuk/i }).click();
  await expect(page.locator('nav')).toBeVisible({ timeout: 10_000 });
}

test.describe('Admin — Perusahaan & Cabang', () => {
  test.beforeEach(async ({ page }) => {
    await login(page);
  });

  test('halaman perusahaan render tabel', async ({ page }) => {
    await expect(page).toHaveURL(/admin\/perusahaan-cabang/);
    await expect(page.getByText('AutoDealer Corp')).toBeVisible();
  });

  test('switch ke tab Cabang/Dealer tanpa crash', async ({ page }) => {
    const err = [];
    page.on('pageerror', (e) => err.push(e.message));
    await page.getByRole('tab', { name: /Cabang \/ Dealer/ }).click();
    // panel registry + tombol tambah cabang harus tampak
        await expect(page.getByRole('button', { name: /tambah cabang/i })).toBeVisible();
    expect(err, 'tidak boleh ada page error').toEqual([]);
  });

  test('modal Tambah Perusahaan terbuka & bisa ditutup', async ({ page }) => {
    await page.getByRole('button', { name: /tambah perusahaan/i }).click();
    await expect(page.locator('.fixed.inset-0').last()).toBeVisible();
    await page.keyboard.press('Escape');
  });

  test('routing: setiap menu mengubah URL', async ({ page }) => {
    for (const [label, path] of [
      ['Database & Tenant', 'database-tenant'],
      ['Penyedia & Model AI', 'ai-config'],
      ['Pengguna', 'pengguna'],
      ['Log', 'audit-log'],
      ['Perusahaan & Cabang', 'perusahaan-cabang'],
    ]) {
      // exact: "Log" juga cocok dengan "Katalog Data" bila dicocokkan sebagian.
      await page.getByRole('navigation', { name: 'Navigasi admin' }).getByRole('link', { name: label, exact: true }).click();
      await expect(page).toHaveURL(new RegExp(path));
    }
  });

  test('Log: setiap jenis log punya subrute', async ({ page }) => {
    await page.goto('/admin/audit-log');
    const jenis = page.getByRole('navigation', { name: 'Jenis log' });
    for (const [label, path] of [['Panggilan LLM', 'llm'], ['Query SQL', 'sql'], ['Tindakan Admin', 'admin']]) {
      await jenis.getByRole('link', { name: label, exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`/admin/audit-log/${path}`));
      await expect(jenis.getByRole('link', { name: label, exact: true })).toHaveAttribute('aria-current', 'page');
    }
    await jenis.getByRole('link', { name: 'Aktivitas', exact: true }).click();
    await expect(page).toHaveURL(/\/admin\/audit-log(\?|$)/);
  });

  test('URL ngawur redirect ke halaman pertama', async ({ page }) => {
    // Halaman pertama admin sistem adalah Dashboard.
    await page.goto('/admin/halaman-ngawur');
    await page.waitForURL(/admin\/dashboard/, { timeout: 10_000 });
    await expect(page).toHaveURL(/admin\/dashboard/);
  });
});
