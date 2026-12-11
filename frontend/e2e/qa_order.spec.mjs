import { test, expect } from '@playwright/test';

// Susunan bilah alat Database & Tenant: tab jenis pengelolaan di kepala bagian,
// lalu di baris bawahnya pencarian, Perbarui status, dan aksi utama paling kanan.
async function masukAdmin(page) {
  await page.goto('/');
  await page.locator('input[type="text"], input:not([type])').first().fill('admin');
  await page.locator('input[type="password"]').fill('admin123');
  const respons = page.waitForResponse((r) => r.url().includes('/auth/login'));
  await page.getByRole('button', { name: /masuk/i }).click();
  expect((await respons).ok()).toBe(true);
  await expect(page.locator('aside')).toBeVisible({ timeout: 15000 });
}

test('urutan bilah alat Database & Tenant', async ({ page }) => {
  await masukAdmin(page);
  await page.goto('/admin/database-tenant');
  const tab = page.getByRole('tablist', { name: 'Jenis pengelolaan' });
  const cari = page.locator('#tenant-search');
  const perbarui = page.getByRole('button', { name: /Perbarui status/ });
  const aksi = page.getByRole('button', { name: /Daftarkan Database/ });
  for (const el of [tab, cari, perbarui, aksi]) await expect(el).toBeVisible({ timeout: 15000 });

  const [kTab, kCari, kPerbarui, kAksi] = await Promise.all([tab, cari, perbarui, aksi].map((el) => el.boundingBox()));
  expect(kTab.y).toBeLessThan(kCari.y);
  expect(kCari.x).toBeLessThan(kPerbarui.x);
  expect(kPerbarui.x).toBeLessThan(kAksi.x);
});
