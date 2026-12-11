// QA Dashboard User (F5): satu tab gabungan + filter divisi Semua/Unit/Bengkel.
import { test, expect } from '@playwright/test';
import fs from 'fs';

const SHOT = 'test-results/dashboard';
fs.mkdirSync(SHOT, { recursive: true });

async function login(page, username, password) {
  await page.goto('/');
  await page.evaluate(() => { localStorage.clear(); sessionStorage.clear(); });
  await page.goto('/');
  await page.locator('input[type="text"], input:not([type])').first().fill(username);
  await page.locator('input[type="password"]').fill(password);
  await page.getByRole('button', { name: /masuk/i }).click();
  await page.waitForTimeout(1500);
}

async function terapkanTahun(page, labelPreset) {
  await page.getByRole('button', { name: new RegExp(`^${labelPreset}$`) }).first().click();
  await page.getByRole('button', { name: /terapkan/i }).click();
  // Tunggu angka khas periode tsb (bukan teks header yg selalu ada):
  // 2025 penuh = SPK 701 + WO 13.313. Timeout longgar utk backend sekuensial.
  await expect(page.getByText('701', { exact: true })).toBeVisible({ timeout: 25000 });
  await expect(page.getByText('13.313', { exact: true })).toBeVisible({ timeout: 25000 });
}

async function pilihDivisi(page, label) {
  await page.getByRole('button', { name: new RegExp(`^${label}$`) }).first().click();
  await page.waitForTimeout(800);
}

// DILEWATI sementara: dashboard disembunyikan (owner minta fokus chat).
// Aktifkan lagi (hapus .skip) saat dashboard dinyalakan.
test.describe.skip('DASHBOARD USER: tab gabungan + filter divisi', () => {
  test.describe.configure({ mode: 'serial' });
  let consoleErrors;

  test.beforeEach(async ({ page }) => {
    consoleErrors = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text().slice(0, 200));
    });
    page.on('pageerror', (err) => consoleErrors.push('PAGEERROR: ' + String(err).slice(0, 200)));
    await login(page, 'tester01', 'tester123');
  });

  test('default Semua: Unit + Bengkel tampil sekaligus, preset 2025 angka real', async ({ page }) => {
    await page.getByRole('button', { name: /^dashboard$/i }).first().click();
    await page.waitForTimeout(3000);

    await terapkanTahun(page, String(new Date().getFullYear() - 1));
    await expect(page.getByText('Total SPK')).toBeVisible();
    const body = (await page.locator('body').innerText()).toLowerCase();
    expect(body).toContain('unit terjual');
    expect(body).toContain('unit entry wo');
    expect(body).toContain('penjualan unit');
    expect(body).toContain('bengkel & servis');
    expect(body).not.toContain('something went wrong');
    await page.screenshot({ path: `${SHOT}/semua-2025.png` });
  });

  test('filter divisi Unit saja lalu Bengkel saja', async ({ page }) => {
    await page.getByRole('button', { name: /^dashboard$/i }).first().click();
    await page.waitForTimeout(2000);
    await terapkanTahun(page, String(new Date().getFullYear() - 1));

    await pilihDivisi(page, 'Unit');
    let body = (await page.locator('body').innerText()).toLowerCase();
    expect(body).toContain('total spk');
    expect(body).not.toContain('unit entry wo');

    await pilihDivisi(page, 'Bengkel');
    body = (await page.locator('body').innerText()).toLowerCase();
    expect(body).toContain('unit entry wo');
    expect(body).not.toContain('total spk');
    await page.screenshot({ path: `${SHOT}/bengkel-saja.png` });

    await page.getByRole('button', { name: /chat analitik/i }).first().click();
    await page.waitForTimeout(800);
    await expect(page.locator('#chat-query')).toBeVisible();
    expect(consoleErrors.filter((e) => !e.includes('favicon'))).toHaveLength(0);
  });
});
