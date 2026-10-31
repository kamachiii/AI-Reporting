import test from 'node:test';
import assert from 'node:assert/strict';
import * as numbers from '../src/utils/exactNumbers.js';
import { deteksiKecocokanGrafik } from '../src/utils/chartData.js';
import { hitungSmartInsights } from '../src/utils/smartInsights.js';

test('ordinary money decimals remain exact, including four source decimal places',()=>{
  assert.equal(numbers.formatNumericCell('350000000.1234',{money:true}),'Rp 350.000.000,1234');
  assert.equal(numbers.formatNumericCell(350000000.1234,{money:true}),'Rp 350.000.000,1234');
  assert.equal(numbers.formatNumericCell('-0.000001',{money:true}),'-Rp 0,000001');
});

test('numeric cell preserves quantity, ratio, zero, NULL and large precision independently',()=>{
  assert.equal(numbers.formatNumericCell('12.3456',{percent:true}),'12,3456%');
  assert.equal(numbers.formatNumericCell('1234567890123456.78901234'),'1.234.567.890.123.456,78901234');
  assert.equal(numbers.formatNumericCell('0',{money:true}),'Rp 0');
  assert.equal(numbers.formatNumericCell(null),'—');
  assert.equal(numbers.formatNumericCell('4'),'4');
  assert.equal(numbers.formatNumericCell('001'),'001');
});

test('underflow and overflow text never become zero or infinity in charts and KPI',()=>{
  const tiny='0.'+'0'.repeat(399)+'1';
  for(const value of [tiny,'1E-400','1E400','1e18'])assert.equal(numbers.precisionSensitive(value),true);
  assert.equal(numbers.precisionSensitive('1.25e-5'),false);
  const columns=['model','nominal'],rows=[['A',tiny],['B','1']];
  assert.equal(deteksiKecocokanGrafik(columns,rows).cocok,false);
  assert.equal(hitungSmartInsights(columns,rows).hasInsights,false);
  assert.equal(numbers.formatNumericCell(tiny,{money:true}),'Rp 0,'+'0'.repeat(399)+'1');
});
