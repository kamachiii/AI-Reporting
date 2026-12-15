import test from 'node:test';
import assert from 'node:assert/strict';

import { pesanGalat } from '../src/utils/pesanGalat.js';

test('pesanGalat memakai detail dari jawaban server', () => {
  assert.equal(pesanGalat({ response: { data: { detail: 'Role sudah ada.' } } }, 'Gagal.'), 'Role sudah ada.');
});

test('pesanGalat jatuh ke kalimat bawaan bila tidak ada detail', () => {
  assert.equal(pesanGalat(new Error('jaringan'), 'Gagal.'), 'Gagal.');
  assert.equal(pesanGalat({ response: { data: {} } }, 'Gagal.'), 'Gagal.');
  assert.equal(pesanGalat(null, 'Gagal.'), 'Gagal.');
  assert.equal(pesanGalat({ response: { data: { detail: '' } } }, 'Gagal.'), 'Gagal.');
});
