import test from 'node:test';
import assert from 'node:assert/strict';
import { deteksiKecocokanGrafik } from '../src/utils/chartData.js';

const columns = ['model', 'tahun', 'januari', 'februari', 'total_tahunan'];
const metadata = { model: { kind: 'dimension', dimension_role: 'entity_name' }, tahun: { kind: 'dimension', period_unit: 'year' },
  januari: { kind: 'quantity', period_pivot: { month: 1, metric_key: 'unit' } },
  februari: { kind: 'quantity', period_pivot: { month: 2, metric_key: 'unit' } }, total_tahunan: { kind: 'quantity' } };

test('wide chart preserves every month/year/entity cell, zero, NULL and source rows', () => {
  const rows = [['HR-V 1.5', 2024, 2, null, 2], ['Brio', 2024, 0, 5, 5], ['HR-V 1.5', 2025, 7, 3, 10]];
  const original = structuredClone(rows);
  const chart = deteksiKecocokanGrafik(columns, rows, metadata);
  assert.equal(chart.widePeriodMatrix, true);
  assert.equal(chart.cocok, true);
  assert.deepEqual(chart.omittedColumns, ['total_tahunan']);
  assert.match(chart.missingNote, /tidak dijumlahkan lagi/);
  const series = chart.series.find(item => item.entityLabel === 'HR-V 1.5');
  const brio = chart.series.find(item => item.entityLabel === 'Brio');
  assert.equal(chart.chartData.find(item => item._periodKey === '2024-01')[series.key], 2);
  assert.equal(chart.chartData.find(item => item._periodKey === '2024-02')[series.key], null);
  assert.equal(chart.chartData.find(item => item._periodKey === '2024-01')[brio.key], 0);
  assert.equal(chart.chartData.find(item => item._periodKey === '2025-02')[series.key], 3);
  assert.deepEqual(rows, original);
});

test('month column names alone do not trigger a wide chart', () => {
  assert.notEqual(deteksiKecocokanGrafik(columns, [['HR-V', 2024, 1, 2, 3]], {}).widePeriodMatrix, true);
});

test('wide chart refuses imprecise numeric conversion', () => {
  const chart = deteksiKecocokanGrafik(columns, [['HR-V', 2024, '9007199254740993', 0, 1]], metadata);
  assert.equal(chart.cocok, false);
});
