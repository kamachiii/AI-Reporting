import assert from 'node:assert/strict';
import test from 'node:test';
import { aturanLabelSumbuX } from '../src/utils/labelSumbu.js';

test('sampai 8 kategori: semua label tampil tegak', () => {
  for (const n of [1, 5, 8]) {
    const aturan = aturanLabelSumbuX(n);
    assert.equal(aturan.interval, 0);
    assert.equal(aturan.angle, 0);
    assert.equal(aturan.textAnchor, 'middle');
  }
});

test('9 sampai 14 kategori (mis. 12 bulan): semua label tampil dan dimiringkan', () => {
  for (const n of [9, 11, 12, 14]) {
    const aturan = aturanLabelSumbuX(n);
    assert.equal(aturan.interval, 0);
    assert.equal(aturan.angle, -30);
    assert.equal(aturan.textAnchor, 'end');
    assert.ok(aturan.height > 30, 'ruang label miring lebih tinggi');
  }
});

test('lebih dari 14 kategori memakai perilaku bawaan yang menjaga label awal dan akhir', () => {
  const aturan = aturanLabelSumbuX(15);
  assert.equal(aturan.interval, 'preserveStartEnd');
  assert.equal(aturan.angle, 0);
});

test('jumlah tidak valid tidak menimbulkan galat dan tidak memaksa semua label', () => {
  for (const n of [0, -3, NaN, undefined]) {
    assert.equal(aturanLabelSumbuX(n).interval, 'preserveStartEnd');
  }
});
