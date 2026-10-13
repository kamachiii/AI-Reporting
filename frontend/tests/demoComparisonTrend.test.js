import test from 'node:test';
import assert from 'node:assert/strict';
import { hitungSmartInsights } from '../src/utils/smartInsights.js';

const columns=['tahun','bulan','jumlah_unit','total_nilai_penjualan'];
const metadata={tahun:{kind:'dimension',period_unit:'year'},bulan:{kind:'dimension',period_unit:'month'},
  jumlah_unit:{kind:'quantity',aggregation:'count',additive:true},
  total_nilai_penjualan:{kind:'money',aggregation:'sum',additive:true,label:'Omzet Penjualan'}};
const rows=[...[100,47,74,83,85,99,83,57,40,53,71,160].map((units,index)=>[2024,index+1,units,units*199500000]),
  ...[59,44,26,23,27,23,33,21,29,44,21].map((units,index)=>[2025,index+1,units,units*199500000])];
const resultMetadata={complete:true,coverage:'returned_scope',comparison_periods:['2024','2025']};

test('demo monthly comparison follows requested years, not first and last month',()=>{
  const result=hitungSmartInsights(columns,rows,metadata,resultMetadata);
  assert.equal(result.deltaPersen,'-63.2');
  assert.equal(result.trendFromLabel,'2024');
  assert.equal(result.trendToLabel,'2025');
  assert.equal(result.jumlahData,23);
  assert.equal(result.tertinggi.label,'Desember 2024');
});

test('requested annual comparison survives row and column ordering',()=>{
  const reversed=hitungSmartInsights(columns,[...rows].reverse(),metadata,resultMetadata);
  assert.equal(reversed.deltaPersen,'-63.2');
  const swapped=hitungSmartInsights(['total_nilai_penjualan','bulan','tahun','jumlah_unit'],
    rows.map(([year,month,units,money])=>[money,month,year,units]),metadata,resultMetadata);
  assert.equal(swapped.deltaPersen,'-63.2');
});

test('plain timeline preserves explicitly labelled endpoint trend',()=>{
  const result=hitungSmartInsights(columns,rows,metadata,{complete:true});
  assert.equal(result.deltaPersen,'-79');
  assert.equal(result.trendFromLabel,'Januari 2024');
  assert.equal(result.trendToLabel,'November 2025');
});

test('nonadditive or incomplete groups do not become annual totals',()=>{
  for(const parameters of [
    [metadata,{...resultMetadata,complete:false}],
    [{...metadata,total_nilai_penjualan:{kind:'money',aggregation:'avg',additive:false}},resultMetadata],
    [metadata,{...resultMetadata,coverage:'selected_groups'}],
  ]) assert.equal(hitungSmartInsights(columns,rows,...parameters).deltaPersen,null);
});

test('missing or unexpected years are not silently converted into zero',()=>{
  assert.equal(hitungSmartInsights(columns,rows.filter(row=>row[0]===2024),metadata,resultMetadata).deltaPersen,null);
  assert.equal(hitungSmartInsights(columns,[...rows,[2023,1,1,199500000]],metadata,resultMetadata).deltaPersen,null);
});
