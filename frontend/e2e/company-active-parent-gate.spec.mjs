import { test, expect } from '@playwright/test';

const origin = 'http://localhost:5173';

test('company pause gates access without changing each branch status', async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 900 });
  await page.addInitScript(() => {
    localStorage.setItem('user_data', JSON.stringify({ role: 'admin', username: 'e2e-admin' }));
  });

  let companyActive = true;
  const branchStates = { BR_ACTIVE: true, BR_DISABLED: false };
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
    if (request.method() === 'PUT' && path === '/admin/companies/CO_01') {
      companyActive = request.postDataJSON().is_active;
      await route.fulfill({ status: 200, headers: corsHeaders, body: JSON.stringify({ message: 'updated' }) });
      return;
    }

    const bodies = {
      '/admin/companies': [{ code: 'CO_01', name: 'Company One', address: '', is_active: companyActive }],
      '/admin/branches': [
        { code: 'BR_ACTIVE', name: 'Branch Active', company_code: 'CO_01', address: '', is_active: branchStates.BR_ACTIVE },
        { code: 'BR_DISABLED', name: 'Branch Disabled', company_code: 'CO_01', address: '', is_active: branchStates.BR_DISABLED },
      ],
      '/admin/db-connections': [],
      '/admin/tenants': [],
    };
    await route.fulfill({ status: 200, headers: corsHeaders, body: JSON.stringify(bodies[path] ?? {}) });
  });

  await page.goto(`${origin}/admin/perusahaan-cabang`);
  await page.getByRole('button', { name: 'Aksi lainnya untuk CO_01' }).click();
  await page.getByRole('button', { name: /Nonaktifkan/ }).click();
  await expect(page.getByText(/Status aktif\/nonaktif tiap cabang tetap tersimpan/)).toBeVisible();
  await page.getByRole('button', { name: 'Jeda perusahaan' }).click();

  const dataTabs = page.getByRole('tablist', { name: 'Jenis data' });
  await dataTabs.getByRole('tab', { name: /Cabang \/ Dealer/ }).click();
  await expect(page.getByText('Perusahaan dijeda')).toBeVisible();
  await expect(page.getByText('Cabang & perusahaan nonaktif')).toBeVisible();

  await dataTabs.getByRole('tab', { name: /^Perusahaan/ }).click();
  await page.getByRole('button', { name: 'Aksi lainnya untuk CO_01' }).click();
  await page.getByRole('button', { name: /Aktifkan/ }).click();
  await expect(page.getByText(/Cabang yang statusnya sendiri nonaktif akan tetap nonaktif/)).toBeVisible();
  await page.getByRole('button', { name: 'Aktifkan perusahaan' }).click();

  await dataTabs.getByRole('tab', { name: /Cabang \/ Dealer/ }).click();
  await expect(page.getByText('Aktif', { exact: true })).toBeVisible();
  await expect(page.getByText('Nonaktif', { exact: true })).toBeVisible();
});
