// QA-2E: chat tester03 — render, tanya via UI, kartu jawaban + chart,
// feedback, mobile viewport, screenshot, console error.
import { test, expect } from '@playwright/test';
import fs from 'fs';

const SHOT = 'test-results/qa-chat-tester03';
fs.mkdirSync(SHOT, { recursive: true });

async function loginTester03(page) {
  await page.goto('/');
  await page.evaluate(() => { localStorage.clear(); sessionStorage.clear(); });
  await page.goto('/');
  await page.locator('input[type="text"], input:not([type])').first().fill('tester03');
  await page.locator('input[type="password"]').fill('tester123');
  const t0 = Date.now();
  await page.getByRole('button', { name: /masuk/i }).click();
  await page.locator('#chat-query').waitFor({ timeout: 15000 });
  return Date.now() - t0;
}

test.describe.serial('QA-2E: Chat tester03 visual & experience', () => {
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

  test('QA-C01 login + workspace render + cabang TST_02', async ({ page }) => {
    const dt = await loginTester03(page);
    console.log(`login tester03: ${dt}ms (budget 5000ms)`);
    expect(dt).toBeLessThan(5000);
    await expect(page.getByText('TST_02').first()).toBeVisible();
    await page.screenshot({ path: `${SHOT}/chat-awal.png` });
  });

  test('QA-C02 tanya revenue via UI: kartu jawaban ter-render', async ({ page }) => {
    await loginTester03(page);
    // Isolasi: percakapan baru agar kartu riwayat (termasuk insiden lama)
    // tidak mencemari asersi jawaban baru.
    await page.getByRole('button', { name: /percakapan baru/i }).click();
    // Pertanyaan deterministik (UNION 3 lini, 0 token) agar uji stabil —
    // kualitas LLM diuji terpisah, bukan di e2e regresi.
    await page.locator('#chat-query').fill('total revenue dealer 2025');
    const t0 = Date.now();
    await page.getByRole('button', { name: /kirim pertanyaan/i }).click();
    // Kartu jawaban data = tombol feedback tampil; anti-regresi insiden "{}":
    // jawaban tanpa kata (JSON kosong mentah) tidak boleh tampil.
    await expect(page.getByRole('button', { name: /jawaban benar/i }).first()).toBeVisible({ timeout: 150000 });
    const dt = Date.now() - t0;
    console.log(`jawab revenue via UI: ${dt}ms`);
    const kartu = await page.locator('main').innerText();
    expect(kartu).not.toMatch(/^\s*\{\s*\}\s*$/m);
    const feedback = await page.getByRole('button', { name: /benar|salah|betul/i }).count();
    console.log(`tombol feedback: ${feedback}`);
    await page.screenshot({ path: `${SHOT}/chat-jawaban.png` });
  });

  test('QA-C02a streaming: indikator tahap tampil lalu jawaban utuh', async ({ page }) => {
    test.setTimeout(180000);
    await loginTester03(page);
    await page.getByRole('button', { name: /percakapan baru/i }).click();
    await page.locator('#chat-query').fill('total revenue dealer 2025');
    await page.getByRole('button', { name: /kirim pertanyaan/i }).click();
    await expect(page.getByText(/memahami pertanyaan|menjalankan query|menyiapkan/i).first()).toBeVisible({ timeout: 30000 });
    await expect(page.getByRole('button', { name: /jawaban benar/i }).first()).toBeVisible({ timeout: 150000 });
  });

  test('QA-C02b tren bulanan via UI: chart ter-render di DOM', async ({ page }) => {
    await loginTester03(page);
    await page.locator('#chat-query').fill('Bandingkan tren penjualan unit per bulan tahun 2025');
    await page.getByRole('button', { name: /kirim pertanyaan/i }).click();
    await expect(page.locator('.recharts-wrapper').first()).toBeVisible({ timeout: 120000 });
    const wrappers = await page.locator('.recharts-wrapper').count();
    console.log(`recharts-wrapper: ${wrappers}`);
    expect(wrappers).toBeGreaterThan(0);
    await page.screenshot({ path: `${SHOT}/chat-chart.png` });
  });

  test('QA-C03 viewport mobile 375px: layout tidak rusak', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 800 });
    await loginTester03(page);
    await expect(page.locator('#chat-query')).toBeVisible();
    const overflowX = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    console.log(`overflow-x mobile: ${overflowX}px`);
    expect(overflowX).toBeLessThanOrEqual(1);
    await page.screenshot({ path: `${SHOT}/chat-mobile.png` });
  });
});
