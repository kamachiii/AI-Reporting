import assert from 'node:assert/strict';
import test from 'node:test';
import {
  cabangAktif, detikBerjalan, hitunganTab, kodeAwal, pesanGantiStatus, tabDariParam, tabTujuan, tentukanPantau,
} from '../src/utils/evaluasiHalaman.js';

test('tabDariParam menolak nilai tak dikenal', () => {
  assert.equal(tabDariParam('kasus'), 'kasus');
  assert.equal(tabDariParam('riwayat'), 'riwayat');
  assert.equal(tabDariParam('lain'), 'ringkasan');
  assert.equal(tabDariParam(null), 'ringkasan');
});

test('tabTujuan berputar di kedua arah', () => {
  assert.equal(tabTujuan(2, 1).id, 'ringkasan');
  assert.equal(tabTujuan(0, -1).id, 'kasus');
  assert.equal(tabTujuan(0, 1).id, 'riwayat');
});

test('cabangAktif membuang cabang nonaktif dan menerima bukan-daftar', () => {
  const hasil = [
    { branch_code: 'A' }, { branch_code: 'B', is_active: false },
    { branch_code: 'C', branch_active: false }, { branch_code: 'D', is_active: true },
  ];
  assert.deepEqual(cabangAktif(hasil).map((t) => t.branch_code), ['A', 'D']);
  assert.deepEqual(cabangAktif(null), []);
});

test('kodeAwal: pilihan lama, parameter URL, lalu cabang pertama', () => {
  const aktif = [{ branch_code: 'A' }, { branch_code: 'B' }];
  assert.equal(kodeAwal('B', aktif, 'A'), 'B');
  assert.equal(kodeAwal('', aktif, 'B'), 'B');
  assert.equal(kodeAwal('', aktif, 'Z'), 'A');
  assert.equal(kodeAwal('', [], null), '');
});

test('tentukanPantau mengutamakan run yang dimulai halaman untuk cabang yang sama', () => {
  const pantau = { kode: 'A', id: 7, mulai: 5, bukaSaatSelesai: true };
  assert.equal(tentukanPantau({ pantau, kode: 'A', runAktif: { id: 9 }, sekarang: 100 }), pantau);
  assert.equal(tentukanPantau({ pantau, kode: 'B', runAktif: null, sekarang: 100 }), null);
});

test('tentukanPantau memakai run berjalan dari daftar dengan waktu mulai dari created_at', () => {
  const hasil = tentukanPantau({ pantau: null, kode: 'A', runAktif: { id: 9, created_at: '2026-01-01T00:00:00Z' }, sekarang: 100 });
  assert.deepEqual(hasil, { kode: 'A', id: 9, mulai: Date.parse('2026-01-01T00:00:00Z'), bukaSaatSelesai: false });
  const cadangan = tentukanPantau({ pantau: null, kode: 'A', runAktif: { id: 9, created_at: 'rusak' }, sekarang: 100 });
  assert.equal(cadangan.mulai, 100);
});

test('detikBerjalan tidak pernah negatif', () => {
  assert.equal(detikBerjalan(null, 5000), 0);
  assert.equal(detikBerjalan({ mulai: 1000 }, 4500), 3);
  assert.equal(detikBerjalan({ mulai: 9000 }, 4500), 0);
});

test('hitunganTab dan pesanGantiStatus', () => {
  assert.deepEqual(hitunganTab([1, 2], { aktif: 3, total: 5 }), { ringkasan: null, riwayat: 2, kasus: '3/5' });
  assert.match(pesanGantiStatus({ id: 4, aktif: true }), /#4 dinonaktifkan/);
  assert.match(pesanGantiStatus({ id: 4, aktif: false }), /#4 diaktifkan/);
});
