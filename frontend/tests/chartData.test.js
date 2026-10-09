import test from 'node:test';
import assert from 'node:assert/strict';
import { deteksiKecocokanGrafik } from '../src/utils/chartData.js';

test('typed money aliases and quantities use separate axes without changing numbers', () => {
  const chart=deteksiKecocokanGrafik(['bulan','x','y'],[[1,104,26636947500],[2,95,24437682300]],{
    x:{kind:'quantity'},y:{kind:'money'},
  });
  assert.equal(chart.mixedUnits,true);
  assert.deepEqual(chart.moneyCols,['y']);
  assert.equal(chart.chartData[0].x,104);
  assert.equal(chart.chartData[0].y,26636947500);
});

test('grafik memakai nama bulan, urutan SQL, dan angka metrik asli', () => {
  const rows = [[1, 100], [2, 47], [12, 160]];
  const chart = deteksiKecocokanGrafik(['month', 'unit_terjual'], rows);
  assert.equal(chart.title, 'Dinamika Tren Berdasarkan Bulan');
  assert.deepEqual(chart.chartData, [
    { month:'Januari', unit_terjual:100 },
    { month:'Februari', unit_terjual:47 },
    { month:'Desember', unit_terjual:160 },
  ]);
  assert.deepEqual(rows, [[1,100], [2,47], [12,160]]);
});
test('grafik lintas tahun memilih bulan dan tidak menjadikan tahun metrik', () => {
  const chart = deteksiKecocokanGrafik(['year', 'month', 'unit_terjual'], [[2023,1,68],[2024,1,100]]);
  assert.equal(chart.categoryCol, 'month');
  assert.deepEqual(chart.valueCols, ['unit_terjual']);
  assert.deepEqual(chart.chartData.map(row => row.month), ['Januari 2023','Januari 2024']);
});
test('grafik tanggal-bulan dan baris object memakai nama kolom, bukan urutan object', () => {
  const chart = deteksiKecocokanGrafik(['month', 'unit_terjual'], [
    { unit_terjual:2, month:'2014-10-01T00:00:00' },
    { unit_terjual:3, month:'2015-10-01T00:00:00' },
  ]);
  assert.deepEqual(chart.chartData, [{ month:'Oktober 2014', unit_terjual:2 }, { month:'Oktober 2015', unit_terjual:3 }]);
});
test('dimensi tahun dan bulan tanpa metrik tidak membuat grafik', () => {
  assert.equal(deteksiKecocokanGrafik(['year','month'], [[2024,1],[2024,2]]).cocok, false);
});
