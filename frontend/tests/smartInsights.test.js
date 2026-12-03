/**
 * Regresi MEDIUM-3 (badge periode jujur) — Smart Insights Zero-Token.
 *
 * Dijalankan dengan test runner bawaan Node (tanpa dependency baru):
 *   cd frontend && npm test        # = node --test tests/
 *
 * Catatan: label kartu ("Dinamika Tren"/"Baru"/"Status Performa") hidup di
 * User/jawaban/KpiMetricBanner.jsx (JSX) sehingga tidak diuji di sini — yang diuji
 * adalah kontrak data `hitungSmartInsights` yang menggerakkannya.
 */
import test from 'node:test';
import assert from 'node:assert/strict';

import { hitungSmartInsights, isKolomUang, isPerbandinganTahunan, parseAngkaLokal } from '../src/utils/smartInsights.js';

test('metadata SQL memilih total pembelian walaupun alias tidak menyebut harga', () => {
  const result = hitungSmartInsights(['bulan', 'dpp', 'nilai_termasuk_pajak'],
    [[1, 100, 111], [2, 200, 222]], {
      dpp: { kind: 'money', label: 'DPP Pembelian', money_priority: 30 },
      nilai_termasuk_pajak: { kind: 'money', label: 'Nilai Pembelian Termasuk Pajak', money_priority: 100 },
    });
  assert.equal(result.metricName, 'Nilai Pembelian Termasuk Pajak');
  assert.match(result.totalFormatted, /333/);
});

test('NULL tidak menjadi transaksi nol atau menurunkan rata-rata KPI', () => {
  const hasil=hitungSmartInsights(['model','total_omzet'],[['A',100],['B',null],['C',0]]);
  assert.equal(hasil.jumlahData,2);
  assert.equal(hasil.missingCount,1);
  assert.equal(hasil.rataRataFormatted,'Rp 50');
  assert.equal(hasil.isTimeSeries,false);
  assert.equal(hasil.categoryLabel,'model');
  assert.equal(hitungSmartInsights(['model','total_omzet'],[['A',null]]).hasInsights,false);
});

test('KPI bulan angka maupun timestamp menggunakan nama bulan dan tahun yang tepat', () => {
  assert.equal(hitungSmartInsights(['month','unit_terjual'], [[1,5],[2,10]]).tertinggi.label, 'Februari');
  assert.equal(hitungSmartInsights(['year','month','unit_terjual'], [[2023,1,5],[2024,1,10]]).tertinggi.label, 'Januari 2024');
  assert.equal(hitungSmartInsights(['month','total_omzet'], [['2016-08-01T00:00:00',100],['2017-08-01T00:00:00',50]]).tertinggi.label, 'Agustus 2016');
});

test('label angka yang mengandung spasi tetap membedakan unit dan Rupiah', () => {
  assert.equal(isKolomUang('unit terjual'), false);
  assert.equal(isKolomUang('unit_terjual'), false);
  assert.equal(isKolomUang('total omzet'), true);
  assert.equal(parseAngkaLokal('1.032'), 1032);
  assert.equal(parseAngkaLokal('1.032.500,75'), 1032500.75);
  assert.equal(parseAngkaLokal('7,8'), 7.8);
});

test('perbandingan dua tahun tidak menampilkan KPI total gabungan lintas tahun', () => {
  assert.equal(isPerbandinganTahunan(
    'bandingkan penjualan 2023 vs 2024',
    ['tahun', 'unit_terjual', 'total_omzet'],
    [[2023, 1032, 205884000000], [2024, 952, 189924000000]],
  ), true);

  assert.equal(isPerbandinganTahunan(
    'bandingkan tren per bulan 2023 vs 2024',
    ['bulan', 'unit_2023', 'unit_2024'],
    [[1, 68, 100], [2, 56, 47]],
  ), true);

  assert.equal(isPerbandinganTahunan(
    'tren penjualan 2024',
    ['bulan', 'unit_terjual'],
    [[1, 68], [2, 56]],
  ), false);
});

test('SUB-1: nilai metrik identik/0 tidak diklaim sebagai puncak', () => {
  const hasil = hitungSmartInsights(
    ['tahun', 'jumlah_wo', 'total_biaya_servis'],
    [[2024, 14812, 0], [2025, 13313, 0]],
  );

  assert.equal(hasil.hasInsights, true);
  // Tidak boleh mengklaim { label: "Tahun 2024", nilai: "Rp 0" } saat dua tahun 0.
  assert.equal(hasil.tertinggi, null);
  assert.equal(hasil.terendah, null);
  assert.equal(hasil.semuaNilaiSama, true);
  assert.equal(hasil.semuaNilaiNol, true);
  // metricName tidak boleh menyiratkan periode.
  assert.doesNotMatch(hasil.metricName, /tahun|20\d\d/i);
});

test('SUB-1: nilai identik non-nol juga bukan puncak', () => {
  const hasil = hitungSmartInsights(['tahun', 'jumlah_wo'], [[2024, 25], [2025, 25]]);
  assert.equal(hasil.semuaNilaiSama, true);
  assert.equal(hasil.semuaNilaiNol, false);
  assert.equal(hasil.tertinggi, null);
});

test('SUB-1: nilai berbeda tetap melaporkan puncak nyata', () => {
  const hasil = hitungSmartInsights(['tahun', 'jumlah_wo'], [[2024, 10], [2025, 30]]);
  assert.equal(hasil.semuaNilaiSama, false);
  assert.deepEqual(hasil.tertinggi, { label: 'Tahun 2025', nilaiFormatted: '30' });
});

test('SUB-3: Δ% saat nilai awal 0 tidak crash dan ditandai tren-dari-nol', () => {
  const hasil = hitungSmartInsights(['tahun', 'jumlah_wo'], [[2024, 0], [2025, 10]]);
  assert.equal(hasil.deltaPersen, null); // Δ% tak berhingga -> tidak dipaksakan
  assert.equal(hasil.trenDariNol, true); // kartu memakai ini -> "Dinamika Tren"/"Baru"
  assert.equal(hasil.arahTren, 'naik');
});

test('SUB-3: 0 -> 0 bukan tren (tetap netral, tanpa crash)', () => {
  const hasil = hitungSmartInsights(['tahun', 'jumlah_wo'], [[2024, 0], [2025, 0]]);
  assert.equal(hasil.trenDariNol, false);
  assert.equal(hasil.deltaPersen, null);
});

test('servis agregat memilih grand total, bukan hanya komponen jasa', () => {
  const hasil = hitungSmartInsights(
    ['jumlah_pkb_wo', 'total_pendapatan_jasa', 'total_sparepart', 'total_bahan', 'grand_total_servis'],
    [[12398, 2572447584, 43106793000, 64031641000, 109710881584]],
  );
  assert.equal(hasil.metricName, 'grand total servis');
  assert.equal(hasil.totalFormatted, 'Rp 109,71 Miliar');
});

test('statistik tahun hasil tidak menjadi kategori KPI menggantikan model', () => {
  const cols=['model','tahun_awal_tercatat','tahun_akhir_tercatat','jumlah_tahun_tercatat','jumlah_unit','total_penjualan'];
  const metadata={model:{kind:'dimension'},tahun_awal_tercatat:{kind:'annotation'},tahun_akhir_tercatat:{kind:'annotation'},jumlah_tahun_tercatat:{kind:'annotation'},jumlah_unit:{kind:'quantity',aggregation:'count',additive:true},total_penjualan:{kind:'money',aggregation:'sum',additive:true,label:'Omzet Penjualan'}};
  const result=hitungSmartInsights(cols,[['A',2024,2025,2,10,100],['B',2024,2024,1,2,20]],metadata);
  assert.equal(result.categoryLabel,'model');
  assert.equal(result.isTimeSeries,false);
  assert.equal(result.tertinggi.label,'A');
  assert.equal(result.groupLabel,'kelompok hasil');
  assert.equal(result.totalFormatted,'Rp 120');
});


test('AVG menampilkan nilai/rentang kelompok, tidak menjumlahkan atau merata-ratakan AVG', () => {
  const cols=['model','total','mean'];
  const meta={model:{kind:'dimension'},total:{kind:'money',aggregation:'sum',additive:true},mean:{kind:'money',aggregation:'avg',additive:false,primary:true,label:'Rata-rata Nilai Penjualan'}};
  const uniform=hitungSmartInsights(cols,[['A',1000,100],['B',2000,100]],meta);
  assert.equal(uniform.totalFormatted,null);
  assert.equal(uniform.rataRataFormatted,null);
  assert.equal(uniform.valueRangeFormatted,'Rp 100');
  const variable=hitungSmartInsights(cols,[['A',1000,100],['B',2000,200]],meta);
  assert.equal(variable.valueRangeFormatted,'Rp 100 – Rp 200');
  assert.equal(variable.nonAdditive,true);
  const unavailable=hitungSmartInsights(cols,[['A',1000,null]],meta);
  assert.equal(unavailable.hasInsights,false);
});
