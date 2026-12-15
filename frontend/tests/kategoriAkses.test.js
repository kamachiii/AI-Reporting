import test from 'node:test';
import assert from 'node:assert/strict';

import {
  badanKategoriBaru, badanPetakan, csvPratinjau, jumlahHalaman, kelompokkanUrungkan, keadaanAwalDariUrl,
  kunciFilter, kunciObjek, paramKatalog, paramTerpetakan, paramUrl, saringanKategori, semuaBarisDipilih,
  subTabPembuka, totalObjekSumber,
} from '../src/utils/kategoriAkses.js';

test('kunciObjek menyeragamkan huruf nama tabel', () => {
  assert.equal(kunciObjek({ tipe: 'view', tabel: 'Faktur_Servis' }), 'view|faktur_servis');
});

test('keadaanAwalDariUrl dan paramUrl: nilai bawaan tidak ditulis', () => {
  const awal = keadaanAwalDariUrl(new URLSearchParams('sumber=3&sub=terpetakan&hal=200'));
  assert.deepEqual(awal, { sumberId: '3', subTab: 'terpetakan', offset: 200 });
  assert.equal(paramUrl(awal).toString(), 'sumber=3&sub=terpetakan&hal=200');
  assert.deepEqual(keadaanAwalDariUrl(new URLSearchParams('sub=lain&hal=-5')),
    { sumberId: '', subTab: 'katalog', offset: 0 });
  assert.equal(paramUrl({ sumberId: '', subTab: 'katalog', offset: 0 }).toString(), '');
});

test('paramKatalog memangkas cari dan hanya mengirim yang terisi', () => {
  assert.deepEqual(paramKatalog({ offset: 0, hanyaBelum: true, cari: '  ', tipe: '' }),
    { limit: 100, offset: 0, hanya_belum: true });
  assert.deepEqual(paramKatalog({ limit: 1000, offset: 0, hanyaBelum: false, cari: ' kas ', tipe: 'view' }),
    { limit: 1000, offset: 0, hanya_belum: false, cari: 'kas', tipe: 'view' });
  assert.deepEqual(Object.keys(paramKatalog({ offset: 0, hanyaBelum: true, cari: 'a', tipe: 'v' })),
    ['limit', 'offset', 'hanya_belum', 'cari', 'tipe']);
});

test('paramTerpetakan menambah kategori_ids dari saringan', () => {
  assert.deepEqual(paramTerpetakan({ offset: 100, cari: '', kategoriFilter: null }), { limit: 100, offset: 100 });
  assert.deepEqual(
    paramTerpetakan({ offset: 0, cari: 'x', kategoriFilter: { ids: [1, 2, 3] } }),
    { limit: 100, offset: 0, cari: 'x', kategori_ids: '1,2,3' },
  );
});

test('saringanKategori: kategori dan turunannya, dibatasi 500 id', () => {
  const node = { id: 1, nama: 'Keuangan', children: [{ id: 2, children: [{ id: 3 }] }, { id: 4 }] };
  assert.deepEqual(saringanKategori(node), { id: 1, nama: 'Keuangan', ids: [1, 2, 3, 4] });
  const besar = { id: 0, nama: 'Besar', children: Array.from({ length: 600 }, (_, i) => ({ id: i + 1 })) };
  assert.equal(saringanKategori(besar).ids.length, 500);
});

test('kunciFilter berubah bila saringan berubah', () => {
  const dasar = { sumberId: '1', hanyaBelum: true, tipe: '', cariDebounce: '', subTab: 'katalog', kategoriFilter: null };
  assert.equal(kunciFilter(dasar), kunciFilter({ ...dasar }));
  assert.notEqual(kunciFilter(dasar), kunciFilter({ ...dasar, tipe: 'view' }));
  assert.notEqual(kunciFilter(dasar), kunciFilter({ ...dasar, kategoriFilter: { ids: [1] } }));
});

test('jumlahHalaman, semuaBarisDipilih, totalObjekSumber, subTabPembuka', () => {
  assert.equal(jumlahHalaman(0), 1);
  assert.equal(jumlahHalaman(100), 1);
  assert.equal(jumlahHalaman(101), 2);
  assert.equal(jumlahHalaman(undefined), 1);
  const baris = [{ tipe: 'view', tabel: 'A' }, { tipe: 'table', tabel: 'B' }];
  assert.equal(semuaBarisDipilih([], new Map()), false);
  assert.equal(semuaBarisDipilih(baris, new Map([['view|a', 1]])), false);
  assert.equal(semuaBarisDipilih(baris, new Map([['view|a', 1], ['table|b', 1]])), true);
  assert.equal(totalObjekSumber([{ ringkasan: { katalog_tabel: 5 } }, {}, { ringkasan: { katalog_tabel: 7 } }]), 12);
  assert.equal(subTabPembuka({ ringkasan: { belum_dipetakan: 2 } }), 'katalog');
  assert.equal(subTabPembuka({ ringkasan: { belum_dipetakan: 0 } }), 'terpetakan');
  assert.equal(subTabPembuka({}), 'terpetakan');
});

test('badan permintaan: kategori baru dan pemetaan', () => {
  assert.deepEqual(badanKategoriBaru({ nama: ' Kas ', kode: ' ', parent: '' }), { nama: 'Kas', kode: null, parent_id: null });
  assert.deepEqual(badanKategoriBaru({ nama: 'Kas', kode: ' k ', parent: '7' }), { nama: 'Kas', kode: 'k', parent_id: 7 });
  assert.deepEqual(badanPetakan('9', [{ tipe: 'view', tabel: 'A', lain: 1 }]), {
    kategori_id: 9, objek: [{ tipe: 'view', tabel: 'A', kolom: null }], ganti: false,
  });
});

test('kelompokkanUrungkan: per kategori, melewati objek tanpa kategori', () => {
  const peta = kelompokkanUrungkan([
    { kategori_id: 1, tipe: 'view', tabel: 'A', kolom: 'x' },
    { kategori_id: 1, tipe: 'view', tabel: 'B' },
    { kategori_id: 2, tipe: 'table', tabel: 'C' },
    { tipe: 'table', tabel: 'D' },
  ]);
  assert.deepEqual([...peta.keys()], [1, 2]);
  assert.deepEqual(peta.get(1), [
    { tipe: 'view', tabel: 'A', kolom: 'x' },
    { tipe: 'view', tabel: 'B', kolom: null },
  ]);
});

test('csvPratinjau: kepala, baris role, baris cabang, dan kutip digandakan', () => {
  const csv = csvPratinjau({
    items: [{
      role: 'kasir', pengguna: 3, lama_jumlah: 10, kategori_jumlah: 8, ditutup_total: 2, ditutup: ['a', 'b"c'],
      per_cabang: [{ branch_code: 'B1', kategori_jumlah: 5, ditutup_total: 1, ditutup: [] }],
    }],
  }, '');
  const baris = csv.split('\n');
  assert.equal(baris[0], '"role","cabang","pengguna","izin_lama","izin_kategori","ditutup","contoh_ditutup"');
  assert.equal(baris[1], '"kasir","semua","3","10","8","2","a b""c"');
  assert.equal(baris[2], '"kasir","B1","3","10","5","1",""');
  assert.equal(csvPratinjau(null, 'B1'), baris[0]);
});
