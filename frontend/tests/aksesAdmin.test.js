import test from 'node:test';
import assert from 'node:assert/strict';
import { TINGKAT, tingkatAdmin, bolehPanelAdmin, bolehTab, tabPertama } from '../src/utils/aksesAdmin.js';
import { TAB_ADMIN } from '../src/utils/tabAdmin.js';

// Kasus adminOp: terdaftar di platform_admins (warisan DB asal) sekaligus
// admin perusahaan LCL. Backend memutuskan admin perusahaan menang, jadi
// frontend harus memakai aturan yang sama — kalau tidak, menu sistem muncul
// lagi meski server menolak setiap permintaannya.
const adminPerusahaan = {
  role: 'user', is_company_admin: true, is_platform_admin: false, companies: ['LCL'],
};
const adminSistem = { role: 'admin', is_root_admin: true, is_platform_admin: true, companies: [] };
const delegasiPlatform = { role: 'user', is_platform_admin: true, is_company_admin: false };
const adminCabang = { role: 'user', is_company_admin: false, is_platform_admin: false };

test('admin perusahaan dikenali sebagai tingkat perusahaan', () => {
  assert.equal(tingkatAdmin(adminPerusahaan), TINGKAT.PERUSAHAAN);
  assert.equal(bolehPanelAdmin(adminPerusahaan), true);
});

test('admin perusahaan tidak boleh membuka tab admin sistem', () => {
  const sistem = TAB_ADMIN.filter((tab) => tab.akses === 'platform');
  assert.ok(sistem.length > 0);
  for (const tab of sistem) {
    assert.equal(bolehTab(adminPerusahaan, tab.akses), false, `${tab.label} seharusnya tertutup`);
  }
  assert.equal(bolehTab(adminPerusahaan, 'perusahaan'), true);
});

test('admin perusahaan diterima di panel tapi hanya melihat satu tab', () => {
  const tersedia = TAB_ADMIN.filter((tab) => bolehTab(adminPerusahaan, tab.akses));
  assert.deepEqual(tersedia.map((t) => t.id), ['perusahaan']);
});

test('admin sistem melihat semua tab', () => {
  for (const user of [adminSistem, delegasiPlatform]) {
    assert.equal(tingkatAdmin(user), TINGKAT.SISTEM);
    assert.equal(TAB_ADMIN.filter((t) => bolehTab(user, t.akses)).length, TAB_ADMIN.length);
  }
});

test('admin cabang tidak punya panel sama sekali', () => {
  assert.equal(tingkatAdmin(adminCabang), null);
  assert.equal(bolehPanelAdmin(adminCabang), false);
  assert.equal(TAB_ADMIN.filter((t) => bolehTab(adminCabang, t.akses)).length, 0);
});

test('akun yang memegang dua tingkat diperlakukan sebagai admin perusahaan', () => {
  // Backend menurunkan is_platform_admin jadi false saat penugasan perusahaan
  // ada, jadi frontend tidak boleh menyimpulkan sendiri dari role saja.
  const duaTingkat = { role: 'user', is_company_admin: true, is_platform_admin: false };
  assert.equal(tingkatAdmin(duaTingkat), TINGKAT.PERUSAHAAN);
});

test('tabPertama mengarah ke tab yang boleh, bukan dashboard', () => {
  assert.equal(tabPertama(adminPerusahaan, TAB_ADMIN)?.id, 'perusahaan');
  assert.equal(tabPertama(adminSistem, TAB_ADMIN)?.id, 'dashboard');
  assert.equal(tabPertama(adminCabang, TAB_ADMIN), null);
});

test('pengguna kosong tidak dianggap admin', () => {
  for (const nilai of [null, undefined, {}]) {
    assert.equal(bolehPanelAdmin(nilai), false);
  }
});
