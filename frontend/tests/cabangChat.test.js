import test from 'node:test';
import assert from 'node:assert/strict';
import { cabangAktifChat, kodeCabangChat, pilihCabangChat, bacaCabangChat, simpanCabangChat, labelCabangChat } from '../src/utils/cabangChat.js';
import { bolehChat } from '../src/utils/aksesAdmin.js';

test('akun multi-database bisa memilih setiap cabang, bukan hanya yang pertama', () => {
  const user = { allowed_branches: ['LCL_01', 'TST_01', 'TST_01', 'LCL_CH_02'] };
  const kode = kodeCabangChat(user, null);
  assert.deepEqual(kode, ['LCL_01', 'TST_01', 'LCL_CH_02']);
  assert.equal(pilihCabangChat(kode, 'LCL_CH_02'), 'LCL_CH_02');
  assert.equal(pilihCabangChat(kode, null), 'LCL_01');
});

test('daftar server menggantikan data login dan pilihan yang dicabut tidak dipakai', () => {
  const kode = kodeCabangChat({ allowed_branches: ['A', 'B'] }, [{ code: 'B' }]);
  assert.deepEqual(kode, ['B']);
  assert.equal(pilihCabangChat(kode, 'A'), 'B');
  assert.equal(pilihCabangChat([], 'A'), null);
});

test('cabang aktif tidak ditentukan sebelum daftar server selesai, supaya tidak berpindah sendiri', () => {
  const user = { allowed_branches: ['TST_01', 'TST_02', 'TST_03'] };
  const server = [{ code: 'TST_02' }, { code: 'TST_01' }, { code: 'TST_03' }];
  // Sebelum daftar selesai: belum ada cabang, dan tampilan tahu bahwa ini masih memuat.
  assert.deepEqual(cabangAktifChat({ user, daftarServer: null, daftarSelesai: false, tersimpan: null }), { kode: null, memuat: true });
  // Pilihan tersimpan pun menunggu, agar tidak ada permintaan ke cabang yang nanti berubah.
  assert.deepEqual(cabangAktifChat({ user, daftarServer: null, daftarSelesai: false, tersimpan: 'TST_03' }), { kode: null, memuat: true });
  // Sesudah selesai: urutan server yang dipakai, sehingga hasilnya sama untuk login pertama dan muat ulang.
  assert.deepEqual(cabangAktifChat({ user, daftarServer: server, daftarSelesai: true, tersimpan: null }), { kode: 'TST_02', memuat: false });
  assert.deepEqual(cabangAktifChat({ user, daftarServer: server, daftarSelesai: true, tersimpan: 'TST_03' }), { kode: 'TST_03', memuat: false });
});

test('bila daftar server gagal dimuat, chat tetap jalan dengan cabang dari data login', () => {
  const user = { allowed_branches: ['TST_01', 'TST_02'] };
  assert.deepEqual(cabangAktifChat({ user, daftarServer: null, daftarSelesai: true, tersimpan: null }), { kode: 'TST_01', memuat: false });
  assert.deepEqual(cabangAktifChat({ user: { allowed_branches: [] }, daftarServer: null, daftarSelesai: true, tersimpan: null }), { kode: null, memuat: false });
});

test('penyimpanan browser yang rusak tidak menghentikan chat', () => {
  const rusak = { getItem() { throw new Error('x'); }, setItem() { throw new Error('x'); }, removeItem() { throw new Error('x'); } };
  assert.equal(bacaCabangChat(rusak, '1'), null);
  assert.doesNotThrow(() => simpanCabangChat(rusak, '1', 'A'));
  const isi = new Map();
  const aman = { getItem: k => isi.get(k) ?? null, setItem: (k, v) => isi.set(k, v), removeItem: k => isi.delete(k) };
  simpanCabangChat(aman, 'u 1', 'TST_02');
  assert.equal(bacaCabangChat(aman, 'u 1'), 'TST_02');
  assert.equal(bacaCabangChat(aman, 'u 2'), null);
});

test('label menyebut perusahaan dan jenis database', () => {
  assert.equal(labelCabangChat({ code: 'LCL_01', name: 'Lokal', company_name: 'LCL Group', source_engine: 'SQL Server' }),
    'Lokal (LCL_01) · LCL Group · SQL Server');
  assert.equal(labelCabangChat({ code: 'X', name: 'X', connected: false }), 'X · belum terhubung');
});

test('admin perusahaan dan cabang boleh chat, admin sistem tidak', () => {
  assert.equal(bolehChat({ role: 'user', is_company_admin: true, admin_branches: [] }), true);
  assert.equal(bolehChat({ role: 'user', is_company_admin: true, admin_branches: ['LCL_01'] }), true);
  assert.equal(bolehChat({ role: 'user' }), true);
  assert.equal(bolehChat({ role: 'admin', is_platform_admin: true }), false);
  assert.equal(bolehChat({ role: 'user', is_platform_admin: true, is_company_admin: false }), false);
  assert.equal(bolehChat(null), false);
});

test('modal mengelompokkan cabang per perusahaan sesuai urutan cakupan', async () => {
  const { kelompokCabangChat } = await import('../src/utils/cabangChat.js');
  const grup = kelompokCabangChat(['A', 'B', 'C', 'Z'], [
    { code: 'A', company_code: 'LCL', company_name: 'Lokal' },
    { code: 'B', company_code: 'CMP', company_name: 'Company' },
    { code: 'C', company_code: 'LCL', company_name: 'Lokal' },
  ]);
  assert.deepEqual(grup.map(g => [g.company_name, g.cabang.map(c => c.code)]),
    [['Lokal', ['A', 'C']], ['Company', ['B']], ['', ['Z']]]);
});
