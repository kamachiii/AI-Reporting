import test from 'node:test';
import assert from 'node:assert/strict';
import {akhiriSesiKedaluwarsa, bacaProfilTersimpan, hapusSesi, profilTanpaToken, simpanSesi} from '../src/utils/sesi.js';

const storageTiruan = () => {
  const isi = new Map();
  return {isi, getItem: (k) => isi.get(k) ?? null, setItem: (k, v) => isi.set(k, String(v)), removeItem: (k) => isi.delete(k)};
};

// Review 4.5: token sesi di cookie HttpOnly. Tidak ada token (sesi maupun CSRF) yang boleh masuk localStorage.
test('simpanSesi hanya menyimpan profil, tanpa token sesi maupun CSRF', () => {
  const storage = storageTiruan();
  simpanSesi(storage, {access_token: 'rahasia', token_type: 'bearer', csrf_token: 'csrf-x', username: 'u', role: 'user'});
  assert.equal(storage.getItem('access_token'), null);
  assert.deepEqual([...storage.isi.keys()], ['user_data']);
  assert.deepEqual(JSON.parse(storage.getItem('user_data')), {username: 'u', role: 'user'});
  assert.ok(!storage.getItem('user_data').includes('rahasia') && !storage.getItem('user_data').includes('csrf-x'));
});

test('simpanSesi membersihkan token versi lama yang masih tersisa', () => {
  const storage = storageTiruan();
  storage.setItem('access_token', 'token-lama');
  simpanSesi(storage, {username: 'u'});
  assert.equal(storage.getItem('access_token'), null);
});

test('profilTanpaToken tidak mengubah objek asli dan aman untuk nilai kosong', () => {
  const asli = {access_token: 'x', csrf_token: 'c', username: 'u'};
  assert.deepEqual(profilTanpaToken(asli), {username: 'u'});
  assert.equal(asli.access_token, 'x');
  assert.equal(profilTanpaToken(null), null);
});

test('bacaProfilTersimpan memakai profil tanpa token dan membuang token lama', () => {
  const storage = storageTiruan();
  storage.setItem('access_token', 'token-lama');
  storage.setItem('user_data', JSON.stringify({access_token: 'salinan', username: 'u', role: 'admin'}));
  assert.deepEqual(bacaProfilTersimpan(storage), {username: 'u', role: 'admin'});
  assert.equal(storage.getItem('access_token'), null);
  assert.ok(!storage.getItem('user_data').includes('salinan'));
});

test('bacaProfilTersimpan: tanpa profil atau profil rusak berarti belum login', () => {
  assert.equal(bacaProfilTersimpan(storageTiruan()), null);
  const rusak = storageTiruan();
  rusak.setItem('user_data', '{bukan json');
  assert.equal(bacaProfilTersimpan(rusak), null);
  assert.equal(rusak.isi.size, 0);
});

test('sesi kedaluwarsa membersihkan penyimpanan, menandai notifikasi, dan memuat ulang', () => {
  const localStorage = storageTiruan(), sessionStorage = storageTiruan();
  let dimuatUlang = 0;
  simpanSesi(localStorage, {username: 'u'});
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
