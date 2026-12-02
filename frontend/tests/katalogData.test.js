import test from 'node:test';
import assert from 'node:assert/strict';

import {
  formDariDataset, formDariMetrik, formDatasetKosong, formMetrikKosong, nilaiDariTeks,
  payloadDataset, payloadMetrik, pesanGalatApi, teksDariNilai,
} from '../src/utils/katalogData.js';

test('nilai filter: angka, boolean, dan teks berkutip tetap teks', () => {
  assert.equal(nilaiDariTeks('12'), 12);
  assert.equal(nilaiDariTeks('true'), true);
  assert.equal(nilaiDariTeks("'01'"), '01');
  assert.equal(nilaiDariTeks('ABC'), 'ABC');
  assert.equal(nilaiDariTeks('  '), null);
  // Bolak-balik: teks yang terlihat seperti angka diberi kutip agar tidak berubah tipe.
  assert.equal(nilaiDariTeks(teksDariNilai('01')), '01');
  assert.equal(teksDariNilai(['S1', 2]), 'S1, 2');
});

test('payload dataset baru: filter daftar dipisah koma dan kolom tanggal kosong jadi null', () => {
  const form = {
    ...formDatasetKosong(), kode: 'penjualan_unit', nama: ' Penjualan ', grain: 'satu unit',
    sumber_sql_from: 'untt_penjualan p',
    filter: [
      { kolom: 'batal', operator: 'bukan_benar', nilai: 'abaikan' },
      { kolom: 'kode_salesman', operator: 'in', nilai: "S1, '02', 3" },
    ],
    dimensi: [{ kolom: 'kode_salesman', label: 'Salesman' }, { kolom: ' ', label: '' }],
  };
  const { payload, galat } = payloadDataset(form);
  assert.deepEqual(galat, []);
  assert.equal(payload.kode, 'penjualan_unit');
  assert.equal(payload.nama, 'Penjualan');
  assert.equal(payload.kolom_tanggal, null);
  assert.deepEqual(payload.filter_wajib, [
    { kolom: 'batal', operator: 'bukan_benar', nilai: null },
    { kolom: 'kode_salesman', operator: 'in', nilai: ['S1', '02', 3] },
  ]);
  assert.deepEqual(payload.dimensi, [{ kolom: 'kode_salesman', label: 'Salesman' }]);
});

test('payload dataset ubah: kode tidak dikirim dan kolom tanggal kosong dihapus eksplisit', () => {
  const form = formDariDataset({
    kode: 'x_ds', nama: 'X', grain: 'g', sumber_sql_from: 't', kolom_tanggal: 'tanggal',
    filter_wajib: [{ kolom: 'kode', operator: '=', nilai: '01' }], dimensi: [],
  });
  assert.equal(form.filter[0].nilai, "'01'");
  const { payload } = payloadDataset({ ...form, kolom_tanggal: '' }, { ubah: true });
  assert.equal('kode' in payload, false);
  assert.equal(payload.hapus_kolom_tanggal, true);
  assert.deepEqual(payload.filter_wajib, [{ kolom: 'kode', operator: '=', nilai: '01' }]);
});

test('payload dataset menolak isian wajib yang kosong', () => {
  const { galat } = payloadDataset({
    ...formDatasetKosong(), kode: 'Bad-Kode',
    filter: [{ kolom: 'a', operator: '=', nilai: '' }, { kolom: 'b', operator: 'not_in', nilai: ' , ' }],
  });
  assert.equal(galat.length, 6);
});

test('payload metrik: aditif wajib dipilih, sinonim dinormalisasi', () => {
  const kosong = payloadMetrik({ ...formMetrikKosong(), kode: 'omzet', nama: 'Omzet', ekspresi: 'SUM(x)' });
  assert.ok(kosong.galat.some((g) => g.includes('aditif')));
  assert.ok(kosong.galat.some((g) => g.includes('satuan')));
  const { payload, galat } = payloadMetrik({
    ...formMetrikKosong(), kode: 'omzet', nama: 'Omzet', ekspresi: 'SUM(x)', aditif: 'tidak',
    satuan: 'rupiah', sinonim: 'Omzet, omzet , penjualan',
  });
  assert.deepEqual(galat, []);
  assert.equal(payload.aditif, false);
  assert.deepEqual(payload.sinonim, ['omzet', 'penjualan']);
  const ubah = payloadMetrik(formDariMetrik({ ...payload, kode: 'omzet' }), { ubah: true });
  assert.equal('kode' in ubah.payload, false);
  assert.equal(ubah.payload.aditif, false);
});

test('pesan galat API: detail teks atau daftar validasi', () => {
  assert.equal(pesanGalatApi({ response: { data: { detail: 'kolom hantu' } } }, 'x'), 'kolom hantu');
  assert.equal(
    pesanGalatApi({ response: { data: { detail: [{ loc: ['body', 'satuan'], msg: 'salah' }] } } }, 'x'),
    'satuan: salah',
  );
  assert.equal(pesanGalatApi(new Error('jaringan'), 'bawaan'), 'bawaan');
});
