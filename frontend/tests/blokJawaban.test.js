import test from 'node:test';
import assert from 'node:assert/strict';

import { barisDisorot, blokDariJawaban, blokTunggal, punyaBlok, ringkasanBermakna, teksJawaban } from '../src/utils/blokJawaban.js';
import {
  angkaID, dataPerbandingan, kolomKonstan, kunciBlok, labelKunci, layakGrafik, nilaiBerjenis, persenTeks,
  selisihTeks, uangSingkat, ukuranAwal, ukuranBlok, ukuranPerbandingan,
} from '../src/utils/formatBlok.js';

const hasil = {
  id: 'b1', type: 'result', title: 'Penjualan 2023', columns: ['bulan', 'unit_terjual', 'omzet'],
  rows: [[1, 68, 13566000000], [2, 56, 11172000000]],
  column_metadata: {
    bulan: { kind: 'quantity' }, // metadata keliru: kolom waktu tidak boleh jadi metrik
    unit_terjual: { kind: 'quantity', label: 'Unit terjual' },
    omzet: { kind: 'money', label: 'Omzet', primary: true },
  },
};
const banding = {
  id: 'b3', type: 'comparison', title: 'Perbandingan 2023 dan 2024', sides: ['2023', '2024'], keys: ['bulan'], measures: ['unit_terjual'],
  columns: ['bulan', 'unit_terjual_2023', 'unit_terjual_2024', 'selisih_unit_terjual', 'persen_unit_terjual'],
  rows: [[1, 68, 100, 32, 47.1], [2, 56, null, null, null]],
  column_metadata: { unit_terjual_2023: { kind: 'quantity', label: 'Unit terjual 2023' } },
};

test('mengenali respons beberapa blok yang utuh saja', () => {
  const jawaban = { is_multi_block: true, blocks: [hasil, banding] };
  assert.equal(punyaBlok(jawaban), true);
  assert.equal(punyaBlok({ ...jawaban, is_multi_block: false }), false);
  assert.equal(punyaBlok({ ...jawaban, blocks: [hasil] }), false);
  assert.equal(punyaBlok({ ...jawaban, blocks: [hasil, { id: 'x' }] }), false);
  assert.equal(punyaBlok(null), false);
});

test('format angka dan rupiah singkat mengikuti id-ID', () => {
  assert.equal(angkaID(1032), '1.032');
  assert.equal(angkaID(7.8333, 1), '7,8');
  assert.equal(uangSingkat(205884000000), 'Rp 205,88 Miliar');
  assert.equal(uangSingkat(2500000), 'Rp 2,5 Juta');
  assert.equal(uangSingkat(950), 'Rp 950');
  assert.equal(nilaiBerjenis(13566000000, 'money'), 'Rp 13.566.000.000');
  assert.equal(nilaiBerjenis(null, 'money'), '—');
});

test('persen dan selisih memakai tanda minus yang benar dan kosong tetap kosong', () => {
  assert.equal(persenTeks(47.1), '+47,1%');
  assert.equal(persenTeks(-16.7), '−16,7%');
  assert.equal(persenTeks(null), '—');
  assert.equal(selisihTeks(-9, 'quantity'), '−9');
  assert.equal(selisihTeks(null, 'quantity'), '—');
});

test('label kunci: bulan angka, YYYY-MM, dan nilai lain', () => {
  assert.equal(labelKunci(3, 'bulan'), 'Mar');
  assert.equal(labelKunci('2023-03', 'periode'), 'Mar 2023');
  assert.equal(labelKunci('2023-03-01', 'periode'), 'Mar 2023');
  assert.equal(labelKunci('UF-210', 'nomor'), 'UF-210');
  assert.equal(labelKunci(13, 'bulan'), '13');
});

test('kolom waktu tidak pernah menjadi metrik walau metadata salah', () => {
  const ukuran = ukuranBlok(hasil);
  assert.deepEqual(ukuran.map((u) => u.nama), ['unit_terjual', 'omzet']);
  assert.equal(ukuranAwal(ukuran), 'omzet');
  assert.equal(kunciBlok(hasil).nama, 'bulan');
});

test('grafik hanya untuk ringkasan berukuran tabel kecil', () => {
  const ukuran = ukuranBlok(hasil);
  assert.equal(layakGrafik(hasil, ukuran, kunciBlok(hasil)), true);
  assert.equal(layakGrafik({ ...hasil, rows: [hasil.rows[0]] }, ukuran, kunciBlok(hasil)), false);
  assert.equal(layakGrafik({ ...hasil, rows: Array.from({ length: 60 }, () => hasil.rows[0]) }, ukuran, kunciBlok(hasil)), false);
});

test('data perbandingan memetakan sisi, selisih, dan sisi kosong', () => {
  const data = dataPerbandingan(banding, 'unit_terjual');
  assert.deepEqual(data[0], { k: 'Jan', kiri: 68, kanan: 100, selisih: 32, persen: 47.1 });
  assert.deepEqual(data[1], { k: 'Feb', kiri: 56, kanan: null, selisih: null, persen: null });
  assert.deepEqual(dataPerbandingan(banding, 'tidak_ada'), []);
  assert.equal(ukuranPerbandingan(banding)[0].label, 'Unit terjual');
});

test('ringkasan penanda teknis tidak ditampilkan sebagai narasi', () => {
  assert.equal(ringkasanBermakna('Query sudah lolos verifikasi. Rincian hasil tersedia pada tabel.'), '');
  assert.equal(ringkasanBermakna('Query final lolos verifier dan berhasil dijalankan. Lihat tabel.'), '');
  assert.equal(ringkasanBermakna('Menampilkan pratinjau 500 baris sesuai batas tampilan.'), '');
  assert.equal(ringkasanBermakna('Unit terjual: 1.032 pada 2023.'), 'Unit terjual: 1.032 pada 2023.');
  assert.equal(ringkasanBermakna(null), '');
});

test('jawaban multi-domain lama (tab) ditampilkan sebagai blok, tab gagal dibuang', () => {
  const tab = (id, rows = [[1]]) => ({ id, title: `Tab ${id}`, columns: ['x'], rows, ringkasan: 'r' });
  const jawaban = { is_multi_tab: true, tabs: [tab('a'), { ...tab('b'), error: 'gagal' }, tab('c')] };
  const blok = blokDariJawaban(jawaban);
  assert.deepEqual(blok.map((b) => b.id), ['a', 'c']);
  assert.equal(blok[0].type, 'result');
  assert.equal(blokDariJawaban({ is_multi_tab: true, tabs: [tab('a')] }), null);
  assert.equal(blokDariJawaban({ columns: ['x'], rows: [[1]] }), null);
});

test('kunci grafik memilih kolom yang bervariasi, bukan tahun yang sama di semua baris', () => {
  const blok = {
    columns: ['tahun', 'bulan', 'unit'], rows: [[2023, 1, 5], [2023, 2, 6]],
    column_metadata: { unit: { kind: 'quantity' } },
  };
  assert.equal(kunciBlok(blok).nama, 'bulan');
  assert.deepEqual([...kolomKonstan(blok)], ['tahun']);
  assert.equal(kolomKonstan({ ...blok, rows: [blok.rows[0]] }).size, 0);
});

test('blok temuan dan dugaan sah tanpa kolom; baris bukti disorot per blok hasil', () => {
  const temuan = { id: 'f2', type: 'finding', for: 'b1', items: [{ text: 'x', jenis: 'lonjakan', row: 11 }, { text: 'y', jenis: 'celah', row: null }] };
  const dugaan = { id: 'd1', type: 'hypothesis', items: ['mungkin promo'] };
  const jawaban = { is_multi_block: true, blocks: [hasil, temuan, dugaan] };
  assert.equal(punyaBlok(jawaban), true);
  assert.equal(punyaBlok({ ...jawaban, blocks: [hasil, { id: 'f9', type: 'finding' }] }), false);
  const peta = barisDisorot(jawaban.blocks);
  assert.deepEqual([...peta.b1], [11]);
  assert.equal(peta.b2, undefined);
});

test('pembuka beberapa laporan dipecah menjadi kepala dan butir tanpa mengubah isinya', async () => {
  const { pecahRingkasan } = await import('../src/utils/blokJawaban.js');
  const teks = 'Ringkasan sesuai cakupan laporan: Penjualan (2023): 1.032 unit; rincian 12 bulan • Pembelian (2023): 1.113 transaksi.';
  assert.deepEqual(pecahRingkasan(teks), {
    kepala: 'Ringkasan sesuai cakupan laporan:',
    butir: ['Penjualan (2023): 1.032 unit; rincian 12 bulan', 'Pembelian (2023): 1.113 transaksi.'],
  });
  assert.deepEqual(pecahRingkasan('Menampilkan 2 hasil: A, B.'), { kepala: 'Menampilkan 2 hasil: A, B.', butir: [] });
  assert.deepEqual(pecahRingkasan('A: 1 • B: 2'), { kepala: '', butir: ['A: 1', 'B: 2'] });
});

test('teks jawaban untuk disalin memuat narasi tanpa penanda teknis dan tanpa data tabel', () => {
  assert.equal(teksJawaban(null), '');
  assert.equal(teksJawaban({ ringkasan: 'Total penjualan 2024: 952 unit.' }), 'Total penjualan 2024: 952 unit.');
  assert.equal(teksJawaban({ ringkasan: 'Query final lolos verifikasi.', rows: [[1]] }), '');
  const jawaban = {
    ringkasan: 'Ringkasan: Penjualan 2023: unit 1.032 • Penjualan 2024: unit 952',
    is_multi_block: true,
    blocks: [
      { id: 'a', type: 'result', title: 'Penjualan 2023', ringkasan: 'unit 1.032', columns: ['u'], rows: [[7777]] },
      { id: 'b', type: 'result', title: 'Penjualan 2024', ringkasan: 'Hasil yang dipilih tersedia pada tabel', columns: ['u'], rows: [[8888]] },
      { id: 'c', type: 'finding', items: [{ text: 'temuan', row: 0 }] },
    ],
  };
  const teks = teksJawaban(jawaban);
  assert.equal(teks, 'Ringkasan:\n- Penjualan 2023: unit 1.032\n- Penjualan 2024: unit 952\n\nPenjualan 2023\nunit 1.032\n\nPenjualan 2024');
  assert.doesNotMatch(teks, /tersedia pada tabel|7777|8888|temuan/);
});

test('jawaban satu tabel menjadi satu blok tanpa judul; baris objek dijadikan larik', () => {
  const blok = blokTunggal({ columns: ['dealer', 'unit'], rows: [{ dealer: 'A', unit: 5 }, ['B', 7]], row_count: 2, sql: 'S', query_id: 'q' });
  assert.equal(blok.type, 'result');
  assert.equal(blok.title, '');
  assert.deepEqual(blok.rows, [['A', 5], ['B', 7]]);
  assert.equal(blok.sql, 'S');
  assert.equal(blok.tunggal, true);
  assert.equal(blok.rincian, false);
});

test('blok tunggal membawa tab, total penuh, pemotongan dan tanda rincian transaksi', () => {
  const tab = { id: 'servis', label: 'Servis', title: 'Rincian faktur', columns: ['nomor'], rows: [['F1']], total_full_count: 900, truncated: true, sql: 'T' };
  const blok = blokTunggal({ sql: 'jawaban' }, tab);
  assert.equal(blok.idTab, 'servis');
  assert.equal(blok.namaTab, 'Servis');
  assert.equal(blok.total_full_count, 900);
  assert.equal(blok.truncated, true);
  assert.equal(blok.sql, 'T');
  assert.equal(blok.rincian, true);
});
