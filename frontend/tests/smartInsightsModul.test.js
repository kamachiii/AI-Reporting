/**
 * Modul hasil pemecahan smartInsights.js, diuji langsung (kontrak perilaku tidak berubah dari
 * tests/smartInsights.test.js): heuristik kolom, pemilihan kolom, analisis tren, dan pintu ekspor.
 */
import test from 'node:test';
import assert from 'node:assert/strict';

import * as pintu from '../src/utils/smartInsights.js';
import {
  formatAngkaAtauUang, isIdentifierColumn, isKolomKuantitas, isKolomUang,
} from '../src/utils/smartInsightsKolom.js';
import { penandaPeriode, pilihKategori, pilihMetrik } from '../src/utils/smartInsightsPilih.js';
import { analisisTren, hitungDelta } from '../src/utils/smartInsightsTren.js';

test('pintu smartInsights tetap mengekspor persis lima nama lama', () => {
  assert.deepEqual(Object.keys(pintu).sort(), [
    'buatRekomendasiPertanyaan', 'hitungSmartInsights', 'isKolomUang', 'isPerbandinganTahunan', 'parseAngkaLokal',
  ]);
});

test('kolom uang, kuantitas, dan identifier dibedakan dari namanya', () => {
  assert.equal(isKolomUang('total_omzet'), true);
  assert.equal(isKolomUang('Grand Total Servis'), true);
  assert.equal(isKolomUang('jumlah_unit'), false);
  assert.equal(isKolomUang('jumlah_nominal'), true); // nama uang eksplisit menang atas kata kuantitas
  assert.equal(isKolomUang(''), false);
  assert.equal(isKolomKuantitas('jumlah_unit'), true);
  assert.equal(isKolomKuantitas('total_nominal'), false);
  assert.equal(isKolomKuantitas(null), false);
  assert.equal(isIdentifierColumn('nohp'), true);
  assert.equal(isIdentifierColumn('kode_barang'), true);
  assert.equal(isIdentifierColumn('total_omzet'), false);
});

test('formatAngkaAtauUang: jenis eksplisit mengalahkan tebakan nama kolom', () => {
  assert.equal(formatAngkaAtauUang(null), '0');
  assert.equal(formatAngkaAtauUang(Number.NaN), '0');
  assert.equal(formatAngkaAtauUang(5, 'jumlah_unit'), '5');
  assert.match(formatAngkaAtauUang(2500000, 'x', 'money'), /^Rp/);
  assert.doesNotMatch(formatAngkaAtauUang(2500000, 'x', 'quantity'), /^Rp/);
});

test('penandaPeriode mengenali bulan dan tahun dari nama atau metadata, bukan dari annotation', () => {
  const { monthColumn, yearColumn } = penandaPeriode({
    p: { period_unit: 'month' }, q: { period_unit: 'year' }, bulan: { kind: 'annotation' },
  });
  assert.equal(monthColumn('p'), true);
  assert.equal(yearColumn('q'), true);
  assert.equal(monthColumn('bulan'), false);
  assert.equal(yearColumn('tahun'), true);
  assert.equal(monthColumn('omzet'), false);
});

test('pilihKategori: bulan menang atas kata kunci lain; tanpa kategori mengembalikan -1', () => {
  const periode = penandaPeriode({});
  const a = pilihKategori(['nama', 'bulan', 'omzet'], [['A', 1, 10]], {}, periode);
  assert.deepEqual(a, { categoryColIdx: 1, categoryColName: 'bulan', monthIndex: 1 });
  const b = pilihKategori(['omzet', 'qty'], [[1, 2]], {}, periode);
  assert.equal(b.categoryColIdx, -1);
  assert.equal(b.monthIndex, -1);
  // tanpa kata kunci kategori: kolom non-numerik pertama
  const c = pilihKategori(['x', 'omzet'], [['teks', 5]], {}, periode);
  assert.equal(c.categoryColName, 'x');
});

test('pilihMetrik: kolom primary menang, lalu uang, lalu kuantitas, lalu numerik biasa', () => {
  const rows = [['A', 10, 20, 30]];
  assert.equal(pilihMetrik(['nama', 'jumlah_unit', 'omzet', 'z'], rows, {}, 0).metricColName, 'omzet');
  assert.equal(pilihMetrik(['nama', 'jumlah_unit', 'z', 'y'], rows, {}, 0).metricColName, 'jumlah_unit');
  assert.equal(pilihMetrik(['nama', 'a', 'b', 'c'], rows, {}, 0).metricColName, 'a');
  assert.equal(pilihMetrik(['nama', 'a', 'omzet', 'c'], rows, { c: { primary: true } }, 0).metricColName, 'c');
  assert.deepEqual(pilihMetrik(['nama', 'teks'], [['A', 'x']], {}, 0), { metricColIdx: -1, metricColName: '' });
});

test('analisisTren menjumlah per periode dan menyusun ulang urut waktu', () => {
  const columns = ['bulan', 'omzet'];
  const rows = [[2, 200], [1, 100], [3, 300]];
  const periode = penandaPeriode({});
  const parsedData = rows.map(([, v], i) => ({ label: `Baris ${i + 1}`, value: v }));
  const hasil = analisisTren({
    columns, rows, columnMetadata: {}, resultMetadata: {}, metricColIdx: 1, monthIndex: 0,
    ...periode, parsedData, measureInfo: {}, nonadditive: false,
  });
  assert.equal(hasil.temporalIndex, 0);
  assert.equal(hasil.trendEligible, true);
  assert.deepEqual(hasil.parsedData.map((p) => p.value), [100, 200, 300]);
});

test('analisisTren menandai tren tidak layak bila nilai metrik tidak numerik', () => {
  const columns = ['bulan', 'omzet'];
  const rows = [[1, 100], [2, null]];
  const hasil = analisisTren({
    columns, rows, columnMetadata: {}, resultMetadata: {}, metricColIdx: 1, monthIndex: 0,
    ...penandaPeriode({}), parsedData: [{ label: 'a', value: 100 }], measureInfo: {}, nonadditive: false,
  });
  assert.equal(hasil.trendEligible, false);
});

test('hitungDelta: naik, turun, dari nol, dan syarat tren tidak terpenuhi', () => {
  const dasar = {
    columns: [], rows: [], resultMetadata: {}, metricColIdx: 0, yearColumn: () => false, measureInfo: {},
    nonadditive: false, missingCount: 0, temporalIndex: 0, trendEligible: true, comparableNonadditive: false,
    trendFromLabel: null, trendToLabel: null,
  };
  const titik = (a, b) => [{ label: 'a', value: a }, { label: 'b', value: b }];
  assert.deepEqual(hitungDelta({ ...dasar, parsedData: titik(100, 150) }),
    { deltaPersen: '50', arahTren: 'naik', trenDariNol: false, trendFromLabel: null, trendToLabel: null });
  assert.equal(hitungDelta({ ...dasar, parsedData: titik(100, 75) }).arahTren, 'turun');
  assert.deepEqual(
    (({ deltaPersen, arahTren, trenDariNol }) => ({ deltaPersen, arahTren, trenDariNol }))(
      hitungDelta({ ...dasar, parsedData: titik(0, 10) })),
    { deltaPersen: null, arahTren: 'naik', trenDariNol: true });
  assert.equal(hitungDelta({ ...dasar, parsedData: titik(0, 0) }).trenDariNol, false);
  assert.equal(hitungDelta({ ...dasar, parsedData: titik(100, 150), missingCount: 1 }).deltaPersen, null);
  assert.equal(hitungDelta({ ...dasar, parsedData: titik(100, 150), trendEligible: false }).deltaPersen, null);
  assert.equal(hitungDelta({ ...dasar, parsedData: titik(100, 150), temporalIndex: -1 }).deltaPersen, null);
});
