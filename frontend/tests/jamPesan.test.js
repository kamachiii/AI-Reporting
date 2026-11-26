import assert from 'node:assert/strict';
import test from 'node:test';
import { jamPesan } from '../src/utils/jamPesan.js';

test('tanggal valid menghasilkan jam dua digit dan nilai ISO', () => {
  const hasil = jamPesan('2026-11-26T10:05:00Z');
  assert.match(hasil.teks, /^\d{2}[.:]\d{2}$/);
  assert.equal(hasil.iso, '2026-11-26T10:05:00.000Z');
});

test('objek Date dan angka epoch diterima', () => {
  assert.equal(jamPesan(new Date('2026-11-26T10:05:00Z')).iso, '2026-11-26T10:05:00.000Z');
  assert.equal(jamPesan(Date.UTC(2026, 10, 26, 10, 5)).iso, '2026-11-26T10:05:00.000Z');
});

test('nilai kosong atau tidak valid mengembalikan null tanpa galat', () => {
  for (const nilai of [null, undefined, '', 'bukan tanggal', NaN, {}]) {
    assert.equal(jamPesan(nilai), null);
  }
});
