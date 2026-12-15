import test from 'node:test';
import assert from 'node:assert/strict';

import {
  idPengguna, idSaya, kandidatPerusahaan, kandidatPlatform, kelompokPerPerusahaan, penggunaAktif,
  perusahaanAktif,
} from '../src/utils/delegasi.js';

const USERS = [
  { id: 1, username: 'root', role: 'admin' },
  { id: 2, username: 'a', role: 'sales' },
  { id: 3, username: 'b', role: 'sales', is_active: false },
  { id: 4, username: 'c', role: 'kasir', is_active: true },
  { id: 5, username: 'd', role: 'kasir' },
];

test('penggunaAktif membuang akun nonaktif dan admin utama', () => {
  assert.deepEqual(penggunaAktif(USERS).map((u) => u.id), [2, 4, 5]);
});

test('kandidat platform tidak termasuk pemegang admin platform atau admin perusahaan', () => {
  const aktif = penggunaAktif(USERS);
  const idPlatform = idPengguna([{ user_id: 2 }]);
  const idAdmin = idPengguna([{ user_id: 4 }, { user_id: 4 }]);
  assert.deepEqual(kandidatPlatform(aktif, idPlatform, idAdmin).map((u) => u.id), [5]);
  assert.deepEqual(kandidatPerusahaan(aktif, idPlatform).map((u) => u.id), [4, 5]);
});

test('perusahaanAktif dan idSaya', () => {
  assert.deepEqual(perusahaanAktif([{ code: 'A' }, { code: 'B', is_active: false }, { code: 'C', is_active: true }]).map((k) => k.code), ['A', 'C']);
  assert.equal(idSaya({ id: 7 }), 7);
  assert.equal(idSaya({ user_id: 8 }), 8);
  assert.equal(idSaya({ id: 0, user_id: 8 }), 0);
  assert.equal(idSaya(null), null);
  assert.equal(idSaya({}), null);
});

test('kelompokPerPerusahaan: urutan muncul, nama jatuh ke kode', () => {
  const grup = kelompokPerPerusahaan([
    { company_code: 'B', company_name: 'Bravo', user_id: 1 },
    { company_code: 'A', user_id: 2 },
    { company_code: 'B', company_name: 'Bravo', user_id: 3 },
  ]);
  assert.deepEqual(grup.map((g) => [g.kode, g.nama, g.baris.length]), [['B', 'Bravo', 2], ['A', 'A', 1]]);
  assert.deepEqual(kelompokPerPerusahaan([]), []);
});
