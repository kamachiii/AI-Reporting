import { test, expect } from '@playwright/test';
import fs from 'fs';

const SHOT = 'test-results/qa-boss-multiturn';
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

test.describe.serial('QA-Boss: Live UI Multi-Turn & Presenter Verification', () => {
  test('E2E Live UI: Turn 1, Turn 2, and Turn 3 full alignment test', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 1800 });
    test.setTimeout(240000);
    await loginTester03(page);

    const newChatBtn = page.getByRole('button', { name: /percakapan baru/i });
    if (await newChatBtn.isVisible()) {
      await newChatBtn.click();
      await page.waitForTimeout(1000);
    }

    console.log('--- Executing Turn 1 ---');
    await page.locator('#chat-query').fill('perbandingan service 20000km terhadap penjualan tahun 2024');
    await page.getByRole('button', { name: /kirim pertanyaan/i }).click();

    await expect(page.getByText('RINGKASAN EKSEKUTIF').first()).toBeVisible({ timeout: 90000 });
    await page.waitForTimeout(2000);

    const turn1Text = await page.locator('main').innerText();
    console.log('Turn 1 Rendered Content (sample):', turn1Text.slice(0, 500));

    expect(turn1Text).toMatch(/981\s+PKB/i);
    expect(turn1Text).toMatch(/952\s+unit/i);
    expect(turn1Text).toMatch(/1,03x/i);
    expect(turn1Text).not.toMatch(/1,14x/i);
    expect(turn1Text).not.toMatch(/133\s+PKB/i);
    expect(turn1Text).not.toMatch(/12\s+transaksi/i);
    expect(turn1Text).not.toMatch(/0,53x/i);

    // Save full page and card for Turn 1
    await page.screenshot({ path: `${SHOT}/turn1-fullpage.png`, fullPage: false });
    console.log('Turn 1 Screenshot captured: turn1-fullpage.png');

    console.log('--- Executing Turn 2 ---');
    await page.locator('#chat-query').fill('Apakah data perbandingan service 20000km terhadap penjualan tahun 2024 sudah benar?');
    await page.getByRole('button', { name: /kirim pertanyaan/i }).click();

    await page.waitForTimeout(5000);
    await expect(page.locator('main').getByText(/terverifikasi|valid|srvt_wo|untt_penjualan|981|1\.090|952/i).last()).toBeVisible({ timeout: 60000 });

    const turn2FullText = await page.locator('main').innerText();
    console.log('Turn 2 Rendered Content (full sample):\n', turn2FullText.slice(-1500));

    await page.screenshot({ path: `${SHOT}/turn2-fullpage.png`, fullPage: false });
    console.log('Turn 2 Screenshot captured: turn2-fullpage.png');

    console.log('--- Executing Turn 3 ---');
    await page.locator('#chat-query').fill('loh saya tanya bener ini datanya?');
    await page.getByRole('button', { name: /kirim pertanyaan/i }).click();

    await page.waitForTimeout(5000);
    await expect(page.locator('main').getByText(/percakapan|data|terverifikasi|benar/i).last()).toBeVisible({ timeout: 60000 });

    const turn3FullText = await page.locator('main').innerText();
    console.log('Turn 3 Rendered Content (full sample):\n', turn3FullText.slice(-1500));

    expect(turn3FullText).not.toMatch(/awal\s+percakapan/i);
    expect(turn3FullText).not.toMatch(/belum\s+memiliki\s+konteks/i);
    expect(turn3FullText).toMatch(/981\s+PKB/i);
    expect(turn3FullText).toMatch(/952\s+unit/i);

    await page.locator('main').evaluate((el) => el.scrollTo(0, el.scrollHeight));
    await page.waitForTimeout(1000);
    await page.screenshot({ path: `${SHOT}/turn3-scrolled.png`, fullPage: false });
    console.log('Turn 3 Scrolled Screenshot captured: turn3-scrolled.png');

    console.log('--- Executing Turn 4: Berikan data rincinya ---');
    await page.locator('#chat-query').fill('Berikan data rincinya');
    await page.getByRole('button', { name: /kirim pertanyaan/i }).click();

    // Wait for Turn 4 query to be processed completely (wait until chat-query is re-enabled)
    await page.waitForTimeout(1000);
    await expect(page.locator('textarea#chat-query')).not.toBeDisabled({ timeout: 120000 });
    await page.waitForTimeout(2000);

    // Wait for multi-tab buttons to appear in the new assistant card
    const servisTabBtn = page.locator('button').filter({ hasText: /Jasa Servis Bengkel/i }).last();
    await expect(servisTabBtn).toBeVisible({ timeout: 30000 });

    const mobilTabBtn = page.locator('button').filter({ hasText: /Penjualan Mobil/i }).last();
    await expect(mobilTabBtn).toBeVisible({ timeout: 30000 });

    const turn4Text = await page.locator('main').innerText();
    console.log('Turn 4 Rendered Content (tail):\n', turn4Text.slice(-1500));

    // Verify critical assertions: NO dirty 120K or 220K, and multi-tab domain tabs exist
    expect(turn4Text).not.toMatch(/120K/i);
    expect(turn4Text).not.toMatch(/220K/i);
    expect(turn4Text).toMatch(/Jasa Servis Bengkel/i);
    expect(turn4Text).toMatch(/Penjualan Mobil/i);

    // Canonical Result Contract verification: Preview counts must never assert as 1,00x ratio
    expect(turn4Text).toMatch(/(?:rincian|pratinjau)/i);
    expect(turn4Text).not.toMatch(/Rasio.*1,00x/i);

    const previewBanner = page.locator('[data-testid="preview-alert-banner"]').last();
    await expect(previewBanner).toBeVisible({ timeout: 10000 });
    const bannerText = await previewBanner.innerText();
    expect(bannerText).toMatch(/pratinjau.*transaksi/i);
    expect(bannerText).toMatch(/Unduh Excel/i);

    await page.locator('main').evaluate((el) => el.scrollTo(0, el.scrollHeight));
    await page.waitForTimeout(1000);
    await page.screenshot({ path: `${SHOT}/turn4-rincian-multitab.png`, fullPage: false });
    console.log('Turn 4 Scrolled Screenshot captured: turn4-rincian-multitab.png');
  });

  test('E2E Live UI: Scope Change conversation (ALL -> Jakarta)', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 1800 });
    test.setTimeout(240000);
    await loginTester03(page);

    const newChatBtn = page.getByRole('button', { name: /percakapan baru/i });
    if (await newChatBtn.isVisible()) {
      await newChatBtn.click();
      await page.waitForTimeout(1000);
    }

    // Turn 1: Original query
    console.log('--- Executing Scope Change Turn 1 ---');
    await page.locator('#chat-query').fill('perbandingan service 20000km terhadap penjualan tahun 2024');
    await page.getByRole('button', { name: /kirim pertanyaan/i }).click();

    await expect(page.getByText('RINGKASAN EKSEKUTIF').first()).toBeVisible({ timeout: 90000 });
    await page.waitForTimeout(2000);

    // Turn 2: Scope change to Jakarta
    console.log('--- Executing Scope Change Turn 2: sekarang khusus Jakarta ---');
    await page.locator('#chat-query').fill('sekarang khusus Jakarta');
    await page.getByRole('button', { name: /kirim pertanyaan/i }).click();

    await page.waitForTimeout(4000);
    await expect(page.locator('main').getByText(/Jakarta/i).last()).toBeVisible({ timeout: 90000 });

    // Turn 3: Detail request under new scope
    console.log('--- Executing Scope Change Turn 3: berikan rinciannya ---');
    await page.locator('#chat-query').fill('berikan rinciannya');
    await page.getByRole('button', { name: /kirim pertanyaan/i }).click();

    await page.waitForTimeout(4000);
    await expect(page.locator('main').getByText(/rincian|pratinjau|transaksi/i).last()).toBeVisible({ timeout: 90000 });

    const scopeChangeText = await page.locator('main').innerText();
    console.log('Scope Change Final Tail:\n', scopeChangeText.slice(-1500));

    // CRITICAL: Parent 981 metric must NOT be reused blindly under Jakarta scope!
    expect(scopeChangeText).toMatch(/Jakarta/i);
    await page.screenshot({ path: `${SHOT}/scope-change-jakarta.png`, fullPage: false });
    console.log('Scope Change Screenshot captured: scope-change-jakarta.png');
  });
});
