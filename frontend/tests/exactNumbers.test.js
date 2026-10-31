import test from 'node:test';
import assert from 'node:assert/strict';
import { precisionSensitive, formatExactNumber, compareExactNumbers } from '../src/utils/exactNumbers.js';
import { deteksiKecocokanGrafik } from '../src/utils/chartData.js';
import { hitungSmartInsights } from '../src/utils/smartInsights.js';

test('high precision database text stays exact and sorts by its full value', () => {
  assert.equal(precisionSensitive('9007199254740993'), true);
  assert.equal(precisionSensitive('1234567890123456.78901234'), true);
  assert.equal(precisionSensitive('1000000.25'), false);
  assert.equal(formatExactNumber('1234567890123456.78901234'), '1.234.567.890.123.456,78901234');
  assert.equal(compareExactNumbers('9007199254740993','9007199254740992'), 1);
  assert.equal(compareExactNumbers('-0.001','0'), -1);
  assert.equal(compareExactNumbers('1.0000','1'), 0);
  assert.equal(compareExactNumbers('HR-V 1.5','1'), null);
});

test('charts and KPI never silently replace precise values with rounded numbers', () => {
  const columns=['model','omzet'], rows=[['A','1234567890123456.78901234'],['B','1234567890123456.78901235']];
  assert.equal(deteksiKecocokanGrafik(columns,rows).cocok, false);
  assert.match(deteksiKecocokanGrafik(columns,rows).reason,/presisi/);
  const insights=hitungSmartInsights(columns,rows);
  assert.equal(insights.hasInsights,false);
  assert.match(insights.precisionNotice,/presisi/);
});
