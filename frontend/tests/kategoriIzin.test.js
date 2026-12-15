import test from 'node:test';
import assert from 'node:assert/strict';

import {
  bedaSet, diffKategori, efektifDenganTolak, gabungScope, idSubtree,
  idUntukSimpan, kategoriEfektif, petaTurunan, pilihanDariGrant, ratakanPohon, samaSet, saringPohon,
  usulkanKode,
} from '../src/utils/kategoriIzin.js';

const POHON = [
  {
    id: 1, nama: 'Keuangan & Akuntansi', kode: 'finance',
    children: [
      { id: 2, nama: 'Jurnal & Transaksi', kode: 'finance/jurnal', children: [] },
      { id: 3, nama: 'Kas & Kasir', kode: 'finance/kas', children: [] },
    ],
  },
  {
    id: 4, nama: 'Kolom Sensitif', kode: 'kol',
    children: [{ id: 5, nama: 'Rekening Bank', kode: 'kol/bank', children: [] }],
  },
];

test('ratakanPohon menomori kedalaman', () => {
  const datar = ratakanPohon(POHON);
  assert.equal(datar.length, 5);
  assert.equal(datar.find((n) => n.id === 2).depth, 1);
});

test('samaSet membandingkan isi, bukan urutan', () => {
  assert.equal(samaSet(new Set([2, 3]), new Set([3, 2])), true);
  assert.equal(samaSet(new Set([2]), new Set([2, 3])), false);
});

test('bedaSet memisahkan tambah dan kurang', () => {
  const hasil = bedaSet(new Set([1, 2, 6]), new Set([1, 3]));
  assert.deepEqual(hasil.tambah, [2, 6]);
  assert.deepEqual(hasil.kurang, [3]);
});

test('saringPohon mempertahankan induk walau hanya anak yang cocok', () => {
  const hasil = saringPohon(POHON, 'jurnal');
  assert.equal(hasil.length, 1);
  assert.equal(hasil[0].id, 1);
  assert.deepEqual(hasil[0].children.map((n) => n.id), [2]);
});

test('saringPohon mengembalikan anak lengkap bila induk cocok', () => {
  const hasil = saringPohon(POHON, 'keuangan');
  assert.equal(hasil.length, 1);
  assert.equal(hasil[0].children.length, 2);
});

test('saringPohon tanpa kata kunci mengembalikan pohon asli', () => {
  assert.equal(saringPohon(POHON, '').length, 2);
});

test('kategoriEfektif ikut menurunkan anak dari induk yang dicentang', () => {
  const hasil = kategoriEfektif(POHON, new Set([1]));
  assert.deepEqual([...hasil].sort(), [1, 2, 3]);
});

test('kategoriEfektif hanya anak yang dicentang bila induk tidak dipilih', () => {
  const hasil = kategoriEfektif(POHON, new Set([3]));
  assert.deepEqual([...hasil], [3]);
});

test('gabungScope menambahkan hak cabang di atas semua cabang', () => {
  assert.deepEqual([...gabungScope(new Set([1]), new Set([4]))].sort(), [1, 4]);
});

test('diffKategori memakai nama kategori, bukan id mentah', () => {
  const hasil = diffKategori(POHON, new Set([2]), new Set([3, 5]));
  assert.deepEqual(hasil.tambah.map((n) => n.nama), ['Kas & Kasir', 'Rekening Bank']);
  assert.deepEqual(hasil.kurang.map((n) => n.nama), ['Jurnal & Transaksi']);
});

test('usulkanKode menghasilkan jalur kustom yang stabil', () => {
  assert.equal(usulkanKode('Keuangan Baru!'), 'kustom/keuangan-baru');
  assert.equal(usulkanKode('   '), 'kustom/kategori-baru');
});

test('idSubtree mengumpulkan diri sendiri dan seluruh turunan', () => {
  assert.deepEqual(idSubtree(POHON[0]).sort(), [1, 2, 3]);
  assert.deepEqual(idSubtree(POHON[0].children[0]), [2]);
});

test('idUntukSimpan mengirim induk bila seluruh subtree dicentang', () => {
  const dipilih = kategoriEfektif(POHON, new Set([1]));
  assert.deepEqual(idUntukSimpan(POHON, dipilih), [1]);
});

test('idUntukSimpan tidak mengirim induk yang hanya sebagian dicentang', () => {
  // Induk dicentang lalu "Jurnal" dilepas: induk jadi sebagian.
  const dipilih = new Set([1, 3]);
  assert.deepEqual(idUntukSimpan(POHON, dipilih), [3]);
});

test('idUntukSimpan mengirim anak-anak terpisah saat induk tidak dipilih', () => {
  const dipilih = new Set([2, 3]);
  assert.deepEqual(idUntukSimpan(POHON, dipilih), [2, 3]);
});

test('efektifDenganTolak menutup subtree yang dicabut di cabang', () => {
  // Perusahaan memberi finance (1) dan kol (4); cabang mencabut finance/jurnal.
  const izin = kategoriEfektif(POHON, new Set([1, 4]));
  const efektif = efektifDenganTolak(POHON, izin, new Set([2]));
  assert.ok(efektif.has(1) && efektif.has(3));
  assert.ok(!efektif.has(2));
  assert.ok(efektif.has(5));
});

test('efektifDenganTolak: mencabut induk menutup seluruh turunannya', () => {
  const izin = kategoriEfektif(POHON, new Set([1, 4]));
  const efektif = efektifDenganTolak(POHON, izin, new Set([1]));
  assert.ok(!efektif.has(1) && !efektif.has(2) && !efektif.has(3));
  assert.ok(efektif.has(4) && efektif.has(5));
});

test('efektifDenganTolak tanpa pencabutan sama dengan izin biasa', () => {
  const izin = kategoriEfektif(POHON, new Set([1]));
  assert.deepEqual([...efektifDenganTolak(POHON, izin, new Set())].sort(), [...izin].sort());
});

test('petaTurunan: tiap id memetakan diri sendiri dan seluruh turunannya', () => {
  const peta = petaTurunan(POHON);
  const induk = POHON[0];
  assert.deepEqual(peta.get(induk.id)[0], induk.id);
  assert.equal(peta.get(induk.id).length, 1 + ratakanPohon(induk.children || []).length);
  for (const anak of induk.children || []) assert.ok(peta.get(induk.id).includes(anak.id));
});

test('pilihanDariGrant: izin dikembangkan ke turunan dan induk yang belum penuh dilipat', () => {
  const induk = POHON.find((n) => (n.children || []).length);
  const anak = induk.children[0];
  const hasil = pilihanDariGrant(POHON, { semua_cabang: { izin: [anak.id] } }, '');
  assert.ok(hasil.izin.has(anak.id));
  assert.ok(!hasil.izin.has(induk.id));
  assert.ok(hasil.lipat.has(induk.id), 'induk belum penuh, mulai tertutup');
  assert.equal(hasil.tolak.size, 0);
});

test('pilihanDariGrant: induk yang dicentang penuh tidak dilipat dan bentuk lama array dikenali', () => {
  const induk = POHON.find((n) => (n.children || []).length);
  const penuh = pilihanDariGrant(POHON, { semua_cabang: [induk.id] }, '');
  assert.ok(!penuh.lipat.has(induk.id));
  assert.ok(induk.children.every((a) => penuh.izin.has(a.id)));
});

test('pilihanDariGrant: tolak hanya dibaca untuk cabang tertentu', () => {
  const induk = POHON.find((n) => (n.children || []).length);
  const anak = induk.children[0];
  const grant = { semua_cabang: { izin: [induk.id] }, per_cabang: { B1: { izin: [], tolak: [anak.id] } } };
  assert.equal(pilihanDariGrant(POHON, grant, '').tolak.size, 0);
  assert.ok(pilihanDariGrant(POHON, grant, 'B1').tolak.has(anak.id));
});
