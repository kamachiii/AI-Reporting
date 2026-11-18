import test from 'node:test';
import assert from 'node:assert/strict';

import {
  hitungEfektifPerLapisan, lapisanKategori, ratakanPohon, saringDatar,
} from '../src/utils/kategoriIzin.js';

// Pohon kecil yang meniru katalog: satu topik bercabang dua tingkat, satu topik
// datar, dan satu kategori kolom.
const POHON = [
  {
    id: 1,
    nama: 'Keuangan & Akuntansi',
    kode: 'finance',
    children: [
      { id: 2, nama: 'Aset Tetap', kode: 'finance/aset', children: [
        { id: 3, nama: 'Kendaraan', kode: 'finance/aset/kendaraan', children: [] },
      ] },
      { id: 4, nama: 'Kas & Kasir', kode: 'finance/kas', children: [] },
    ],
  },
  { id: 5, nama: 'Pelanggan & Vendor', kode: 'ref', children: [] },
  { id: 6, nama: 'Kolom Pajak', kode: 'kol/pajak', children: [] },
];

const DATAR = ratakanPohon(POHON);
const id = (baris) => baris.map((node) => node.id);

test('lapisan kategori: kolom dikenali dari kode maupun properti lapisan', () => {
  assert.equal(lapisanKategori({ kode: 'kol/pajak' }), 'kolom');
  assert.equal(lapisanKategori({ kode: 'kol' }), 'kolom');
  assert.equal(lapisanKategori({ kode: 'kolektif' }), 'topik', 'awalan kol tanpa pemisah bukan kolom');
  assert.equal(lapisanKategori({ kode: 'finance/kas' }), 'topik');
  assert.equal(lapisanKategori({ kode: 'apa', lapisan: 'kolom' }), 'kolom', 'properti lapisan menang');
});

test('angka efektif dipisah per lapisan, bukan satu total', () => {
  const efektif = new Set([1, 2, 3, 6]);
  assert.deepEqual(hitungEfektifPerLapisan(DATAR, efektif), { topik: 3, kolom: 1 });
  assert.deepEqual(hitungEfektifPerLapisan(DATAR, new Set([5])), { topik: 1, kolom: 0 });
  assert.deepEqual(hitungEfektifPerLapisan(DATAR, new Set()), { topik: 0, kolom: 0 });
});

test('tanpa saringan, lipatan tetap dihormati', () => {
  assert.deepEqual(id(saringDatar(DATAR, { tertutup: new Set() })), [1, 2, 3, 4, 5, 6]);
  assert.deepEqual(id(saringDatar(DATAR, { tertutup: new Set([1]) })), [1, 5, 6]);
  assert.deepEqual(id(saringDatar(DATAR, { tertutup: new Set([1, 2]) })), [1, 5, 6]);
});

test('mencari mengabaikan lipatan dan menyertakan leluhur baris yang cocok', () => {
  const hasil = saringDatar(DATAR, { kata: 'kendaraan', tertutup: new Set([1, 2]) });
  assert.deepEqual(id(hasil), [1, 2, 3], 'leluhur ikut supaya hierarki tidak hilang');
  const kas = saringDatar(DATAR, { kata: 'kas & kasir', tertutup: new Set([1]) });
  assert.deepEqual(id(kas), [1, 4]);
});

test('pencarian tidak menemukan apa pun mengembalikan daftar kosong', () => {
  assert.deepEqual(saringDatar(DATAR, { kata: 'tidak-ada-kategori-ini' }), []);
});

test('mencari lewat kode juga, tanpa peduli huruf besar-kecil', () => {
  assert.deepEqual(id(saringDatar(DATAR, { kata: 'FINANCE/ASET' })), [1, 2, 3]);
  assert.deepEqual(id(saringDatar(DATAR, { kata: 'kol/' })), [6]);
});

test('"hanya yang diberikan" tampil datar: induk yang tidak diberikan tidak menyembunyikan anak', () => {
  const hasil = saringDatar(DATAR, {
    hanyaDiberikan: true, diberikan: new Set([3]), tertutup: new Set([1, 2]),
  });
  assert.deepEqual(id(hasil), [3], 'baris 3 diberikan, jadi harus terlihat walau induknya tertutup');
});

test('"hanya yang diberikan" bisa digabung dengan pencarian', () => {
  const diberikan = new Set([1, 2, 3, 5]);
  assert.deepEqual(id(saringDatar(DATAR, { hanyaDiberikan: true, diberikan, kata: 'aset' })), [2, 3], 'kode turunan juga memuat "aset"');
  assert.deepEqual(id(saringDatar(DATAR, { hanyaDiberikan: true, diberikan, kata: 'finance/as' })), [2, 3]);
  assert.deepEqual(id(saringDatar(DATAR, { hanyaDiberikan: true, diberikan, kata: 'finance' })), [1, 2, 3]);
});