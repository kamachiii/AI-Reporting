import test from 'node:test';
import assert from 'node:assert/strict';

import { ringkasSumber, tahapSumber } from '../src/utils/sumberKategori.js';
import { kategoriEfektif, ringkasAkses } from '../src/utils/kategoriIzin.js';

const sumber = (mode, ringkasan) => ({ mode, ringkasan });

test('tahapSumber: skema belum dipanen', () => {
  assert.equal(tahapSumber(sumber('lama', { katalog_tersedia: false, katalog_tabel: 0 })).tahap, 'katalog');
  assert.equal(tahapSumber(sumber('lama', { katalog_tabel: 0 })).tahap, 'katalog');
});

test('tahapSumber: masih ada objek tanpa kategori', () => {
  const t = tahapSumber(sumber('lama', { katalog_tabel: 200, tabel_dipetakan: 150, belum_dipetakan: 50 }));
  assert.equal(t.tahap, 'petakan');
  assert.equal(t.persen, 75);
  assert.equal(t.belum, 50);
});

test('tahapSumber: semua terpetakan tinggal diaktifkan, lalu aktif', () => {
  const r = { katalog_tabel: 10, tabel_dipetakan: 10, belum_dipetakan: 0 };
  assert.equal(tahapSumber(sumber('lama', r)).tahap, 'aktifkan');
  const aktif = tahapSumber(sumber('kategori', r));
  assert.equal(aktif.tahap, 'aktif');
  assert.equal(aktif.tuntas, true);
});

test('ringkasSumber menghitung per tahap', () => {
  const daftar = [
    sumber('kategori', { katalog_tabel: 5, belum_dipetakan: 0 }),
    sumber('lama', { katalog_tabel: 5, belum_dipetakan: 2 }),
    sumber('lama', { katalog_tabel: 5, belum_dipetakan: 0 }),
  ];
  assert.deepEqual(ringkasSumber(daftar), { katalog: 0, petakan: 1, aktifkan: 1, aktif: 1 });
});

const POHON = [
  { id: 1, nama: 'Keuangan', kode: 'finance', children: [{ id: 2, nama: 'Kas', kode: 'finance/kas', children: [] }, { id: 3, nama: 'Jurnal', kode: 'finance/jurnal', children: [] }] },
  { id: 4, nama: 'Servis', kode: 'service', deskripsi: 'Bengkel', children: [{ id: 5, nama: 'WO', kode: 'service/wo', children: [] }] },
  { id: 6, nama: 'Sistem', kode: 'sys', children: [] },
];

test('ringkasAkses: penuh, sebagian, dan kosong per kelompok utama', () => {
  const efektif = kategoriEfektif(POHON, new Set([1, 5]));
  const hasil = ringkasAkses(POHON, efektif);
  assert.deepEqual(hasil.map((h) => [h.kode, h.status, h.terpilih, h.total]), [
    ['finance', 'penuh', 3, 3],
    ['service', 'sebagian', 1, 2],
    ['sys', 'kosong', 0, 1],
  ]);
  assert.equal(hasil[1].deskripsi, 'Bengkel');
});

test('ringkasAkses tanpa pohon mengembalikan daftar kosong', () => {
  assert.deepEqual(ringkasAkses(null, new Set()), []);
});
