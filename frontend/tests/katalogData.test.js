import test from 'node:test';
import assert from 'node:assert/strict';

import {
  formDariDataset, formDariMetrik, formDatasetKosong, formMetrikKosong, nilaiDariTeks,
  namaButirSalin, payloadDataset, payloadMetrik, pesanGalatApi, ringkasSalin, teksDariNilai,
  angkaDariTeks, barisDampak, payloadPilihan, payloadUjiSilang, pilihanDariUsulan, ringkasBukti, teksPasangan,
  DOMAIN_KESIAPAN, infoStatusKesiapan,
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

test('ringkasan salin katalog: terapkan hanya tanpa butir tidak valid dan dengan butir baru', () => {
  const lap = (siap, sudah_ada, tidak_valid) => ({ ringkasan: { siap, sudah_ada, tidak_valid } });
  assert.equal(ringkasSalin(lap(3, 1, 1)).bolehTerapkan, false);
  assert.match(ringkasSalin(lap(3, 1, 1)).pesan, /1 butir tidak valid/);
  assert.equal(ringkasSalin(lap(0, 4, 0)).bolehTerapkan, false);
  const ok = ringkasSalin(lap(3, 1, 0));
  assert.equal(ok.bolehTerapkan, true);
  assert.match(ok.pesan, /3 butir siap disalin, 1 sudah ada dan dilewati\. Metrik masuk sebagai draf\./);
  assert.equal(ringkasSalin(null).bolehTerapkan, false);
});

test('nama butir salin per jenis', () => {
  assert.equal(namaButirSalin({ jenis: 'deskripsi', tabel: 'UNTT', kolom: 'HJAKHIR' }), 'UNTT.HJAKHIR');
  assert.equal(namaButirSalin({ jenis: 'deskripsi', tabel: 'UNTT', kolom: null }), 'UNTT');
  assert.equal(namaButirSalin({ jenis: 'dataset', kode: 'penjualan' }), 'penjualan');
  assert.equal(namaButirSalin({ jenis: 'metrik', dataset: 'penjualan', kode: 'omzet' }), 'penjualan · omzet');
});

test('pilihan usulan: filter tercentang, NULL perlu dipilih ditandai, payload sesuai operator', () => {
  const p = pilihanDariUsulan({ usulan: {
    tabel: 'UntT_Penjualan', kolom_tanggal: 'Tanggal', kolom_nominal: null, kode: 'penjualan_unit_valid', nama: 'Penjualan',
    filter_wajib: [{ kolom: 'Batal', arti_null: 'perlu_dipilih', sebaran: { true: 1, false: 2, null: 3 } },
      { kolom: 'Retur', arti_null: 'tidak_ada_null' }] } });
  assert.equal(pilihanDariUsulan({ usulan: null }), null);
  assert.equal(p.filter[0].perluPilihNull, true);
  p.filter[0].operator = '=';
  p.filter[1].aktif = false;
  assert.deepEqual(payloadPilihan(p), {
    tabel: 'UntT_Penjualan', kolom_tanggal: 'Tanggal', kolom_nominal: null,
    filter_wajib: [{ kolom: 'Batal', operator: '=', nilai: false }] });
  const k = payloadPilihan({ ...p, kode: ' jual ', nama: '' }, 'penjualan_unit');
  assert.equal(k.domain, 'penjualan_unit');
  assert.equal(k.kode, 'jual');
  assert.equal('nama' in k, false);
});

test('baris dampak: urut tahun menurun, tanpa tanggal di akhir, dibuang dihitung', () => {
  const b = barisDampak({ 2022: { jumlah_semua: 10, jumlah_sah: 8 }, null: { jumlah_semua: 1, jumlah_sah: 1 },
    2023: { jumlah_semua: 5, jumlah_sah: 5, nominal_semua: 9, nominal_sah: 9 } });
  assert.deepEqual(b.map((x) => x.tahun), ['2023', '2022', 'null']);
  assert.equal(b[1].dibuang, 2);
  assert.deepEqual(barisDampak({ status: 'ditolak' }), []);
});

test('angka dari teks: ribuan titik, koma desimal, kosong null', () => {
  assert.equal(angkaDariTeks('141.858.487.432'), 141858487432);
  assert.equal(angkaDariTeks('2.695'), 2695);
  assert.equal(angkaDariTeks('1.234,50'), 1234.5);
  assert.equal(angkaDariTeks('2695'), 2695);
  assert.equal(angkaDariTeks('  '), null);
  assert.ok(Number.isNaN(angkaDariTeks('abc')));
});

test('payload uji silang: wajib sumber dan salah satu angka', () => {
  assert.deepEqual(payloadUjiSilang({ tahun: '2023', jumlah: '', nominal: '', sumber: '' }).galat,
    ['Isi jumlah atau nominal dari laporan resmi.', 'Sumber angka pembanding wajib diisi.']);
  const { payload, galat } = payloadUjiSilang({ tahun: '2023', jumlah: '2.695', nominal: '141.858.487.432',
    sumber: ' Laporan DMS ', penjelasan: ' ' });
  assert.deepEqual(galat, []);
  assert.deepEqual(payload, { tahun: 2023, jumlah_pembanding: 2695, nominal_pembanding: 141858487432,
    sumber_pembanding: 'Laporan DMS', penjelasan: null });
  assert.deepEqual(payloadUjiSilang({ tahun: '2023', jumlah: '2,5', sumber: 'x' }).galat, ['Jumlah harus bilangan bulat.']);
});

test('ringkasan bukti relasi: tidak layak, cakupan rendah, dan layak', () => {
  assert.equal(ringkasBukti(null), null);
  assert.deepEqual(ringkasBukti({ kardinalitas: null, alasan: 'Kunci tujuan tidak unik' }),
    { layak: false, nada: 'error', pesan: 'Kunci tujuan tidak unik' });
  const rendah = ringkasBukti({ kardinalitas: 'n:1', persen_cocok: 21.75 });
  assert.equal(rendah.layak, true);
  assert.equal(rendah.nada, 'warning');
  assert.match(rendah.pesan, /21.75%/);
  assert.equal(ringkasBukti({ kardinalitas: '1:1', persen_cocok: 100 }).nada, 'success');
  assert.equal(teksPasangan([{ asal: 'kode_cabang', tujuan: 'kode' }, { asal: 'a', tujuan: 'b' }]), 'kode_cabang = kode, a = b');
});

test('domain kesiapan: dataset baru tanpa domain tidak mengirim domain, ubah mengirim "" untuk melepas', () => {
  const dasar = { ...formDatasetKosong(), kode: 'ds_x', nama: 'X', grain: 'g', sumber_sql_from: 't' };
  assert.equal('domain' in payloadDataset(dasar).payload, false);
  assert.equal(payloadDataset({ ...dasar, domain: 'servis' }).payload.domain, 'servis');
  const form = formDariDataset({ kode: 'ds_x', nama: 'X', grain: 'g', sumber_sql_from: 't', domain: 'stok' });
  assert.equal(form.domain, 'stok');
  assert.equal(payloadDataset(form, { ubah: true }).payload.domain, 'stok');
  assert.equal(payloadDataset({ ...form, domain: '' }, { ubah: true }).payload.domain, '');
});

test('status kesiapan: empat domain sesuai backend dan status tak dikenal dibaca Belum', () => {
  assert.deepEqual(DOMAIN_KESIAPAN.map((d) => d.nilai), ['penjualan_unit', 'pembelian', 'servis', 'stok']);
  assert.equal(infoStatusKesiapan('siap').nada, 'success');
  assert.equal(infoStatusKesiapan('aneh').label, 'Belum');
});
