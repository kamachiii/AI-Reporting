import assert from 'node:assert/strict';
import test from 'node:test';
import {
  belumBisaDisimpan, cabangAktifSemua, cabangPerusahaan, formAwalUser, galatValidasiUser, hapusPenugasan,
  peranBisaDipilih, peranModeLama, peranSamaAwal, perusahaanDipakaiLain, pilihanPerusahaanPenugasan, samakanRole,
  susunPayloadUser, tambahPenugasan, toggleKode, ubahJadiAdmin, ubahPenugasan,
} from '../src/utils/userForm.js';

test('formAwalUser: tambah baru memakai mode role per perusahaan; edit mengikuti pengguna', () => {
  assert.deepEqual(formAwalUser(null), {
    username: '', email: '', password: '', role: 'user', branch_codes: [], company_roles: [], company_roles_configured: true,
  });
  const edit = formAwalUser({ username: 'budi', email: 'b@x.id', role: 'analis', branches: ['C1'], company_roles: [{ company_code: 'P1', role: 'analis' }] });
  assert.equal(edit.username, 'budi');
  assert.equal(edit.role, 'analis');
  assert.deepEqual(edit.branch_codes, ['C1']);
  assert.equal(edit.company_roles_configured, false);
  assert.equal(formAwalUser({ username: 'x', company_roles_configured: 1 }).company_roles_configured, true);
});

test('peranSamaAwal mengambil role penugasan pertama', () => {
  assert.equal(peranSamaAwal(null), 'user');
  assert.equal(peranSamaAwal({ company_roles: [{ role: 'analis' }] }), 'analis');
});

test('peranBisaDipilih: tanpa admin, tanpa duplikat, role tanpa sumber hanya bila sedang dipakai', () => {
  const roles = [
    { role: 'admin' }, { role: 'user', label: 'dobel' }, { role: 'analis' },
    { role: 'kosong', requires_source_mapping: true, mapped_source_count: 0 },
    { role: 'terpetakan', requires_source_mapping: true, mapped_source_count: 2 },
  ];
  assert.deepEqual(peranBisaDipilih(roles, null).map(r => r.role), ['user', 'analis', 'terpetakan']);
  assert.deepEqual(peranBisaDipilih(roles, { role: 'kosong' }).map(r => r.role), ['user', 'analis', 'kosong', 'terpetakan']);
  assert.equal(peranBisaDipilih(roles, null)[0].allowed_branches_mode, 'own');
});

test('peranModeLama tidak membuang admin dan tidak menghapus duplikat', () => {
  const hasil = peranModeLama([{ role: 'admin' }, { role: 'user' }], null);
  assert.deepEqual(hasil.map(r => r.role), ['user', 'admin', 'user']);
});

test('toggleKode menambah atau membuang kode', () => {
  assert.deepEqual(toggleKode(['A'], 'B'), ['A', 'B']);
  assert.deepEqual(toggleKode(['A', 'B'], 'A'), ['B']);
});

test('tambahPenugasan memilih perusahaan aktif pertama yang belum dipakai', () => {
  const aktif = [{ code: 'P1' }, { code: 'P2' }];
  assert.deepEqual(tambahPenugasan([], aktif), [{ company_code: 'P1', role: 'user', branch_codes: [] }]);
  const dua = tambahPenugasan([{ company_code: 'P1', role: 'x', branch_codes: [] }], aktif);
  assert.equal(dua[1].company_code, 'P2');
  assert.equal(tambahPenugasan(dua, aktif), null);
});

test('ubah, hapus, dan samakan penugasan', () => {
  const daftar = [{ company_code: 'P1', role: 'a', branch_codes: ['C1'] }, { company_code: 'P2', role: 'b', branch_codes: [] }];
  assert.deepEqual(ubahPenugasan(daftar, 1, { role: 'z' })[1], { company_code: 'P2', role: 'z', branch_codes: [] });
  assert.equal(ubahPenugasan(daftar, 1, { role: 'z' })[0], daftar[0]);
  assert.deepEqual(hapusPenugasan(daftar, 0).map(a => a.company_code), ['P2']);
  const sama = samakanRole(daftar, [{ code: 'P1' }, { code: 'P3' }], 'r');
  assert.deepEqual(sama, [
    { company_code: 'P1', role: 'r', branch_codes: ['C1'] },
    { company_code: 'P3', role: 'r', branch_codes: [] },
  ]);
});

test('pilihan perusahaan satu penugasan menyingkirkan yang dipakai penugasan lain', () => {
  const daftar = [{ company_code: 'P1' }, { company_code: 'P2' }];
  const lain = perusahaanDipakaiLain(daftar, 0);
  assert.deepEqual([...lain], ['P2']);
  const aktif = [{ code: 'P1', name: 'Satu' }, { code: 'P2', name: 'Dua' }, { code: 'P3', name: 'Tiga' }];
  const pilihan = pilihanPerusahaanPenugasan(aktif[0], aktif, lain, 'P1');
  assert.deepEqual(pilihan.map(p => p.value), ['P1', 'P3']);
  assert.deepEqual(pilihanPerusahaanPenugasan(undefined, aktif, new Set(), 'PX').map(p => p.value), ['P1', 'P2', 'P3']);
});

test('cabang yang bisa dipilih harus aktif dan perusahaannya aktif', () => {
  const cabang = [
    { code: 'C1', company_code: 'P1', is_active: true, company_active: true },
    { code: 'C2', company_code: 'P1', is_active: false, company_active: true },
    { code: 'C3', company_code: 'P2', is_active: true, company_active: true },
    { code: 'C4', company_code: 'P1', is_active: true, company_active: false },
  ];
  assert.deepEqual(cabangPerusahaan(cabang, 'P1').map(c => c.code), ['C1']);
  assert.deepEqual(cabangAktifSemua(cabang).map(c => c.code), ['C1', 'C3']);
});

test('ubahJadiAdmin mengosongkan penugasan dan cabang, membaliknya saat dicabut', () => {
  const prev = { role: 'user', company_roles: [{ company_code: 'P1' }], branch_codes: ['C1'], company_roles_configured: true };
  const admin = ubahJadiAdmin(prev, true);
  assert.equal(admin.role, 'admin');
  assert.equal(admin.company_roles_configured, false);
  assert.deepEqual(admin.company_roles, []);
  const balik = ubahJadiAdmin({ ...admin, company_roles: [{ company_code: 'P9' }] }, false);
  assert.equal(balik.role, 'user');
  assert.equal(balik.company_roles_configured, true);
  assert.deepEqual(balik.company_roles, [{ company_code: 'P9' }]);
  assert.deepEqual(balik.branch_codes, []);
});

test('galatValidasiUser: urutan pemeriksaan dan pengecualian mode edit', () => {
  const dasar = { username: 'ab', password: '1234567', company_roles_configured: true, company_roles: [] };
  assert.equal(galatValidasiUser(dasar, false), 'Username minimal 3 karakter.');
  assert.equal(galatValidasiUser({ ...dasar, username: ' abc ' }, false), 'Password minimal 8 karakter.');
  assert.equal(galatValidasiUser({ ...dasar, username: 'abc' }, false), 'Password minimal 8 karakter.');
  assert.equal(galatValidasiUser({ ...dasar, username: 'abc', password: '12345678' }, false), 'Tambahkan minimal satu perusahaan dan role untuk akun ini.');
  assert.equal(galatValidasiUser(dasar, true), 'Tambahkan minimal satu perusahaan dan role untuk akun ini.');
  assert.equal(galatValidasiUser({ ...dasar, company_roles_configured: false }, true), '');
});

test('susunPayloadUser: mode perusahaan memakai role netral, mode lama memakai role dan cabang', () => {
  const perusahaan = { username: ' budi ', email: ' ', password: '', role: 'analis', branch_codes: ['C1'], company_roles: [{ company_code: 'P1' }], company_roles_configured: true };
  assert.deepEqual(susunPayloadUser(perusahaan, true), {
    username: 'budi', email: null, role: 'user', branch_codes: [], company_roles: [{ company_code: 'P1' }],
  });
  assert.equal(susunPayloadUser(perusahaan, false).password, '');
  const lama = { ...perusahaan, company_roles_configured: false, password: 'rahasia123', email: 'b@x.id' };
  const payload = susunPayloadUser(lama, true);
  assert.equal(payload.role, 'analis');
  assert.deepEqual(payload.branch_codes, ['C1']);
  assert.equal(payload.company_roles, undefined);
  assert.equal(payload.password, 'rahasia123');
  assert.deepEqual(susunPayloadUser({ ...lama, role: 'admin' }, true).branch_codes, []);
  assert.equal('password' in susunPayloadUser({ ...lama, password: '' }, true), false);
});

test('belumBisaDisimpan', () => {
  assert.equal(belumBisaDisimpan({ company_roles_configured: true, company_roles: [] }, []), true);
  assert.equal(belumBisaDisimpan({ company_roles_configured: true, company_roles: [1] }, []), false);
  assert.equal(belumBisaDisimpan({ company_roles_configured: false, role: 'user' }, []), true);
  assert.equal(belumBisaDisimpan({ company_roles_configured: false, role: 'admin' }, []), false);
  assert.equal(belumBisaDisimpan({ company_roles_configured: false, role: 'user' }, [1]), false);
});
