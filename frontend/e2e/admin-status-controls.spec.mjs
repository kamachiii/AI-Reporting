import { test, expect } from '@playwright/test';

const origin = 'http://localhost:5173';

test('registry and branch mapping can be paused independently of connection health', async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 900 });
  await page.addInitScript(() => {
    localStorage.setItem('user_data', JSON.stringify({ role: 'admin', username: 'e2e-admin' }));
  });

  let databaseActive = true;
  let mappingActive = true;
  let healthProbeCount = 0;
  await page.route(/^http:\/\/(127\.0\.0\.1|localhost):8000\//, async (route) => {
    const request = route.request();
    const corsHeaders = {
      'access-control-allow-origin': request.headers().origin || origin,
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
    if (request.method() === 'GET' && path === '/admin/db-connections/status') healthProbeCount += 1;
    if (request.method() === 'PUT' && path === '/admin/db-connections/1/status') {
      databaseActive = request.postDataJSON().is_active;
      await route.fulfill({ status: 200, headers: corsHeaders, body: JSON.stringify({ is_active: databaseActive, used_by: 1 }) });
      return;
    }
    if (request.method() === 'PUT' && path === '/admin/tenants/BR_01/status') {
      mappingActive = request.postDataJSON().is_active;
      await route.fulfill({ status: 200, headers: corsHeaders, body: JSON.stringify({ is_active: mappingActive }) });
      return;
    }

    const bodies = {
      '/admin/db-connections': [{
        id: 1, name: 'Shared DB', db_host: '127.0.0.1', db_port: 5432,
        db_name: 'dms', db_username: 'readonly', db_engine: 'postgresql',
        is_active: databaseActive, used_by: 1,
      }],
      '/admin/tenants': [{
        branch_code: 'BR_01', db_connection_id: 1, db_name_label: 'Shared DB',
        db_host: '127.0.0.1', db_port: 5432, db_name: 'dms', is_active: mappingActive,
      }],
      '/admin/branches': [{ code: 'BR_01', name: 'Branch 01', company_code: 'CO_01', is_active: true }],
      '/admin/db-connections/status': { '1': { status: 'connected' } },
    };
    await route.fulfill({ status: 200, headers: corsHeaders, body: JSON.stringify(bodies[path] ?? {}) });
  });

  await page.goto(`${origin}/admin/database-tenant`);
  await expect(page.getByText('Sumber data cabang')).toBeVisible();
  await page.getByRole('button', { name: 'Jeda database Shared DB' }).click();
  await expect(page.getByText(/berhenti melayani 1 cabang/)).toBeVisible();
  await page.getByRole('button', { name: 'Jeda database', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Aktifkan database Shared DB' })).toBeVisible();
  await expect(page.getByText('Dijeda', { exact: true })).toBeVisible();
  const probesAfterLoad = healthProbeCount;
  await page.getByRole('button', { name: 'Aktifkan database Shared DB' }).click();
  await page.getByRole('button', { name: 'Aktifkan', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Jeda database Shared DB' })).toBeVisible();
  await expect(page.getByText('Boleh dipakai', { exact: true })).toBeVisible();
  expect(healthProbeCount).toBe(probesAfterLoad);

  await page.getByRole('tab', { name: /Pemetaan cabang/ }).click();
  await expect(page.getByText('Tes koneksi')).toBeVisible();
  await expect(page.getByText('Terhubung')).toBeVisible();
  await page.getByRole('button', { name: 'Jeda pemetaan BR_01' }).click();
  await expect(page.getByText(/tidak dapat memakai database ini/)).toBeVisible();
  await page.getByRole('button', { name: 'Jeda pemetaan', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Aktifkan pemetaan BR_01' })).toBeVisible();
  await expect(page.getByText('Terhubung')).toBeVisible();
  await page.getByRole('button', { name: 'Aktifkan pemetaan BR_01' }).click();
  await page.getByRole('button', { name: 'Aktifkan pemetaan', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Jeda pemetaan BR_01' })).toBeVisible();
  await expect(page.getByText('Terhubung')).toBeVisible();
  expect(healthProbeCount).toBe(probesAfterLoad);
});
