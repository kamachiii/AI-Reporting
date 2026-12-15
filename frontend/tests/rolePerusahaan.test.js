import test from 'node:test';
import assert from 'node:assert/strict';

import {
  badanBuatRole, badanSimpanHak, balikId, batasKartuAwal, cakupanDariServer, cariHasil,
  hitungBatasKartu, hitungEfektifCabang, hitungTerpilih, statusSubtree, susunKonfirmasi, ubahIds,
} from '../src/utils/rolePerusahaan.js';
import { idUntukSimpan, kategoriEfektif, ratakanPohon } from '../src/utils/kategoriIzin.js';

const POHON = [
  {
    id: 1, nama: 'Keuangan', kode: 'finance',
    children: [
      { id: 2, nama: 'Kas', kode: 'finance/kas', children: [] },
      { id: 3, nama: 'Jurnal', kode: 'finance/jurnal', children: [] },
    ],
  },
  { id: 4, nama: 'Servis', kode: 'service', children: [{ id: 5, nama: 'Piutang servis', kode: 'service/piutang', children: [] }] },
];

test('cariHasil: kosong tanpa kata kunci, cocok nama atau kode tanpa leluhur', () => {
  const datar = ratakanPohon(POHON);
  assert.deepEqual(cariHasil(datar, ''), []);
  assert.deepEqual(cariHasil(datar, '   '), []);
  assert.deepEqual(cariHasil(datar, 'PIUTANG').map((n) => n.id), [5]);
  assert.deepEqual(cariHasil(datar, 'finance/').map((n) => n.id), [2, 3]);
});

test('statusSubtree dan hitungTerpilih', () => {
  const ids = [1, 2, 3];
  assert.equal(hitungTerpilih(ids, new Set([2, 9])), 1);
  assert.equal(statusSubtree(ids, new Set()), 'kosong');
  assert.equal(statusSubtree(ids, new Set([2])), 'sebagian');
  assert.equal(statusSubtree(ids, new Set([1, 2, 3, 7])), 'penuh');
});

test('ubahIds dan balikId tidak mengubah set asal', () => {
  const asal = new Set([1, 2]);
  assert.deepEqual([...ubahIds(asal, [2, 3], true)].sort(), [1, 2, 3]);
  assert.deepEqual([...ubahIds(asal, [2, 3], false)], [1]);
  assert.deepEqual([...balikId(asal, 2)], [1]);
  assert.deepEqual([...balikId(asal, 9)].sort(), [1, 2, 9]);
  assert.deepEqual([...asal], [1, 2]);
});

test('hitungEfektifCabang: tanpa cabang = hak semua cabang; dengan cabang = tambah hak cabang, kurangi cabut', () => {
  const dipilih = new Set([2]);
  const efektif = kategoriEfektif(POHON, dipilih);
  const grant = { per_cabang: { B1: { izin: [4] } } };
  assert.equal(hitungEfektifCabang({ kategori: POHON, branch: '', ditolak: new Set(), efektif, grant }), efektif);
  const gabung = hitungEfektifCabang({ kategori: POHON, branch: 'B1', ditolak: new Set(), efektif, grant });
  assert.deepEqual([...gabung].sort(), [2, 4, 5]);
  const tolak = hitungEfektifCabang({ kategori: POHON, branch: 'B1', ditolak: new Set([4]), efektif, grant });
  assert.deepEqual([...tolak], [2]);
  const tanpaGrant = hitungEfektifCabang({ kategori: POHON, branch: 'B9', ditolak: new Set(), efektif, grant: null });
  assert.deepEqual([...tanpaGrant], [2]);
});

test('susunKonfirmasi untuk semua cabang: tanpa cabut', () => {
  const awal = new Set([2]);
  const dipilih = new Set([2, 3]);
  const efektif = kategoriEfektif(POHON, dipilih);
  const hasil = susunKonfirmasi({
    kategori: POHON, branch: '', awal, awalTolak: new Set(), ditolak: new Set(),
    simpanIds: idUntukSimpan(POHON, dipilih), efektif, efektifCabang: efektif,
  });
  assert.equal(hasil.scope, 'semua cabang');
  assert.deepEqual(hasil.ids, [2, 3]);
  assert.deepEqual(hasil.tolakIds, []);
  assert.deepEqual(hasil.diff.tambah, [{ id: 3, nama: 'Jurnal' }]);
  assert.deepEqual(hasil.diff.kurang, []);
  assert.deepEqual(hasil.diffTolak, { tambah: [], kurang: [] });
  assert.equal(hasil.efektifAwal, 2);
  assert.equal(hasil.efektifBaru, 2);
});

test('susunKonfirmasi untuk satu cabang: cabut ikut dikirim dan angka efektif dihitung ulang', () => {
  const dipilih = new Set([2]);
  const efektif = kategoriEfektif(POHON, dipilih);
  const ditolak = new Set([4, 5]);
  const hasil = susunKonfirmasi({
    kategori: POHON, branch: 'B1', awal: new Set([2]), awalTolak: new Set(), ditolak,
    simpanIds: idUntukSimpan(POHON, dipilih), efektif, efektifCabang: efektif,
  });
  assert.equal(hasil.scope, 'cabang B1');
  assert.deepEqual(hasil.tolakIds, [4]);
  assert.deepEqual(hasil.diffTolak.tambah, [{ id: 4, nama: 'Servis' }]);
  assert.equal(hasil.efektifAwal, 1);
  assert.equal(hasil.efektifBaru, 1);
});

test('badanSimpanHak: cabang kosong menjadi null', () => {
  const konfirmasi = { ids: [1, 4], tolakIds: [] };
  assert.deepEqual(badanSimpanHak({ company: 'TST', branch: '', konfirmasi }), {
    company_code: 'TST', branch_code: null, izin_ids: [1, 4], tolak_ids: [],
  });
  assert.equal(badanSimpanHak({ company: 'TST', branch: 'B1', konfirmasi }).branch_code, 'B1');
});

test('badanBuatRole memangkas isian', () => {
  assert.deepEqual(badanBuatRole('TST', { role: ' kasir ', label: ' Kasir ', description: ' ' }), {
    company_code: 'TST', role: 'kasir', label: 'Kasir', description: '',
  });
});

test('cakupanDariServer menormalkan mode dan kolom', () => {
  assert.deepEqual(cakupanDariServer({ allowed_branches_mode: 'all', denied_columns: ['a'] }),
    { allowed_branches_mode: 'all', denied_columns: ['a'] });
  assert.deepEqual(cakupanDariServer({ allowed_branches_mode: 'x', denied_columns: 'a' }),
    { allowed_branches_mode: 'own', denied_columns: [] });
  assert.deepEqual(cakupanDariServer(null), { allowed_branches_mode: 'own', denied_columns: [] });
});

test('batasKartuAwal dan hitungBatasKartu', () => {
  assert.equal(batasKartuAwal(900), 480);
  assert.equal(batasKartuAwal(600), 420);
  assert.equal(hitungBatasKartu({ tinggiLayar: 900, atas: 200, tetap: 100 }), 676);
  assert.equal(hitungBatasKartu({ tinggiLayar: 645, atas: 400, tetap: 100 }), 480);
  assert.equal(hitungBatasKartu({ tinggiLayar: 645, atas: 400, tetap: 400 }), 640);
});
