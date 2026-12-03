// QA Tahap 1-D (Admin): render 5 tab + 0 console error + screenshot +
// modal non-destruktif + RBAC UI + budget performa.
import { test, expect } from '@playwright/test';
import fs from 'fs';

const SHOT = 'test-results/qa-admin';
fs.mkdirSync(SHOT, { recursive: true });

const TABS = [
  ['perusahaan-cabang', 'Perusahaan & Cabang'],
  ['database-tenant', 'Database & Tenant'],
  ['ai-config', 'Penyedia & Model AI'],
  ['pengguna', 'Pengguna & Izin'],
  ['audit-log', 'Audit Log & Monitoring'],
];

async function loginAdmin(page) {
  await page.goto('/admin/perusahaan-cabang');
  await page.evaluate(() => { localStorage.clear(); sessionStorage.clear(); });
  await page.goto('/admin/perusahaan-cabang');
  await page.locator('input[type="text"], input:not([type])').first().fill('admin');
  await page.locator('input[type="password"]').fill('admin123');
  const t0 = Date.now();
  await page.getByRole('button', { name: /masuk/i }).click();
  await expect(page.locator('aside')).toBeVisible({ timeout: 15000 });
  return Date.now() - t0;
}

test.describe.serial('QA-1D: Admin aman & sehat', () => {
  let consoleErrors;
  let pageErrors;

  test.beforeEach(async ({ page }) => {
    consoleErrors = [];
    pageErrors = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text().slice(0, 200));
    });
    page.on('pageerror', (err) => pageErrors.push(String(err).slice(0, 200)));
  });

  test.afterEach(async () => {
    expect(pageErrors, 'tidak boleh ada pageerror').toEqual([]);
    expect(consoleErrors.filter((e) => !e.includes('favicon')), 'tidak boleh ada console error').toEqual([]);
  });

  test('QA-A01 login admin dalam budget + 5 tab render tanpa error', async ({ page }) => {
    const dtLogin = await loginAdmin(page);
    console.log(`login admin: ${dtLogin}ms (budget 5000ms)`);
    expect(dtLogin).toBeLessThan(5000);
    for (const [slug, heading] of TABS) {
      const t0 = Date.now();
      await page.goto(`/admin/${slug}`);
      await expect(page.getByRole('heading', { name: heading }).first()).toBeVisible({ timeout: 15000 });
      const dt = Date.now() - t0;
      console.log(`tab ${slug}: ${dt}ms`);
      await page.screenshot({ path: `${SHOT}/tab-${slug}.png` });
    }
  });

  test('QA-A02 modal utama terbuka & tertutup tanpa simpan', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/perusahaan-cabang');
    await page.getByRole('button', { name: /tambah perusahaan/i }).click();
    await expect(page.locator('.fixed.inset-0').last()).toBeVisible();
    await page.keyboard.press('Escape');
    await page.getByRole('button', { name: 'Cabang / Dealer' }).click();
    await page.getByRole('button', { name: /tambah cabang/i }).click();
    await expect(page.locator('.fixed.inset-0').last()).toBeVisible();
    await page.keyboard.press('Escape');
    await page.goto('/admin/pengguna');
    await page.getByRole('button', { name: /tambah (pengguna|user)/i }).click();
    await expect(page.locator('.fixed.inset-0').last()).toBeVisible();
    await page.keyboard.press('Escape');
  });

  test('QA-A02b halaman Pengetahuan: 4 sub-tab tampil', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/basis-pengetahuan');
    await expect(page.getByRole('heading', { name: 'Knowledge Base' }).first()).toBeVisible({ timeout: 15000 });
    for (const label of ['KB per Tenant', 'KB Global', 'Jawaban Tersimpan', 'Antrean Promosi']) {
      await page.getByRole('button', { name: new RegExp(`^${label}$`, 'i') }).click();
      await page.waitForTimeout(800);
    }
    await page.getByRole('button', { name: /^Antrean Promosi$/i }).click();
    await expect(page.getByRole('heading', { name: 'Antrean Promosi' }).first()).toBeVisible();
    await page.screenshot({ path: `${SHOT}/tab-pengetahuan.png` });
  });

  test('QA-A04 aksi admin tercatat + filter kategori admin (QA1-01)', async ({ page }) => {
    await loginAdmin(page);
    // Review 4.5: token ada di cookie HttpOnly. page.request berbagi cookie dengan halaman; token CSRF dari /auth/me.
    const api = new URL(page.url()).hostname === 'localhost' ? 'http://localhost:8000' : 'http://127.0.0.1:8000';
    const { csrf_token: csrf } = await (await page.request.get(`${api}/auth/me`)).json();
    const hdr = { 'X-CSRF-Token': csrf };
    await page.request.post(`${api}/admin/companies`, { headers: hdr, data: { code: 'QAE2E', name: 'QA E2E Co' } });
    await page.request.delete(`${api}/admin/companies/QAE2E`, { headers: hdr });
    await page.goto('/admin/audit-log');
    await expect(page.getByRole('heading', { name: 'Audit Log & Monitoring' }).first()).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /log aktivitas/i }).click();
    await page.locator('select[aria-label="Filter Kategori Log"]').selectOption('admin');
    await expect(page.getByText('[company-create] QAE2E').first()).toBeVisible({ timeout: 15000 });
    await expect(page.getByText('[company-delete] QAE2E').first()).toBeVisible();
    await page.screenshot({ path: `${SHOT}/tab-audit-admin.png` });
  });

  test('QA-A05 tab Knowledge Base terpisah + editor termuat', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/basis-pengetahuan');
    await expect(page.getByRole('heading', { name: 'Knowledge Base' }).first()).toBeVisible({ timeout: 15000 });
    await expect(page.getByRole('button', { name: /KB per Tenant/i })).toBeVisible();
    await expect(page.getByText('KB Global')).toBeVisible();
    await page.getByRole('button', { name: /^KB Global$/i }).click();
    await expect(page.getByText('Global Knowledge Base')).toBeVisible({ timeout: 15000 });
    await page.waitForTimeout(1500);
    await page.screenshot({ path: `${SHOT}/tab-basis-pengetahuan.png` });
  });

  test('QA-A06 Database & Tenant bersih dari KB', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/database-tenant');
    await page.waitForTimeout(1200);
    const main = (await page.locator('main').innerText()).toLowerCase();
    expect(main).not.toContain('global kb');
    expect(main).not.toContain('knowledge base');
    await page.screenshot({ path: `${SHOT}/tab-database-tenant-bersih.png` });
  });

  test('QA-A03 role user tidak bisa membuka halaman admin (RBAC UI)', async ({ page }) => {
    await page.goto('/');
    await page.evaluate(() => { localStorage.clear(); sessionStorage.clear(); });
    await page.goto('/');
    await page.locator('input[type="text"], input:not([type])').first().fill('tester03');
    await page.locator('input[type="password"]').fill('tester123');
    await page.getByRole('button', { name: /masuk/i }).click();
    await page.waitForTimeout(1500);
    await page.goto('/admin/pengguna');
    await page.waitForTimeout(1000);
    const body = (await page.locator('body').innerText()).toLowerCase();
    expect(body).not.toContain('pengguna & izin');
    expect(body).not.toContain('tambah pengguna');
    await page.screenshot({ path: `${SHOT}/rbac-user-blokir.png` });
  });

  test('QA-A07 Izin Role Bisnis (RBAC): sub-tab switch, filter, expand/collapse 0 console error', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/pengguna');
    await expect(page.getByRole('button', { name: /Izin Role Bisnis \(RBAC\)/i })).toBeVisible({ timeout: 15000 });

    // Switch to RBAC sub-tab
    await page.getByRole('button', { name: /Izin Role Bisnis \(RBAC\)/i }).click();
    await expect(page.getByText('Matriks Izin Role Bisnis (RBAC Fase C)')).toBeVisible({ timeout: 15000 });

    // Expand / Collapse all
    const toggleBtn = page.getByRole('button', { name: /(Ciutkan|Bentangkan) Semua/i });
    await expect(toggleBtn).toBeVisible();
    await toggleBtn.click();
    await page.waitForTimeout(300);
    await toggleBtn.click();
    await page.waitForTimeout(300);

    // Search filter
    const searchInput = page.locator('#role-search');
    await searchInput.fill('direksi');
    await page.waitForTimeout(300);
    await expect(page.getByText('Direksi', { exact: false }).first()).toBeVisible();

    // Reset search & filter department
    await searchInput.fill('');
    await page.getByRole('button', { name: /Aftersales/i }).click();
    await page.waitForTimeout(300);

    await page.screenshot({ path: `${SHOT}/tab-rbac-roles.png` });
  });

  test('QA-A08 Akun Pengguna: create admin role without branch requirement & user search', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/pengguna');

    // Switch back to Akun Pengguna sub-tab
    await page.getByRole('button', { name: 'Akun Pengguna' }).click();
    await expect(page.locator('#user-search')).toBeVisible();

    // Test user search
    await page.locator('#user-search').fill('tester');
    await page.waitForTimeout(350);
    await expect(page.getByText('tester01').first()).toBeVisible();
    await page.locator('#user-search').fill('');
    await page.waitForTimeout(350);

    // Open UserModal
    await page.getByRole('button', { name: /Tambah User/i }).click();
    const modal = page.locator('.fixed.inset-0').last();
    await expect(modal).toBeVisible();

    // Select role Admin
    const roleSelect = modal.locator('select');
    await roleSelect.selectOption('admin');

    // Verify admin explanation banner is shown and submit button is enabled
    await expect(page.getByText('Admin mengelola seluruh sistem')).toBeVisible();
    const submitBtn = modal.getByRole('button', { name: /Buat User/i });
    await expect(submitBtn).toBeEnabled();

    // Cancel modal
    await modal.getByRole('button', { name: /Batal/i }).click();
    await expect(modal).not.toBeVisible();
  });
});
