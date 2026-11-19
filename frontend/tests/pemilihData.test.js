import test from 'node:test';
import assert from 'node:assert/strict';

import { inisial, labelTerpilih, saringPilihan } from '../src/utils/pemilihData.js';

const PILIHAN = [
  { value: 'CMP_01', label: 'AutoDealer Corp', hint: 'CMP_01' },
  { value: 'LCL', label: 'Localhost', hint: 'LCL' },
  { value: 'TST_02', label: 'Bandung', hint: 'TST_02', keterangan: 'cabang uji' },
];

test('tanpa kata kunci, seluruh pilihan dikembalikan', () => {
  assert.deepEqual(saringPilihan(PILIHAN, '').map((i) => i.value), ['CMP_01', 'LCL', 'TST_02']);
  assert.deepEqual(saringPilihan(PILIHAN, '   ').map((i) => i.value), ['CMP_01', 'LCL', 'TST_02']);
});

test('pencarian mencocokkan nama maupun kode, tanpa peduli huruf besar-kecil', () => {
  assert.deepEqual(saringPilihan(PILIHAN, 'autodealer').map((i) => i.value), ['CMP_01']);
  assert.deepEqual(saringPilihan(PILIHAN, 'cmp_01').map((i) => i.value), ['CMP_01']);
  assert.deepEqual(saringPilihan(PILIHAN, 'BANDUNG').map((i) => i.value), ['TST_02']);
});

test('beberapa kata harus cocok semuanya, bukan salah satu', () => {
  assert.deepEqual(saringPilihan(PILIHAN, 'bandung uji').map((i) => i.value), ['TST_02']);
  assert.deepEqual(saringPilihan(PILIHAN, 'bandung lokal'), []);
});

test('label tombol memakai cadangan saat nilai kosong atau tidak dikenal', () => {
  assert.equal(labelTerpilih(PILIHAN, 'LCL', 'Pilih…'), 'Localhost');
  assert.equal(labelTerpilih(PILIHAN, '', 'Semua cabang'), 'Semua cabang');
  assert.equal(labelTerpilih(PILIHAN, null, 'Pilih…'), 'Pilih…');
  assert.equal(labelTerpilih(PILIHAN, 'TIDAK_ADA', 'Pilih…'), 'Pilih…');
});

test('monogram kartu memakai huruf awal kata pertama dan terakhir', () => {
  assert.equal(inisial({ label: 'AutoDealer Corp' }), 'AC');
  assert.equal(inisial({ label: 'Localhost' }), 'LO');
  assert.equal(inisial({ label: 'TST - Tenant Test' }), 'TT');
  assert.equal(inisial({ label: 'Semua cabang' }), 'SC');
  assert.equal(inisial({ label: 'user_jkt' }), 'UJ');
  assert.equal(inisial({ label: 'user_sales_mgr' }), 'UM');
  assert.equal(inisial({ label: '' , value: 'CMP_01' }), 'C1');
  assert.equal(inisial({ label: '   ' }), '?');
});
