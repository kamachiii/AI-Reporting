import test from 'node:test';
import assert from 'node:assert/strict';
import {
  TINGKAT, tingkatAdmin, bolehPanelAdmin, bolehTab, tabPertama,
  labelTingkat, wilayahAdmin, cabangTerpilih,
} from '../src/utils/aksesAdmin.js';
import { TAB_ADMIN } from '../src/utils/tabAdmin.js';

// Kasus adminOp: terdaftar di platform_admins (warisan DB asal) sekaligus
// admin perusahaan LCL. Backend memutuskan admin perusahaan menang, jadi
// frontend harus memakai aturan yang sama — kalau tidak, menu sistem muncul
// lagi meski server menolak setiap permintaannya.
const adminPerusahaan = {
  role: 'user', is_company_admin: true, is_platform_admin: false, companies: ['LCL'],
  admin_branches: [],
};
const adminSistem = { role: 'admin', is_root_admin: true, is_platform_admin: true, companies: [] };
const delegasiPlatform = { role: 'user', is_platform_admin: true, is_company_admin: false };

// Admin cabang = peran yang sama dengan admin perusahaan, wilayahnya satu cabang.
const adminCabang = {
  role: 'user', is_company_admin: true, is_platform_admin: false,
  companies: ['LCL'], admin_branches: ['LCL_01'],
};
const bukanAdmin = { role: 'user', is_company_admin: false, is_platform_admin: false };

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

test('admin perusahaan mendapat dashboard, pengguna, dan role perusahaan', () => {
  const tersedia = TAB_ADMIN.filter((tab) => bolehTab(adminPerusahaan, tab.akses)).map((t) => t.id);
  assert.deepEqual(tersedia, ['dashboard', 'cabang-pengguna', 'perusahaan']);
});

// Dua entri berlabel "Dashboard" pernah hidup berdampingan: satu untuk admin
// sistem, satu untuk admin perusahaan. Admin sistem melihat keduanya sekaligus.
test('hanya ada satu tab Dashboard untuk semua tingkat', () => {
  const dasbor = TAB_ADMIN.filter((tab) => tab.label === 'Dashboard');
  assert.equal(dasbor.length, 1);
  assert.equal(dasbor[0].akses, 'semua');
  for (const user of [adminSistem, adminPerusahaan, adminCabang]) {
    assert.equal(bolehTab(user, 'semua'), true);
  }
});

// Admin cabang harus punya menu dan kemampuan yang sama persis; yang berbeda
// hanya wilayah datanya. Menyembunyikan menu di sini akan membuat satu akun
// kehilangan fungsi hanya karena cabangnya lebih sempit.
test('admin cabang memakai menu yang sama dengan admin perusahaan', () => {
  assert.equal(tingkatAdmin(adminCabang), TINGKAT.CABANG);
  const menuPerusahaan = TAB_ADMIN.filter((tab) => bolehTab(adminPerusahaan, tab.akses)).map((t) => t.id);
  const menuCabang = TAB_ADMIN.filter((tab) => bolehTab(adminCabang, tab.akses)).map((t) => t.id);
  assert.deepEqual(menuCabang, menuPerusahaan);
});

test('admin cabang tetap tidak boleh membuka tab admin sistem', () => {
  for (const tab of TAB_ADMIN.filter((t) => t.akses === 'platform')) {
    assert.equal(bolehTab(adminCabang, tab.akses), false, `${tab.label} seharusnya tertutup`);
  }
});

test('admin sistem melihat semua tab', () => {
  for (const user of [adminSistem, delegasiPlatform]) {
    assert.equal(tingkatAdmin(user), TINGKAT.SISTEM);
    assert.equal(TAB_ADMIN.filter((t) => bolehTab(user, t.akses)).length, TAB_ADMIN.length);
  }
});

test('pengguna biasa tidak punya panel sama sekali', () => {
  assert.equal(tingkatAdmin(bukanAdmin), null);
  assert.equal(bolehPanelAdmin(bukanAdmin), false);
  assert.equal(TAB_ADMIN.filter((t) => bolehTab(bukanAdmin, t.akses)).length, 0);
});

test('akun yang memegang dua tingkat diperlakukan sebagai admin perusahaan', () => {
  // Backend menurunkan is_platform_admin jadi false saat penugasan perusahaan
  // ada, jadi frontend tidak boleh menyimpulkan sendiri dari role saja.
  const duaTingkat = { role: 'user', is_company_admin: true, is_platform_admin: false };
  assert.equal(tingkatAdmin(duaTingkat), TINGKAT.PERUSAHAAN);
});

test('tabPertama mengarah ke tab yang boleh, bukan selalu dashboard sistem', () => {
  assert.equal(tabPertama(adminPerusahaan, TAB_ADMIN)?.id, 'dashboard');
  assert.equal(tabPertama(adminCabang, TAB_ADMIN)?.id, 'dashboard');
  assert.equal(tabPertama(adminSistem, TAB_ADMIN)?.id, 'dashboard');
  assert.equal(tabPertama(bukanAdmin, TAB_ADMIN), null);
});

test('label tingkat dipakai untuk sidebar dan lencana', () => {
  assert.equal(labelTingkat(adminSistem), 'Admin Sistem');
  assert.equal(labelTingkat(delegasiPlatform), 'Admin Sistem');
  assert.equal(labelTingkat(adminPerusahaan), 'Admin Perusahaan');
  assert.equal(labelTingkat(adminCabang), 'Admin Cabang');
  assert.equal(labelTingkat(bukanAdmin), 'Pengguna');
});

test('wilayah admin perusahaan mencakup seluruh cabang perusahaannya', () => {
  assert.equal(wilayahAdmin(adminPerusahaan, 'LCL'), null);
  assert.deepEqual(wilayahAdmin(adminPerusahaan, 'XYZ'), []);
});

test('wilayah admin cabang hanya cabang yang ditugaskan', () => {
  assert.deepEqual(wilayahAdmin(adminCabang, 'LCL'), ['LCL_01']);
  // Perusahaan lain bukan wilayahnya sama sekali.
  assert.deepEqual(wilayahAdmin(adminCabang, 'LCL2'), []);
});

test('wilayah admin sistem tidak dibatasi perusahaan', () => {
  assert.equal(wilayahAdmin(adminSistem, 'APA_SAJA'), null);
});

test('daftar cabang disaring ke wilayah, admin perusahaan melihat semua', () => {
  const semua = [{ code: 'LCL_01' }, { code: 'LCL_02' }, { code: 'LCL_03' }];
  assert.deepEqual(cabangTerpilih(adminCabang, 'LCL', semua), [{ code: 'LCL_01' }]);
  assert.deepEqual(cabangTerpilih(adminPerusahaan, 'LCL', semua), semua);
  assert.deepEqual(cabangTerpilih(adminCabang, 'LCL2', semua), []);
});

test('pengguna kosong tidak dianggap admin', () => {
  for (const nilai of [null, undefined, {}]) {
    assert.equal(bolehPanelAdmin(nilai), false);
  }
});
