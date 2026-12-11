import { test, expect } from '@playwright/test';

const origin = 'http://localhost:5173';

test('error center pagination reaches incidents beyond the first 100', async ({ page }) => {
  const consoleErrors = [];
  page.on('pageerror', error => consoleErrors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()); });
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.addInitScript(() => {
    localStorage.setItem('user_data', JSON.stringify({ role: 'admin', username: 'e2e-admin' }));
  });

  const offsets = [];
  const row = id => ({ id, category: 'provider_error', code: 'provider_failure',
    cause_type: 'unknown', reason_code: 'provider_failure', branch_code: 'BR_01',
    role: null, summary: 'Permintaan ke penyedia AI gagal.', first_seen_at: '2026-11-04T00:00:00Z',
    last_seen_at: '2026-11-04T00:00:01Z', occurrence_count: 1, status: 'open', last_audit_id: null });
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
      await route.fulfill({ status: 200, headers, body: JSON.stringify({ open_count: 101, latest_activity: { id: 101, occurrence_count: 1, last_seen_at: '2026-11-04T00:00:01Z' } }) });
      return;
    }
    if (path === '/admin/errors') {
      const url = new URL(request.url());
      const offset = Number(url.searchParams.get('offset') || 0);
      offsets.push(offset);
      const data = Array.from({ length: Math.min(100, 101 - offset) }, (_, index) => row(offset + index + 1));
      await route.fulfill({ status: 200, headers, body: JSON.stringify({ data, total: 101, limit: 100, offset, status: 'open' }) });
      return;
    }
    await route.fulfill({ status: 200, headers, body: '{}' });
  });

  await page.goto(`${origin}/admin/error-alert`);
  await expect(page.getByText('Menampilkan 1–100 dari 101 insiden.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Sebelumnya' })).toBeDisabled();
  await page.getByRole('button', { name: 'Berikutnya' }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByText('Menampilkan 101–101 dari 101 insiden.')).toBeVisible();
  await expect.poll(() => offsets.at(-1)).toBe(100);
  await page.getByRole('button', { name: 'Sebelumnya' }).click();
  await expect(page.getByText('Menampilkan 1–100 dari 101 insiden.')).toBeVisible();
  await expect.poll(() => offsets.at(-1)).toBe(0);
  expect(consoleErrors).toEqual([]);
});
