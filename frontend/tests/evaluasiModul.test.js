/**
 * Modul hasil pemecahan evaluasi.js: pintu ekspor dan bagian yang belum tersentuh tests/evaluasi.test.js.
 */
import test from 'node:test';
import assert from 'node:assert/strict';

import * as pintu from '../src/utils/evaluasi.js';
import * as status from '../src/utils/evaluasiStatus.js';
import * as kasus from '../src/utils/evaluasiKasus.js';
import * as riwayat from '../src/utils/evaluasiRiwayat.js';
import * as rincian from '../src/utils/evaluasiRincian.js';

test('pintu evaluasi mengekspor gabungan keempat modul tanpa nama ganda atau hilang', () => {
  const modul = [status, kasus, riwayat, rincian];
  const semua = modul.flatMap((m) => Object.keys(m));
  assert.equal(new Set(semua).size, semua.length, 'nama ekspor tidak boleh ganda antar modul');
  assert.deepEqual(Object.keys(pintu).sort(), [...semua].sort());
  for (const m of modul) for (const nama of Object.keys(m)) assert.equal(pintu[nama], m[nama], nama);
  assert.equal(Object.keys(pintu).length, 48);
});

test('KESEHATAN memuat empat status server dan konstanta batas form', () => {
  assert.deepEqual(Object.keys(pintu.KESEHATAN), ['sah', 'perhatian', 'diragukan', 'tidak_sah']);
  assert.equal(pintu.MAKS_PERTANYAAN, 500);
  assert.equal(pintu.MAKS_GILIRAN_AWAL, 5);
});

test('pengujiTersedia: akun nonaktif atau role non-chat dibuang; akses lewat company_roles dihitung', () => {
  const users = [
    { id: 1, username: 'b', role: 'user', is_active: true, branches: [] , company_roles: [{ branch_codes: ['X'] }] },
    { id: 2, username: 'a', role: 'direksi', is_active: true, branches: ['X'] },
    { id: 3, username: 'c', role: 'user', is_active: false, branches: ['X'] },
    { id: 4, username: 'd', role: 'superadmin', is_active: true, branches: ['X'] },
    { id: 5, username: 'e', role: 'user', is_active: true, branches: ['Y'] },
  ];
  assert.deepEqual(pintu.pengujiTersedia(users, 'X'), [
    { id: 2, username: 'a', role: 'direksi' },
    { id: 1, username: 'b', role: 'user' },
  ]);
});

test('hasilPerKasus memetakan id ke lulus/gagal dan melewati baris tanpa id', () => {
  const peta = pintu.hasilPerKasus([
    { id: 1, status: 'persis' }, { id: 2, status: 'semantik' }, { id: 3, status: 'beda' },
    { id: null, status: 'persis' }, null,
  ]);
  assert.deepEqual([...peta], [[1, 'lulus'], [2, 'lulus'], [3, 'gagal']]);
  assert.equal(pintu.hasilPerKasus(undefined).size, 0);
});
