import { test, expect } from '@playwright/test';

// QA cepat: tab Database | Pemetaan cabang mengganti aksi utama; Perbarui status tetap ada.
async function masukAdmin(page) {
  await page.goto('/');
  await page.locator('input[type="text"], input:not([type])').first().fill('admin');
  await page.locator('input[type="password"]').fill('admin123');
  const respons = page.waitForResponse((r) => r.url().includes('/auth/login'));
  await page.getByRole('button', { name: /masuk/i }).click();
  expect((await respons).ok()).toBe(true);
  await expect(page.locator('aside')).toBeVisible({ timeout: 15000 });
}

test('toolbar Database & Tenant: tab -> aksi -> perbarui status', async ({ page }, testInfo) => {
  await masukAdmin(page);
  await page.goto('/admin/database-tenant');
  const tab = page.getByRole('tablist', { name: 'Jenis pengelolaan' });
  await expect(tab).toBeVisible({ timeout: 15000 });
  await expect(page.getByRole('button', { name: /Daftarkan Database/ })).toBeVisible();

  await tab.getByRole('tab', { name: /Pemetaan cabang/ }).click();
  await expect(page.getByRole('button', { name: /Hubungkan Cabang/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /Daftarkan Database/ })).toBeHidden();
  // Label tombol menjadi "Memeriksa…" selama status sedang diperiksa.
  await expect(page.getByRole('button', { name: /Perbarui status|Memeriksa/ })).toBeVisible();

  await page.screenshot({ path: testInfo.outputPath('qa-toolbar.png') });
});
