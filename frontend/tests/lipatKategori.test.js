// Melipat induk harus benar-benar menyembunyikan turunannya.
//
// Gejala yang dilaporkan pemilik: chevron berubah arah, tetapi tidak ada satu
// baris pun yang hilang, dan panel tetap setinggi ribuan piksel. Sebabnya
// `ratakanPohon` menghasilkan daftar datar dan seluruhnya dirender apa adanya.

import test from 'node:test';
import assert from 'node:assert/strict';

import { punyaIndukTertutup, ratakanPohon } from '../src/utils/kategoriIzin.js';

const POHON = [
  {
    id: 1, nama: 'Keuangan', kode: 'finance', children: [
      { id: 2, nama: 'Aset', kode: 'finance/aset', children: [] },
      {
        id: 3, nama: 'Jurnal', kode: 'finance/jurnal', children: [
          { id: 4, nama: 'Umum', kode: 'finance/jurnal/umum', children: [] },
        ],
      },
    ],
  },
  { id: 9, nama: 'Servis', kode: 'servis', children: [] },
];

const datar = ratakanPohon(POHON);

function nama(nodes) {
  return nodes.map((n) => n.nama);
}

test('tanpa lipatan, semua baris tampil', () => {
  const tampil = datar.filter((n) => !punyaIndukTertutup(n, datar, new Set()));
  assert.deepEqual(nama(tampil), ['Keuangan', 'Aset', 'Jurnal', 'Umum', 'Servis']);
});

test('melipat induk menyembunyikan SELURUH turunannya, bukan hanya anak langsung', () => {
  const tampil = datar.filter((n) => !punyaIndukTertutup(n, datar, new Set([1])));
  assert.deepEqual(nama(tampil), ['Keuangan', 'Servis']);
});

test('melipat induk di tengah hanya menyembunyikan cabangnya sendiri', () => {
  const tampil = datar.filter((n) => !punyaIndukTertutup(n, datar, new Set([3])));
  assert.deepEqual(nama(tampil), ['Keuangan', 'Aset', 'Jurnal', 'Servis']);
});

test('induk yang tertutup tetap terlihat, beserta ringkasannya', () => {
  const tertutup = new Set([1, 3]);
  const tampil = datar.filter((n) => !punyaIndukTertutup(n, datar, tertutup));
  assert.deepEqual(nama(tampil), ['Keuangan', 'Servis']);
  // Baris induk sendiri tidak dianggap tersembunyi oleh lipatannya.
  assert.equal(punyaIndukTertutup(datar[0], datar, tertutup), false);
});

test('lipatan pada cabang lain tidak memengaruhi baris ini', () => {
  const tertutup = new Set([3]);
  const keuangan = datar.find((n) => n.kode === 'finance');
  assert.equal(punyaIndukTertutup(keuangan, datar, tertutup), false);
});
