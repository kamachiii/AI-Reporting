import { test, expect } from '@playwright/test';

const origin = 'http://localhost:5173';

test('admin is notified when a deduplicated incident happens again', async ({ page }) => {
  const consoleErrors = [];
  page.on('pageerror', error => consoleErrors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()); });
  await page.clock.install();
  await page.addInitScript(() => {
    localStorage.setItem('user_data', JSON.stringify({ role: 'admin', username: 'e2e-admin' }));
  });

  let occurrences = 1;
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
      await route.fulfill({ status: 200, headers, body: JSON.stringify({
        open_count: 1,
        latest_activity: { id: 9, occurrence_count: occurrences, last_seen_at: `2026-11-04T00:00:0${occurrences}Z` },
      }) });
      return;
    }
    if (path === '/admin/errors') {
      await route.fulfill({ status: 200, headers, body: JSON.stringify({ data: [], total: 0, limit: 100, offset: 0, status: 'open' }) });
      return;
    }
    await route.fulfill({ status: 200, headers, body: '{}' });
  });

  await page.goto(`${origin}/admin/error-alert`);
  await expect(page.getByRole('button', { name: '1 insiden belum ditangani' })).toBeVisible();
  await expect(page.getByText('Tidak ada insiden yang menunggu penanganan.')).toBeVisible();

  occurrences = 2;
  await page.clock.fastForward(15000);
  await expect(page.getByText('Ada kegagalan baru tercatat. Periksa tab Error & Alert.')).toBeVisible();
  expect(consoleErrors).toEqual([]);
});
