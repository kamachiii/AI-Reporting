import test from 'node:test';
import assert from 'node:assert/strict';
import { hitungSmartInsights } from '../src/utils/smartInsights.js';
import { deteksiKecocokanGrafik } from '../src/utils/chartData.js';
import {readActiveConversation,saveActiveConversation} from '../src/utils/activeConversation.js';

const columns=['thn','model','jumlah_unit','nilai_pembelian'];
const rows=[[2024,'A',5,100],[2024,'OTHER',5,200],[2025,'A',2,40],[2025,'OTHER',3,60]];
const metadata={jumlah_unit:{kind:'quantity',aggregation:'count',additive:true},nilai_pembelian:{kind:'money',aggregation:'sum',additive:true,label:'Nilai Pembelian Tercatat'}};

test('different selected cohorts cannot become a comparable population trend',()=>{
  const data=[[2024,'A',10,100],[2025,'B',5,50]];
  const result=hitungSmartInsights(columns,data,metadata,{ranking:{cohort:'per_period'},coverage:'selected_groups',complete:true});
  assert.equal(result.deltaPersen,null);
  const same=hitungSmartInsights(columns,[[2024,'A',10,100],[2025,'A',5,50]],metadata,{ranking:{cohort:'per_period'},coverage:'selected_groups',complete:true});
  assert.equal(same.deltaPersen,'-50');
  const full=hitungSmartInsights(columns,data,metadata,{ranking:{cohort:'per_period',include_other:true},coverage:'returned_scope',complete:true});
  assert.equal(full.deltaPersen,'-50');
});
test('multi-dimension trend compares annual totals independent of row order',()=>{
  const a=hitungSmartInsights(columns,rows,metadata);
  const b=hitungSmartInsights(columns,[...rows].reverse(),metadata);
  assert.equal(a.deltaPersen,'-66.7');assert.equal(b.deltaPersen,a.deltaPersen);
  assert.equal(a.trendFromLabel,'2024');assert.equal(a.trendToLabel,'2025');
  assert.equal(a.jumlahData,2);assert.equal(a.groupLabel,'periode');
});
test('chart retains model and separate annual series',()=>{
  const c=deteksiKecocokanGrafik(columns,rows,metadata);
  assert.equal(c.categoryCol,'model');assert.equal(c.series.length,4);
  assert.equal(c.chartData.length,2);
  assert.deepEqual(c.chartData.map(r=>r.model),['A','OTHER']);
});

test('numeric annotations are not plotted as business measures',()=>{
  const c=deteksiKecocokanGrafik([...columns,'rn'],rows.map((row,i)=>[...row,i+1]),{...metadata,rn:{kind:'annotation'}});
  assert.equal(c.series.length,4);
});

test('dated daily results keep chronology independent of input order',()=>{
  const m={tanggal:{kind:'dimension',period_unit:'day'},jumlah:{kind:'quantity',aggregation:'count',additive:true}};
  const data=[['2024-01-02',10],['2024-01-01',20]];
  assert.equal(hitungSmartInsights(['tanggal','jumlah'],data,m).deltaPersen,'-50');
  assert.equal(hitungSmartInsights(['tanggal','jumlah'],[...data].reverse(),m).deltaPersen,'-50');
});
test('averages cannot be summed across groups',()=>{
  const a=hitungSmartInsights(['tahun','model','nilai'],[[2024,'A',100],[2024,'B',200],[2025,'A',40],[2025,'B',60]],{nilai:{kind:'money',aggregation:'avg',additive:false}});
  assert.equal(a.totalFormatted,null);assert.equal(a.deltaPersen,null);
});
test('saved session and explicit new chat are isolated by user and branch',()=>{
  const values=new Map();const storage={getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v)};
  saveActiveConversation(storage,'tester01','TST_01',3473);
  assert.deepEqual(readActiveConversation(storage,'tester01','TST_01'),{kind:'saved',id:3473});
  assert.equal(readActiveConversation(storage,'tester02','TST_01'),null);
  assert.equal(readActiveConversation(storage,'tester01','TST_02'),null);
  saveActiveConversation(storage,'tester01','TST_01',null);
  assert.deepEqual(readActiveConversation(storage,'tester01','TST_01'),{kind:'new'});
});
test('splitting and recombining additive groups preserves period trend',()=>{
  const a=hitungSmartInsights(columns,rows,metadata);
  const b=hitungSmartInsights(['thn','nilai_pembelian'],[[2025,100],[2024,300]],metadata);
  assert.equal(a.deltaPersen,b.deltaPersen);assert.equal(a.totalFormatted,b.totalFormatted);
});
test('missing ranked group is not filled with transaction zero',()=>{
  const c=deteksiKecocokanGrafik(columns,rows.slice(0,3),metadata);
  const other=c.chartData.find(r=>r.model==='OTHER');
  assert.equal(other.series_2025_0,undefined);
});
test('truncated results do not claim full population total or trend',()=>{
  const a=hitungSmartInsights(columns,rows,metadata,{complete:false});
  assert.equal(a.totalFormatted,null);assert.equal(a.deltaPersen,null);
});
test('column positions do not change annual trend or chart category',()=>{
  const reordered=[1,3,0,2];const c=reordered.map(i=>columns[i]);const r=rows.map(row=>reordered.map(i=>row[i]));
  assert.equal(hitungSmartInsights(c,r,metadata).deltaPersen,hitungSmartInsights(columns,rows,metadata).deltaPersen);
  assert.equal(deteksiKecocokanGrafik(c,r,metadata).categoryCol,'model');
});
test('verified temporal alias has the same meaning as a conventional name',()=>{
  const m={p:{kind:'dimension',period_unit:'year'},v:{kind:'money',aggregation:'sum',additive:true}};
  assert.equal(hitungSmartInsights(['p','v'],[[2025,100],[2024,300]],m).deltaPersen,'-66.7');
  assert.equal(deteksiKecocokanGrafik(['p','v'],[[2024,300],[2025,100]],m).categoryCol,'p');
});
