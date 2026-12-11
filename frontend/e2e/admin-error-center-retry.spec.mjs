import { test, expect } from '@playwright/test';

const origin = 'http://localhost:5173';

test('error center exposes retry after a temporary API failure on mobile', async ({ page }) => {
  const consoleErrors = [];
  page.on('pageerror', error => consoleErrors.push(error.message));
  page.on('console', message => {
    if (message.type() === 'error' && !message.text().includes('status of 503')) consoleErrors.push(message.text());
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => {
    localStorage.setItem('user_data', JSON.stringify({ role: 'admin', username: 'e2e-admin' }));
  });

  let listAttempt = 0;
  let shouldRecover = false;
  await page.route(/^http:\/\/(127\.0\.0\.1|localhost):8000\//, async route => {
    const request = route.request();
    const headers = {
      'access-control-allow-origin': request.headers().origin || origin,
      'access-control-allow-headers': 'content-type,x-csrf-token', 'access-control-allow-credentials': 'true',
      'access-control-allow-methods': 'GET,POST,PUT,PATCH,DELETE,OPTIONS',
      'content-type': 'application/json',
    };
    if (request.method() === 'OPTIONS') {
      await route.fulfill({ status: 204, headers });
      return;
    }
    const path = new URL(request.url()).pathname;
    // Aplikasi menyegarkan profil dari /auth/me saat dimuat; tanpa jawaban ini profil admin tertimpa kosong.
    if (path === '/auth/me') {
      await route.fulfill({ status: 200, headers: headers, body: JSON.stringify({ role: 'admin', username: 'e2e-admin', csrf_token: 'e2e-csrf' }) });
      return;
    }
    if (path === '/admin/errors/summary') {
      await route.fulfill({ status: 200, headers, body: JSON.stringify({ open_count: 0, latest_activity: null }) });
      return;
    }
    if (path === '/admin/errors') {
      listAttempt += 1;
      if (!shouldRecover) {
        await route.fulfill({ status: 503, headers, body: JSON.stringify({ detail: 'unavailable' }) });
        return;
      }
      await route.fulfill({ status: 200, headers, body: JSON.stringify({ data: [], total: 0, limit: 100, offset: 0, status: 'open' }) });
      return;
    }
    await route.fulfill({ status: 200, headers, body: '{}' });
  });

  await page.goto(`${origin}/admin/error-alert`);
  await expect(page.getByRole('alert')).toContainText('Pusat error belum berhasil dimuat.');
  const failedAttempts = listAttempt;
  shouldRecover = true;
  await page.getByRole('alert').getByRole('button', { name: 'Coba lagi' }).click();
  await expect.poll(() => listAttempt).toBeGreaterThan(failedAttempts);
  await expect(page.getByText('Tidak ada insiden yang menunggu penanganan.')).toBeVisible();
  await expect(page.getByRole('alert')).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  expect(listAttempt).toBeGreaterThan(failedAttempts);
  expect(consoleErrors).toEqual([]);
});
