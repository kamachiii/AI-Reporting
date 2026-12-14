import { test, expect } from '@playwright/test';

const origin = 'http://localhost:5173';

test('admin receives incident updates and can track a failure through resolution', async ({ page }) => {
  const consoleErrors = [];
  page.on('pageerror', error => consoleErrors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()); });
  await page.setViewportSize({ width: 1366, height: 900 });
  await page.addInitScript(() => {
    localStorage.setItem('user_data', JSON.stringify({ role: 'admin', username: 'e2e-admin' }));
  });

  let incidentStatus = 'open';
  let latestCount = 1;
  let listRequests = 0;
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
        open_count: incidentStatus === 'open' ? 1 : 0,
        latest_activity: { id: 8, occurrence_count: latestCount, last_seen_at: `2026-11-04T00:00:0${latestCount}Z` },
      }) });
      return;
    }
    if (path === '/admin/errors' && request.method() === 'GET') {
      listRequests += 1;
      const status = new URL(request.url()).searchParams.get('status') || 'open';
      const row = { id: 8, category: 'role_scope_configuration', code: 'permission_row_missing',
        cause_type: 'unknown', reason_code: 'permission_row_missing', branch_code: 'BR_01',
        role: 'sales_manager', summary: 'Verifikasi izin role gagal.', first_seen_at: '2026-11-04T00:00:00Z',
        last_seen_at: '2026-11-04T00:00:01Z', occurrence_count: latestCount,
        status: incidentStatus, last_audit_id: 44 };
      const rows = status === 'all' || status === incidentStatus ? [row] : [];
      await route.fulfill({ status: 200, headers, body: JSON.stringify({ data: rows, total: rows.length, limit: 100, offset: 0, status }) });
      return;
    }
    if (path === '/admin/errors/8/status' && request.method() === 'PATCH') {
      incidentStatus = request.postDataJSON().status;
      await route.fulfill({ status: 200, headers, body: JSON.stringify({ id: 8, status: incidentStatus }) });
      return;
    }
    await route.fulfill({ status: 200, headers, body: '{}' });
  });

  await page.goto(`${origin}/admin/error-alert`);
  await expect(page.getByRole('heading', { name: 'Pantau kegagalan aplikasi' })).toBeVisible();
  await expect(page.getByText('Verifikasi izin role gagal.')).toBeVisible();
  await expect(page.getByText('1 kali')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Tandai ditangani' })).toBeVisible();
  await page.getByRole('button', { name: 'Semua', exact: true }).click();
  await expect(page.getByText('Verifikasi izin role gagal.')).toBeVisible();
  await page.getByRole('button', { name: 'Belum ditangani', exact: true }).click();
  const loadedRequests = listRequests;
  await page.getByRole('button', { name: 'Muat ulang' }).focus();
  await page.keyboard.press('Enter');
  await expect.poll(() => listRequests).toBeGreaterThan(loadedRequests);

  await page.getByRole('button', { name: 'Tandai ditangani' }).click();
  await page.getByRole('button', { name: 'Sedang ditangani' }).click();
  await expect(page.getByRole('button', { name: 'Selesaikan' })).toBeVisible();
  await page.getByRole('button', { name: 'Selesaikan' }).click();
  await page.getByRole('button', { name: 'Selesai', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Buka kembali' })).toBeVisible();
  await page.getByRole('button', { name: 'Buka kembali' }).click();
  await page.getByRole('button', { name: 'Belum ditangani', exact: true }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole('button', { name: 'Buka log audit' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.getByRole('button', { name: 'Buka log audit' }).click();
  await expect(page).toHaveURL(/\/admin\/audit-log\?period=all&sumber=semua&log_id=44/);
  expect(listRequests).toBeGreaterThan(0);
  expect(consoleErrors).toEqual([]);
});
