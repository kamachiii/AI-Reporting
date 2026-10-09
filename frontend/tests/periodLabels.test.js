import test from 'node:test';
import assert from 'node:assert/strict';
import { MONTH_NAMES, formatPeriodLabel, periodLabelForRow, periodHeader, periodSortKey } from '../src/utils/periodLabels.js';

test('seluruh nomor bulan dan alias kalender memakai nama Indonesia', () => {
  for (const col of ['month', 'bulan', 'bln', 'periode_bulan', 'month_period']) {
    MONTH_NAMES.forEach((name, i) => {
      assert.equal(formatPeriodLabel(i + 1, col), name);
      assert.equal(formatPeriodLabel(String(i + 1).padStart(2, '0'), col), name);
    });
    assert.equal(periodHeader(col), 'Bulan');
  }
});
test('periode lintas tahun dan timestamp tidak mengalami pergeseran zona waktu', () => {
  assert.equal(formatPeriodLabel('2016-08-01T00:00:00', 'month'), 'Agustus 2016');
  assert.equal(formatPeriodLabel('2024-01-01T00:00:00+07:00', 'bulan'), 'Januari 2024');
  assert.equal(formatPeriodLabel('2023-12', 'periode_bulan'), 'Desember 2023');
  assert.equal(formatPeriodLabel('August 2024', 'month'), 'Agustus 2024');
  assert.equal(formatPeriodLabel('Mei', 'bulan'), 'Mei');
  assert.equal(formatPeriodLabel('Sep', 'bulan'), 'September');
});
test('angka metrik, tanggal transaksi, null, dan bulan invalid tidak ditebak', () => {
  for (const col of ['unit_terjual', 'jumlah_bulan', 'month_id', 'tanggal', 'periode']) {
    assert.equal(formatPeriodLabel(1, col), null);
  }
  for (const value of [0, 13, 1.5, '', null, undefined, true, '2024-13', '2024-02-31']) {
    assert.equal(formatPeriodLabel(value, 'month'), null);
  }
});
test('bulan dengan tahun terpisah tetap dapat dibedakan dan data mentah utuh', () => {
  const columns = ['year', 'month', 'units'];
  const row = [2023, 1, 100];
  assert.equal(periodLabelForRow(columns, row, 1), 'Januari 2023');
  assert.equal(periodLabelForRow(columns, { year:2024, month:1, units:7 }, 1), 'Januari 2024');
  assert.deepEqual(row, [2023, 1, 100]);
  assert.equal(formatPeriodLabel(2024, 'year'), '2024');
  assert.equal(periodHeader('year'), 'Tahun');
  assert.ok(periodSortKey(12, 'month', 2023) < periodSortKey(1, 'month', 2024));
  assert.ok(periodSortKey('Februari', 'bulan') < periodSortKey('Desember', 'bulan'));
});
