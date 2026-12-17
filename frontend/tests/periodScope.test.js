import test from 'node:test';
import assert from 'node:assert/strict';
import { boundedPeriodPhrase } from '../src/utils/periodScope.js';

const rentang = (start, end_exclusive) => ({ date_range: { start, end_exclusive } });
const FALLBACK = 'pada cakupan periode laporan ini';

test('tanpa metadata periode atau semua periode, tidak ada frasa', () => {
  assert.equal(boundedPeriodPhrase(null), null);
  assert.equal(boundedPeriodPhrase(undefined), null);
  assert.equal(boundedPeriodPhrase({ all_periods: true, date_range: { start: '2026-01-01', end_exclusive: '2027-01-01' } }), null);
  assert.equal(boundedPeriodPhrase({}), null);
});

test('presisi kalender tidak tersedia merujuk ke cakupan laporan, bukan menebak tahun', () => {
  assert.equal(boundedPeriodPhrase({ calendar_precision: 'unavailable', date_range: { start: '2026-01-01', end_exclusive: '2027-01-01' } }), FALLBACK);
});

test('rentang kalender penuh diberi label tahun, bulan, atau rentang bulan', () => {
  assert.equal(boundedPeriodPhrase(rentang('2026-01-01', '2027-01-01')), 'untuk 2026');
  assert.equal(boundedPeriodPhrase(rentang('2026-03-01', '2026-04-01')), 'untuk Maret 2026');
  assert.equal(boundedPeriodPhrase(rentang('2026-03-01', '2026-06-01')), 'untuk Maret sampai Mei 2026');
  assert.equal(boundedPeriodPhrase(rentang('2025-11-01', '2026-02-01')), 'untuk November 2025 sampai Januari 2026');
  assert.equal(boundedPeriodPhrase(rentang('2025-01-01', '2027-01-01')), 'untuk Januari 2025 sampai Desember 2026');
});

test('rentang hari memakai tanggal terakhir yang inklusif', () => {
  assert.equal(boundedPeriodPhrase(rentang('2026-03-05', '2026-03-06')), 'untuk 5 Maret 2026');
  assert.equal(boundedPeriodPhrase(rentang('2026-03-05', '2026-03-10')), 'untuk 5 Maret 2026 sampai 9 Maret 2026');
});

test('beberapa rentang digabung, duplikat dibuang, urutan input dipertahankan', () => {
  const dua = { date_ranges: [
    { start: '2025-01-01', end_exclusive: '2026-01-01' },
    { start: '2026-01-01', end_exclusive: '2027-01-01' },
  ] };
  assert.equal(boundedPeriodPhrase(dua), 'untuk 2025 dan 2026');
  const ganda = { date_ranges: [dua.date_ranges[1], dua.date_ranges[1]] };
  assert.equal(boundedPeriodPhrase(ganda), 'untuk 2026');
});

test('rentang yang rusak jatuh ke frasa cakupan laporan, tidak pernah ke tahun karangan', () => {
  for (const scope of [
    rentang('2026-02-31', '2026-03-01'),
    rentang('2026-03-01', '2026-03-01'),
    rentang('2026-04-01', '2026-03-01'),
    rentang('bukan-tanggal', '2026-03-01'),
    rentang(undefined, '2026-03-01'),
    { date_range: null },
    { date_ranges: [] },
    { date_ranges: 'bukan-array' },
    { date_ranges: [{ start: '2026-01-01', end_exclusive: '2027-01-01' }, { start: 'x', end_exclusive: 'y' }] },
  ]) {
    assert.equal(boundedPeriodPhrase(scope), FALLBACK, JSON.stringify(scope));
  }
});
