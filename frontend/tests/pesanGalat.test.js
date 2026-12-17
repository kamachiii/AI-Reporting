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

// FastAPI membalas 422 dengan `detail` berupa array objek. Kalau array itu dikembalikan apa adanya lalu
// dirender, React melempar "Objects are not valid as a React child" dan seluruh halaman runtuh.
test('pesanGalat hanya mengembalikan teks: detail 422 berupa array atau objek jatuh ke kalimat bawaan', () => {
  const unprocessable = [{ type: 'missing', loc: ['body', 'nama'], msg: 'Field required' }];
  assert.equal(pesanGalat({ response: { data: { detail: unprocessable } } }, 'Gagal.'), 'Gagal.');
  assert.equal(pesanGalat({ response: { data: { detail: { kode: 1 } } } }, 'Gagal.'), 'Gagal.');
  assert.equal(pesanGalat({ response: { data: { detail: 42 } } }, 'Gagal.'), 'Gagal.');
  assert.equal(typeof pesanGalat({ response: { data: { detail: unprocessable } } }, 'Gagal.'), 'string');
});

test('pesanGalat membaca bentuk objek yang dikenal: { message } dan { errors: [teks] }', () => {
  assert.equal(pesanGalat({ response: { data: { detail: { message: 'Scope sudah ada.' } } } }, 'Gagal.'), 'Scope sudah ada.');
  assert.equal(pesanGalat({ response: { data: { detail: { errors: ['Istilah ganda.'] } } } }, 'Gagal.'), 'Istilah ganda.');
  assert.equal(pesanGalat({ response: { data: { detail: { errors: [{ x: 1 }] } } } }, 'Gagal.'), 'Gagal.');
  assert.equal(pesanGalat({ response: { data: { detail: { message: '  ' } } } }, 'Gagal.'), 'Gagal.');
});
