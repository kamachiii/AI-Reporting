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
  ['pengguna', 'Pengguna'],
  ['audit-log', 'Log'],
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

// Review 4.5: token ada di cookie HttpOnly. page.request berbagi cookie dengan halaman; token CSRF dari /auth/me.
// Membuat lalu menghapus perusahaan QAE2E: dua tindakan admin yang pasti tercatat di Log.
async function catatAksiAdmin(page) {
  const api = new URL(page.url()).hostname === 'localhost' ? 'http://localhost:8000' : 'http://127.0.0.1:8000';
  const { csrf_token: csrf } = await (await page.request.get(`${api}/auth/me`)).json();
  const hdr = { 'X-CSRF-Token': csrf };
  await page.request.post(`${api}/admin/companies`, { headers: hdr, data: { code: 'QAE2E', name: 'QA E2E Co' } });
  await page.request.delete(`${api}/admin/companies/QAE2E`, { headers: hdr });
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
      await expect(page.getByRole('heading', { name: heading, exact: true }).first()).toBeVisible({ timeout: 15000 });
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
    await page.getByRole('tab', { name: /Cabang \/ Dealer/ }).click();
    await page.getByRole('button', { name: /tambah cabang/i }).click();
    await expect(page.locator('.fixed.inset-0').last()).toBeVisible();
    await page.keyboard.press('Escape');
    await page.goto('/admin/pengguna');
    await page.getByRole('button', { name: /tambah (pengguna|user)/i }).click();
    await expect(page.locator('.fixed.inset-0').last()).toBeVisible();
    await page.keyboard.press('Escape');
  });

  test('QA-A02b halaman Pengetahuan: 3 sub-tab tampil', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/basis-pengetahuan');
    await expect(page.getByRole('heading', { name: 'Knowledge Base' }).first()).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /^Glosarium Perusahaan$/i }).click();
    await expect(page.getByRole('heading', { name: /Glosarium Perusahaan/ })).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /^KB Global$/i }).click();
    await expect(page.getByText('Global Knowledge Base')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /^KB per Tenant$/i }).click();
    await expect(page.getByRole('heading', { name: 'Pengetahuan cabang' })).toBeVisible({ timeout: 15000 });
    await page.screenshot({ path: `${SHOT}/tab-pengetahuan.png` });
  });

  test('QA-A04 aksi admin tercatat di tab Tindakan Admin (QA1-01)', async ({ page }) => {
    await loginAdmin(page);
    await catatAksiAdmin(page);
    // Aktivitas bawaan hanya memuat log pengguna; tindakan admin dibaca di tab Tindakan Admin.
    await page.goto('/admin/audit-log/admin');
    await expect(page.getByRole('heading', { name: 'Log', exact: true }).first()).toBeVisible({ timeout: 15000 });
    await page.getByRole('searchbox', { name: 'Cari log aktivitas' }).or(page.getByLabel('Cari log aktivitas')).first().fill('QAE2E');
    await page.getByRole('button', { name: 'Cari', exact: true }).click();
    // Kolom Aksi memuat label Indonesia dan kode mentahnya.
    await expect(page.getByText('company-create', { exact: true }).first()).toBeVisible({ timeout: 15000 });
    await expect(page.getByText('company-delete', { exact: true }).first()).toBeVisible();
    await page.screenshot({ path: `${SHOT}/tab-audit-admin.png` });
  });

  test('QA-A05 tab Knowledge Base terpisah + editor termuat', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/basis-pengetahuan');
    await expect(page.getByRole('heading', { name: 'Knowledge Base' }).first()).toBeVisible({ timeout: 15000 });
    await expect(page.getByRole('button', { name: /KB per Tenant/i })).toBeVisible();
    await page.getByRole('button', { name: /^KB Global$/i }).click();
    await expect(page.getByText('Global Knowledge Base')).toBeVisible({ timeout: 15000 });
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
    // Sesi pengguna biasa ditiru: server tetap menolak lewat guard, yang diuji di sini adalah UI.
    await page.addInitScript(() => {
      localStorage.setItem('user_data', JSON.stringify({ role: 'user', username: 'e2e-user', branch_code: 'JKT_01' }));
    });
    await page.route(/^http:\/\/(127\.0\.0\.1|localhost):8000\//, async (route) => {
      const request = route.request();
      const headers = {
        'access-control-allow-origin': request.headers().origin || 'http://localhost:5173',
        'access-control-allow-headers': 'content-type,x-csrf-token', 'access-control-allow-credentials': 'true',
        'access-control-allow-methods': 'GET,POST,PUT,PATCH,DELETE,OPTIONS',
        'content-type': 'application/json',
      };
      if (request.method() === 'OPTIONS') { await route.fulfill({ status: 204, headers }); return; }
      const path = new URL(request.url()).pathname;
      const body = path === '/auth/me' ? { role: 'user', username: 'e2e-user', branch_code: 'JKT_01', csrf_token: 'e2e-csrf' }
        : path === '/chat/branches' ? { branches: [{ code: 'JKT_01', name: 'Jakarta' }] }
          : path === '/chat/conversations' || path === '/chat/templates' ? [] : {};
      await route.fulfill({ status: 200, headers, body: JSON.stringify(body) });
    });
    await page.goto('/admin/pengguna');
    await expect(page.getByPlaceholder('Ajukan pertanyaan…')).toBeVisible({ timeout: 10000 });
    const body = (await page.locator('body').innerText()).toLowerCase();
    expect(body).not.toContain('panel admin');
    expect(body).not.toContain('tambah pengguna');
    await page.screenshot({ path: `${SHOT}/rbac-user-blokir.png` });
  });

  test('QA-A07 Role Perusahaan: pilih role, cari kategori, 0 console error', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/role-perusahaan');
    await expect(page.getByRole('heading', { name: 'Role perusahaan' })).toBeVisible({ timeout: 15000 });
    await expect(page.getByRole('heading', { name: /^Hak kategori/ })).toBeVisible({ timeout: 15000 });
    const cari = page.getByLabel('Cari kategori');
    await cari.fill('keuangan');
    await expect(page.getByText(/Keuangan/i).first()).toBeVisible();
    await cari.fill('');
    await page.screenshot({ path: `${SHOT}/tab-role-perusahaan.png` });
  });

  test('QA-A08 Pengguna: cari pengguna dan buka-tutup modal Tambah pengguna', async ({ page }) => {
    await loginAdmin(page);
    await page.goto('/admin/pengguna');
    await expect(page.locator('#user-search')).toBeVisible({ timeout: 15000 });

    await page.locator('#user-search').fill('tester');
    await expect(page.getByText('tester01').first()).toBeVisible();
    await page.locator('#user-search').fill('');

    // Admin sistem diangkat lewat Delegasi Admin; modal ini hanya untuk akun dan role cabang.
    await page.getByRole('button', { name: /Tambah pengguna/i }).click();
    const modal = page.getByRole('dialog');
    await expect(modal).toBeVisible();
    await expect(modal.getByRole('button', { name: /Buat User/i })).toBeVisible();
    await modal.getByRole('button', { name: /Batal/i }).click();
    await expect(modal).toBeHidden();
  });

  // Tiga tab log turunan: baris dimuat dari data hidup, lalu satu baris dibuka di panel detail.
  async function tabMemuatBaris(page, { path, tab, daftar, baris }) {
    await page.goto(`/admin/audit-log/${path}`);
    await expect(page.getByRole('heading', { name: 'Log', exact: true }).first()).toBeVisible({ timeout: 15000 });
    await expect(page.getByRole('navigation', { name: 'Jenis log' }).getByRole('link', { name: tab, exact: true })).toHaveAttribute('aria-current', 'page');
    const bagian = page.getByRole('region', { name: daftar });
    await expect(bagian).toBeVisible({ timeout: 15000 });
    const pembuka = bagian.getByRole('button', { name: baris });
    await expect(pembuka.first()).toBeVisible({ timeout: 15000 });
    await pembuka.first().click();
    const detail = page.getByRole('dialog');
    await expect(detail).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(detail).toBeHidden();
    await page.screenshot({ path: `${SHOT}/tab-log-${path}.png` });
  }

  test('QA-A09 tab Panggilan LLM memuat baris', async ({ page }) => {
    await loginAdmin(page);
    await tabMemuatBaris(page, { path: 'llm', tab: 'Panggilan LLM', daftar: 'Daftar panggilan llm', baris: /^Buka panggilan / });
  });

  test('QA-A10 tab Query SQL memuat baris', async ({ page }) => {
    await loginAdmin(page);
    await tabMemuatBaris(page, { path: 'sql', tab: 'Query SQL', daftar: 'Daftar query sql', baris: /^Buka query / });
  });

  test('QA-A11 tab Tindakan Admin memuat baris', async ({ page }) => {
    await loginAdmin(page);
    await catatAksiAdmin(page);
    await tabMemuatBaris(page, { path: 'admin', tab: 'Tindakan Admin', daftar: 'Daftar tindakan admin', baris: /^Buka tindakan / });
  });

  test('QA-A12 tautan Aktivitas ke LLM membawa filter induk', async ({ page }) => {
    test.setTimeout(90_000);
    await loginAdmin(page);
    await page.goto('/admin/audit-log');
    const baris = page.getByRole('region', { name: 'Daftar log' }).getByRole('button', { name: /^Buka log \d+$/ });
    await expect(baris.first()).toBeVisible({ timeout: 15000 });
    // Tidak semua log punya panggilan LLM (mis. klarifikasi): cari di beberapa baris pertama.
    const detail = page.getByRole('dialog');
    let induk = null;
    let tautan = null;
    for (let i = 0; i < Math.min(await baris.count(), 5) && !tautan; i++) {
      const id = (await baris.nth(i).getAttribute('aria-label')).replace('Buka log ', '');
      await baris.nth(i).click();
      const kandidat = detail.getByRole('link', { name: /panggilan LLM$/ });
      if (await kandidat.waitFor({ state: 'visible', timeout: 5000 }).then(() => true, () => false)) {
        induk = id;
        tautan = kandidat;
      } else {
        await page.keyboard.press('Escape');
        await expect(detail).toBeHidden();
      }
    }
    test.skip(!tautan, 'Tidak ada log dengan panggilan LLM di 5 baris pertama Aktivitas');
    await tautan.click();
    await expect(page).toHaveURL(/\/admin\/audit-log\/llm\?/);
    const url = new URL(page.url());
    expect(url.searchParams.get('log')).toBe(induk);
    // period=all dan sumber=semua: log induk lama atau log uji tidak boleh mendarat di daftar kosong.
    expect(url.searchParams.get('period')).toBe('all');
    expect(url.searchParams.get('sumber')).toBe('semua');
    await expect(page.getByText(`Menampilkan panggilan untuk log #${induk}. Sumber`)).toBeVisible({ timeout: 15000 });
    const pembuka = page.getByRole('region', { name: 'Daftar panggilan llm' }).getByRole('button', { name: /^Buka panggilan / });
    await expect(pembuka.first()).toBeVisible({ timeout: 15000 });
    // Id baris turunan berbentuk "<id log>:<indeks>": semuanya milik log induk.
    const label = await pembuka.evaluateAll((els) => els.map((el) => el.getAttribute('aria-label')));
    expect(label.length).toBeGreaterThan(0);
    for (const nama of label) expect(nama.startsWith(`Buka panggilan ${induk}:`)).toBe(true);
    await page.screenshot({ path: `${SHOT}/tautan-aktivitas-llm.png` });
  });
});
