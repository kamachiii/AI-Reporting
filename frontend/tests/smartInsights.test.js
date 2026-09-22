/**
 * Regresi MEDIUM-3 (badge periode jujur) — Smart Insights Zero-Token.
 *
 * Dijalankan dengan test runner bawaan Node (tanpa dependency baru):
 *   cd frontend && npm test        # = node --test tests/
 *
 * Catatan: label kartu ("Dinamika Tren"/"Baru"/"Status Performa") hidup di
 * AssistantAnswerCard.jsx (JSX) sehingga tidak diuji di sini — yang diuji
 * adalah kontrak data `hitungSmartInsights` yang menggerakkannya.
 */
import test from 'node:test';
import assert from 'node:assert/strict';

import { hitungSmartInsights } from '../src/utils/smartInsights.js';

test('SUB-1: nilai metrik identik/0 tidak diklaim sebagai puncak', () => {
  const hasil = hitungSmartInsights(
    ['tahun', 'jumlah_wo', 'total_biaya_servis'],
    [[2024, 14812, 0], [2025, 13313, 0]],
  );

  assert.equal(hasil.hasInsights, true);
  // Tidak boleh mengklaim { label: "Tahun 2024", nilai: "Rp 0" } saat dua tahun 0.
  assert.equal(hasil.tertinggi, null);
  assert.equal(hasil.terendah, null);
  assert.equal(hasil.semuaNilaiSama, true);
  assert.equal(hasil.semuaNilaiNol, true);
  // metricName tidak boleh menyiratkan periode.
  assert.doesNotMatch(hasil.metricName, /tahun|20\d\d/i);
});

test('SUB-1: nilai identik non-nol juga bukan puncak', () => {
  const hasil = hitungSmartInsights(['tahun', 'jumlah_wo'], [[2024, 25], [2025, 25]]);
  assert.equal(hasil.semuaNilaiSama, true);
  assert.equal(hasil.semuaNilaiNol, false);
  assert.equal(hasil.tertinggi, null);
});

test('SUB-1: nilai berbeda tetap melaporkan puncak nyata', () => {
  const hasil = hitungSmartInsights(['tahun', 'jumlah_wo'], [[2024, 10], [2025, 30]]);
  assert.equal(hasil.semuaNilaiSama, false);
  assert.deepEqual(hasil.tertinggi, { label: 'Tahun 2025', nilaiFormatted: '30' });
});

test('SUB-3: Δ% saat nilai awal 0 tidak crash dan ditandai tren-dari-nol', () => {
  const hasil = hitungSmartInsights(['tahun', 'jumlah_wo'], [[2024, 0], [2025, 10]]);
  assert.equal(hasil.deltaPersen, null); // Δ% tak berhingga -> tidak dipaksakan
  assert.equal(hasil.trenDariNol, true); // kartu memakai ini -> "Dinamika Tren"/"Baru"
  assert.equal(hasil.arahTren, 'naik');
});

test('SUB-3: 0 -> 0 bukan tren (tetap netral, tanpa crash)', () => {
  const hasil = hitungSmartInsights(['tahun', 'jumlah_wo'], [[2024, 0], [2025, 0]]);
  assert.equal(hasil.trenDariNol, false);
  assert.equal(hasil.deltaPersen, null);
});
