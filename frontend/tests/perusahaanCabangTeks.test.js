import assert from 'node:assert/strict';
import test from 'node:test';
import {
  cabangUntukPutus, galatMenyebutTenant, konfirmasiHapusCabang, konfirmasiHapusCompany, konfirmasiPutusTenant,
  konfirmasiToggleCabang, konfirmasiToggleCompany, payloadToggleCompany, pesanToggleCabang, pesanToggleCompany,
} from '../src/utils/perusahaanCabangTeks.js';

test('toggle perusahaan: teks, varian, payload, dan pesan mengikuti status saat ini', () => {
  const aktif = { code: 'P1', name: 'PT A', address: null, is_active: true };
  const jeda = { ...aktif, is_active: false, address: 'Jl. X' };
  assert.equal(konfirmasiToggleCompany(aktif).title, 'Nonaktifkan Perusahaan?');
  assert.equal(konfirmasiToggleCompany(aktif).confirmVariant, 'danger');
  assert.match(konfirmasiToggleCompany(aktif).message, /^Akses ke semua cabang PT A akan dijeda/);
  assert.equal(konfirmasiToggleCompany(jeda).confirmText, 'Aktifkan perusahaan');
  assert.equal(konfirmasiToggleCompany(jeda).confirmVariant, 'primary');
  assert.deepEqual(payloadToggleCompany(aktif), { name: 'PT A', address: '', is_active: false });
  assert.deepEqual(payloadToggleCompany(jeda), { name: 'PT A', address: 'Jl. X', is_active: true });
  assert.equal(pesanToggleCompany(aktif), 'Perusahaan berhasil dinonaktifkan');
  assert.equal(pesanToggleCompany(jeda), 'Perusahaan berhasil diaktifkan');
});

test('toggle cabang: teks dan pesan', () => {
  const b = { code: 'C1', name: 'Cabang Satu', is_active: false };
  assert.equal(konfirmasiToggleCabang(b).title, 'Aktifkan Cabang?');
  assert.match(konfirmasiToggleCabang(b).message, /C1 - Cabang Satu akan dibuka kembali/);
  assert.equal(konfirmasiToggleCabang({ ...b, is_active: true }).confirmText, 'Jeda cabang');
  assert.equal(pesanToggleCabang(b), 'Cabang C1 berhasil diaktifkan');
  assert.equal(pesanToggleCabang({ ...b, is_active: true }), 'Cabang C1 berhasil dinonaktifkan');
});

test('konfirmasi hapus tidak membawa varian (dialog memakai bawaan danger)', () => {
  assert.equal(konfirmasiHapusCompany('P1').title, 'Hapus Perusahaan?');
  assert.match(konfirmasiHapusCompany('P1').message, /Perusahaan P1 beserta semua cabang/);
  assert.equal(konfirmasiHapusCabang('C1').confirmVariant, undefined);
  assert.match(konfirmasiHapusCabang('C1').message, /^Cabang C1 akan dihapus permanen/);
});

test('galatMenyebutTenant tidak peka huruf besar dan menerima non-string', () => {
  assert.equal(galatMenyebutTenant('Masih ada Tenant terhubung'), true);
  assert.equal(galatMenyebutTenant('Gagal'), false);
  assert.equal(galatMenyebutTenant(undefined), false);
});

test('cabangUntukPutus menerima kode atau objek cabang', () => {
  const daftar = [{ code: 'C1', name: 'Satu' }];
  assert.deepEqual(cabangUntukPutus('C1', daftar), { code: 'C1', name: 'Satu' });
  assert.deepEqual(cabangUntukPutus('C9', daftar), { code: 'C9', name: 'C9' });
  assert.deepEqual(cabangUntukPutus('C9', undefined), { code: 'C9', name: 'C9' });
  assert.deepEqual(cabangUntukPutus({ code: 'C2', name: 'Dua' }, daftar), { code: 'C2', name: 'Dua' });
});

test('konfirmasiPutusTenant menyebut kode, nama, dan label database', () => {
  const k = konfirmasiPutusTenant({ code: 'C1', name: 'Satu', dbLabel: 'db_satu' });
  assert.equal(k.confirmText, 'Putuskan');
  assert.equal(k.confirmVariant, 'danger');
  assert.match(k.message, /cabang C1 \(Satu\) dan "db_satu" akan diputus/);
});
