import { test, expect } from '@playwright/test';
import fs from 'fs';

const SHOT = 'test-results/qa-boss-adversarial';
fs.mkdirSync(SHOT, { recursive: true });

async function loginTester03(page) {
  await page.goto('/');
  await page.evaluate(() => { localStorage.clear(); sessionStorage.clear(); });
  await page.goto('/');
  await page.locator('input[type="text"], input:not([type])').first().fill('tester03');
  await page.locator('input[type="password"]').fill('tester123');
  await page.getByRole('button', { name: /masuk/i }).click();
  await page.locator('#chat-query').waitFor({ timeout: 15000 });
}

test.describe.serial('QA-Boss: Adversarial Live Web UI Tests', () => {
  test('E2E Live UI: Salesman, BP vs GR, and Low Stock Spareparts', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 1800 });
    test.setTimeout(240000);
    await loginTester03(page);

    const newChatBtn = page.getByRole('button', { name: /percakapan baru/i });
    if (await newChatBtn.isVisible()) {
      await newChatBtn.click();
      await page.waitForTimeout(1000);
    }

    console.log('--- Adversarial Query 1: Salesman Performance ---');
    await page.locator('#chat-query').fill('siapa salesman dengan omzet penjualan mobil tertinggi tahun 2024?');
    await page.getByRole('button', { name: /kirim pertanyaan/i }).click();

    await expect(page.locator('main').getByText(/Salesman|Miliar|omzet/i).first()).toBeVisible({ timeout: 90000 });
    await page.waitForTimeout(2000);
    await page.screenshot({ path: `${SHOT}/adversarial-1-salesman.png`, fullPage: false });
    console.log('Adversarial 1 screenshot saved.');

    console.log('--- Adversarial Query 2: BP vs GR ---');
    await page.locator('#chat-query').fill('bandingkan pendapatan servis body repair dan general repair tahun 2024');
    await page.getByRole('button', { name: /kirim pertanyaan/i }).click();

    await expect(page.locator('main').getByText(/Body & Paint|General Repair/i).first()).toBeVisible({ timeout: 90000 });
    await page.waitForTimeout(2000);
    await page.screenshot({ path: `${SHOT}/adversarial-2-bp-gr.png`, fullPage: false });
    console.log('Adversarial 2 screenshot saved.');

    console.log('--- Adversarial Query 3: Low Stock Spareparts ---');
    await page.locator('#chat-query').fill('suku cadang apa saja yang stoknya di bawah batas minimum di gudang?');
    await page.getByRole('button', { name: /kirim pertanyaan/i }).click();

    await expect(page.locator('main').getByText(/Batas Minimum|Sisa Stok|Nama Sparepart/i).first()).toBeVisible({ timeout: 90000 });
    await page.waitForTimeout(3000);
    await page.locator('table').last().scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${SHOT}/adversarial-3-lowstock.png`, fullPage: false });
    console.log('Adversarial 3 screenshot saved.');
  });
});
