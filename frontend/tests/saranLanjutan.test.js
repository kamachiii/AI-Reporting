import test from 'node:test';
import assert from 'node:assert/strict';
import { saranLanjutan } from '../src/utils/saranLanjutan.js';

test('satu tahun: bandingkan tahun sebelumnya dan rinci per bulan', () => {
  assert.deepEqual(saranLanjutan('Berapa total omzet tahun 2025?'),
    ['Bandingkan dengan tahun 2024', 'Rinci per bulan']);
});

test('sudah per bulan: tidak menyarankan rincian bulanan lagi', () => {
  assert.deepEqual(saranLanjutan('Omzet per bulan tahun 2025'), ['Bandingkan dengan tahun 2024']);
  assert.deepEqual(saranLanjutan('Omzet Juni 2025'), ['Bandingkan dengan tahun 2024']);
});

test('perbandingan, banyak tahun, atau tanpa tahun: tidak ada saran', () => {
  assert.deepEqual(saranLanjutan('Bandingkan 2023 dengan 2024'), []);
  assert.deepEqual(saranLanjutan('Berapa jumlah WO sekarang?'), []);
  assert.deepEqual(saranLanjutan(''), []);
  assert.deepEqual(saranLanjutan(null), []);
});
