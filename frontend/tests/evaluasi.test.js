import test from 'node:test';
import assert from 'node:assert/strict';

import {
  infoKesehatan, kasusAktif, kegagalanRun, kelasNada, labelDurasi, pengujiTersedia,
  persenLulus, pesanGalatEval, ringkasRun,
} from '../src/utils/evaluasi.js';

test('status kesehatan dikenal punya label, arti, dan kepercayaan yang benar', () => {
  assert.deepEqual(['sah', 'perhatian', 'diragukan', 'tidak_sah'].map((s) => infoKesehatan(s).dipercaya),
    [true, true, false, false]);
  assert.equal(infoKesehatan('tidak_sah').label, 'Tidak sah');
  assert.match(infoKesehatan('diragukan').arti, /ulangi/i);
});

test('run tanpa status (lama) belum dinilai: tidak dianggap bersih maupun kotor', () => {
  for (const nilai of [null, undefined, '', 'aneh']) {
    const info = infoKesehatan(nilai);
    assert.equal(info.label, 'Belum dinilai');
    assert.equal(info.dipercaya, null);
  }
});

test('persen lulus dibulatkan dan aman untuk total nol atau data rusak', () => {
  assert.equal(persenLulus({ total: 38, lulus: 29 }), 76);
  assert.equal(persenLulus({ total: 3, lulus: 1 }), 33);
  assert.equal(persenLulus({ total: 0, lulus: 0 }), null);
  assert.equal(persenLulus({}), null);
  assert.equal(persenLulus(null), null);
});

test('ringkasan run menggabungkan teks lulus, persen, dan kepercayaan', () => {
  const r = ringkasRun({ total: 38, lulus: 9, kesehatan: 'tidak_sah' });
  assert.equal(r.teksLulus, '9/38');
  assert.equal(r.persen, 24);
  assert.equal(r.dipercaya, false);
  assert.equal(ringkasRun({ total: 38, lulus: 36, kesehatan: 'sah' }).dipercaya, true);
  assert.equal(ringkasRun({ total: 1, lulus: 1 }).dipercaya, null);
});

test('penguji: hanya pengguna aktif berrole chat dengan akses cabang, terurut', () => {
  const users = [
    { id: 1, username: 'zeta', role: 'user', is_active: true, branches: ['TST_01'] },
    { id: 2, username: 'alfa', role: 'service_manager', is_active: true, branches: [], company_roles: [{ branch_codes: ['TST_01'] }] },
    { id: 3, username: 'nonaktif', role: 'user', is_active: false, branches: ['TST_01'] },
    { id: 4, username: 'admin', role: 'admin', is_active: true, branches: ['TST_01'] },
    { id: 5, username: 'cabanglain', role: 'user', is_active: true, branches: ['TST_02'] },
  ];
  assert.deepEqual(pengujiTersedia(users, 'TST_01').map((u) => u.username), ['alfa', 'zeta']);
  assert.deepEqual(pengujiTersedia(users, ''), []);
  assert.deepEqual(pengujiTersedia(null, 'TST_01'), []);
});

test('kasus aktif dihitung dari flag aktif', () => {
  assert.equal(kasusAktif([{ aktif: true }, { aktif: false }, { aktif: true }]), 2);
  assert.equal(kasusAktif(null), 0);
});

test('kegagalan run memuat hanya kasus tidak lulus dan membatasi jumlah', () => {
  const detail = [
    { id: 1, pertanyaan: 'a', status: 'persis' },
    { id: 2, pertanyaan: 'b', status: 'semantik' },
    { id: 3, pertanyaan: 'c', status: 'gagal', alasan: 'Layanan AI gagal memproses permintaan.' },
    { id: 4, pertanyaan: 'd', status: 'pelanggaran', alasan: 'ditolak verifier' },
  ];
  const gagal = kegagalanRun(detail);
  assert.deepEqual(gagal.map((g) => g.id), [3, 4]);
  assert.equal(gagal[0].alasan, 'Layanan AI gagal memproses permintaan.');
  assert.equal(kegagalanRun(detail, 1).length, 1);
  assert.deepEqual(kegagalanRun(null), []);
});

test('durasi terbaca manusia', () => {
  assert.equal(labelDurasi(9), '9 dtk');
  assert.equal(labelDurasi(200), '3 mnt 20 dtk');
  assert.equal(labelDurasi(-4), '0 dtk');
  assert.equal(labelDurasi('x'), '0 dtk');
});

test('pesan galat memakai detail teks, detail.message, atau pesan batas waktu', () => {
  assert.equal(pesanGalatEval({ response: { data: { detail: 'Akses ditolak' } } }), 'Akses ditolak');
  assert.equal(pesanGalatEval({ response: { data: { detail: { message: 'Kuota habis' } } } }), 'Kuota habis');
  assert.match(pesanGalatEval({ code: 'ECONNABORTED' }), /batas waktu/);
  assert.equal(pesanGalatEval({}, 'cadangan'), 'cadangan');
});

test('kelas nada tidak pernah kosong', () => {
  for (const nada of ['baik', 'waspada', 'buruk', 'netral', 'tak-dikenal']) {
    assert.ok(kelasNada(nada).length > 0);
  }
});
