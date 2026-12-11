import { test, expect } from '@playwright/test';

const origins = [
  { origin: 'http://localhost:5173', width: 1366 },
  { origin: 'http://127.0.0.1:5173', width: 390 },
];
const longDatabaseName = `tenant_${'very_long_database_segment_'.repeat(8)}`;

for (const { origin, width } of origins) {
  test(`branch detail works at ${origin} (${width}px)`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.addInitScript(() => {
      localStorage.setItem('user_data', JSON.stringify({ role: 'admin', username: 'e2e-admin' }));
    });

    await page.route(/^http:\/\/(127\.0\.0\.1|localhost):8000\//, async (route) => {
      const request = route.request();
      const requestOrigin = request.headers().origin || origin;
      const corsHeaders = {
        'access-control-allow-origin': requestOrigin,
        'access-control-allow-headers': 'content-type,x-csrf-token', 'access-control-allow-credentials': 'true',
        'access-control-allow-methods': 'GET,POST,PUT,DELETE,OPTIONS',
        'content-type': 'application/json',
      };
      if (request.method() === 'OPTIONS') {
        await route.fulfill({ status: 204, headers: corsHeaders });
        return;
      }

      const path = new URL(request.url()).pathname;

      // Aplikasi menyegarkan profil dari /auth/me saat dimuat; tanpa jawaban ini profil admin tertimpa kosong.
      if (path === '/auth/me') {
        await route.fulfill({ status: 200, headers: corsHeaders, body: JSON.stringify({ role: 'admin', username: 'e2e-admin', csrf_token: 'e2e-csrf' }) });
        return;
      }
      const bodies = {
        '/admin/companies': [{ code: 'MOCK_CO', name: 'Mock Company' }],
        '/admin/branches': [{ code: 'MOCK_BR', name: 'Mock Branch', company_code: 'MOCK_CO', is_active: true }],
        '/admin/tenants': [{
          branch_code: 'MOCK_BR',
          db_connection_id: 1,
          db_name_label: longDatabaseName,
          db_host: '127.0.0.1',
          db_port: 5432,
          db_name: longDatabaseName,
          db_username: 'mock_db_user',
          db_engine: 'postgresql',
        }],
        '/admin/db-connections': [{ id: 1, name: longDatabaseName, db_name: longDatabaseName, engine: 'postgresql', is_active: true, used_by: 1 }],
        '/admin/db-connections/status': { '1': { status: 'connected' } },
      };
      await route.fulfill({
        status: 200,
        headers: corsHeaders,
        body: JSON.stringify(bodies[path] ?? {}),
      });
    });

    await page.goto(`${origin}/admin/perusahaan-cabang`);
    await expect(page.getByRole('heading', { name: 'Perusahaan & Cabang' })).toBeVisible();
    await page.getByRole('tab', { name: /Cabang \/ Dealer/ }).click();
    await expect(page.getByText(longDatabaseName, { exact: true })).toBeVisible();
    await page.getByRole('button', { name: 'Aksi lainnya untuk MOCK_BR' }).click();
    await page.getByRole('button', { name: 'Lihat Detail' }).click();

    await expect(page.getByText('Username DB')).toBeVisible();
    await expect(page.getByText('mock_db_user', { exact: true })).toBeVisible();
    await expect(page.getByText(longDatabaseName, { exact: true }).last()).toBeVisible();

    const modal = page.locator('.fixed.inset-0 > div').last();
    await expect.poll(() => modal.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

    await page.getByRole('button', { name: 'Tutup detail cabang' }).click();
    await expect(page.getByText('Username DB')).toHaveCount(0);

    await page.getByRole('button', { name: 'Ganti database MOCK_BR' }).click();
    const picker = page.locator('.fixed.inset-0 > div').last();
    const databaseCard = picker.getByRole('button').filter({ hasText: longDatabaseName });
    await expect(databaseCard).toBeVisible();
    await expect(databaseCard.getByText(longDatabaseName, { exact: true }).first()).toBeVisible();
    await expect.poll(() => picker.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
    await expect.poll(() => databaseCard.evaluate((card) =>
      [...card.querySelectorAll('span[title]')].every((element) => element.scrollWidth <= element.clientWidth),
    )).toBe(true);
    await page.getByRole('button', { name: 'Tutup pemilih database' }).click();
    await expect(page.getByRole('button', { name: 'Tutup pemilih database' })).toHaveCount(0);
  });
}
