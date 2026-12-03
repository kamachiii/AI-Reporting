import test from 'node:test';
import assert from 'node:assert/strict';
import {akhiriSesiKedaluwarsa, hapusSesi, profilTanpaToken, simpanSesi} from '../src/utils/sesi.js';

const storageTiruan = () => {
  const isi = new Map();
  return {isi, getItem: (k) => isi.get(k) ?? null, setItem: (k, v) => isi.set(k, String(v)), removeItem: (k) => isi.delete(k)};
};

test('token tidak digandakan ke user_data', () => {
  const storage = storageTiruan();
  simpanSesi(storage, {access_token: 'rahasia', token_type: 'bearer', username: 'u', role: 'user'});
  assert.equal(storage.getItem('access_token'), 'rahasia');
  const profil = JSON.parse(storage.getItem('user_data'));
  assert.deepEqual(profil, {username: 'u', role: 'user'});
  assert.ok(!storage.getItem('user_data').includes('rahasia'));
});

test('profilTanpaToken tidak mengubah objek asli dan aman untuk nilai kosong', () => {
  const asli = {access_token: 'x', username: 'u'};
  assert.deepEqual(profilTanpaToken(asli), {username: 'u'});
  assert.equal(asli.access_token, 'x');
  assert.equal(profilTanpaToken(null), null);
});

test('sesi kedaluwarsa membersihkan penyimpanan, menandai notifikasi, dan memuat ulang', () => {
  const localStorage = storageTiruan(), sessionStorage = storageTiruan();
  let dimuatUlang = 0;
  simpanSesi(localStorage, {access_token: 't', username: 'u'});
  akhiriSesiKedaluwarsa({localStorage, sessionStorage, location: {reload: () => { dimuatUlang += 1; }}});
  assert.equal(localStorage.isi.size, 0);
  assert.equal(sessionStorage.getItem('session_expired'), '1');
  assert.equal(dimuatUlang, 1);
  hapusSesi(localStorage);
});

test('401 paralel hanya memuat ulang sekali', () => {
  let dimuatUlang = 0;
  const win = {localStorage: storageTiruan(), sessionStorage: storageTiruan(), location: {reload: () => { dimuatUlang += 1; }}};
  akhiriSesiKedaluwarsa(win);
  akhiriSesiKedaluwarsa(win);
  akhiriSesiKedaluwarsa(win);
  assert.equal(dimuatUlang, 1);
});
