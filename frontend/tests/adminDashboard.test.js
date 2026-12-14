import test from 'node:test';
import assert from 'node:assert/strict';
import {dashboardLogUrl,dashboardBucketLabel,dashboardTokenParts} from '../src/utils/adminDashboard.js';
import {dashboardPercent} from '../src/utils/adminDashboard.js';
import {dashboardScope} from '../src/utils/adminDashboard.js';

test('dashboard scope restores URL filters with compatible defaults',()=>{
  assert.deepEqual(dashboardScope(new URLSearchParams()),{period:'month',branch_code:'',branch_codes:[],company_code:'',date_from:'',date_to:'',offset:0});
  assert.deepEqual(dashboardScope(new URLSearchParams('period=all&branch_code=TST_01')),{period:'all',branch_code:'TST_01',branch_codes:[],company_code:'',date_from:'',date_to:'',offset:0});
  assert.equal(dashboardScope(new URLSearchParams('period=invalid')).period,'month');
});

test('a small positive status share never looks like no activity',()=>{
  assert.equal(dashboardPercent(1,7218),'<0,1%');
  assert.equal(dashboardPercent(0,100),'0%');
  assert.equal(dashboardPercent(50,100),'50%');
  assert.equal(dashboardPercent(0,0),'—');
});

test('dashboard log link preserves branch and inclusive WIB dates',()=>{
  const url=new URL(dashboardLogUrl({branch_code:'TST_01',start:'2026-09-30T17:00:00+00:00',end_exclusive:'2026-10-14T17:00:00+00:00'}),'http://localhost');
  assert.equal(url.searchParams.get('branch_code'),'TST_01');
  assert.equal(url.searchParams.get('date_from'),'2026-10-01');
  assert.equal(url.searchParams.get('date_to'),'2026-10-14');
  assert.equal(url.searchParams.get('sumber'),'semua');
  assert.equal(dashboardLogUrl({}),'/admin/audit-log?sumber=semua');
});

test('all-time log link has no invented start date and values stay encoded',()=>{
  const url=new URL(dashboardLogUrl({branch_code:'Test & A',start:null,end_exclusive:'2026-01-01T00:00:00+07:00'}),'http://localhost');
  assert.equal(url.searchParams.get('branch_code'),'Test & A');
  assert.equal(url.searchParams.get('date_from'),null);
  assert.equal(url.searchParams.get('date_to'),'2025-12-31');
});

test('bucket labels follow WIB and adaptive years without changing values',()=>{
  assert.match(dashboardBucketLabel('2024-02-28T17:00:00Z','day'),/29/);
  assert.match(dashboardBucketLabel('2024-01-01T00:00:00+07:00','month'),/2024/);
  assert.equal(dashboardBucketLabel('2021-01-01T00:00:00+07:00','year',4),'2021–2024');
});

test('cache remains a component of input and unknown cache is separate',()=>{
  const parts=dashboardTokenParts({input_tokens:854848,cached_input_tokens:399104,fresh_input_tokens:66698});
  assert.deepEqual(parts.map(part=>part.value),[66698,399104,389046]);
  assert.equal(parts.reduce((sum,part)=>sum+part.value,0),854848);
  assert.deepEqual(dashboardTokenParts({}).map(part=>part.value),[0,0,0]);
});

import {dashboardParams,dashboardBranches} from '../src/utils/adminDashboard.js';
test('company, multiple branches and custom bounds round trip through URL and Log',()=>{
  const scope=dashboardScope(new URLSearchParams('period=custom&company_code=C&branch_codes=A&branch_codes=B&branch_codes=A&date_from=2024-02-01&date_to=2024-02-29'));
  assert.deepEqual(dashboardScope(dashboardParams(scope)),scope);
  assert.deepEqual(scope.branch_codes,['A','B']);
  const log=new URL(dashboardLogUrl({...scope,start:'2024-01-31T17:00:00Z',end_exclusive:'2024-02-29T17:00:00Z'}),'http://localhost');
  assert.deepEqual(log.searchParams.getAll('branch_codes'),['A','B']);
  assert.equal(log.searchParams.get('company_code'),'C');
  assert.equal(log.searchParams.get('date_to'),'2024-02-29');
  assert.equal(dashboardParams({...scope,period:'all'}).has('date_from'),false);
  assert.equal(new URL(dashboardLogUrl({company_code:'EMPTY',branch_codes:[]}), 'http://localhost').searchParams.get('company_code'),'EMPTY');
});
test('search combines company restriction, branch name and code without trimming selection',()=>{
  const options=[{branch_code:'A',branch_name:'Jakarta',company_code:'C',company_name:'Dealer'}, {branch_code:'B',branch_name:'Bandung',company_code:'C'},{branch_code:'Z',branch_name:'Jakarta',company_code:'OTHER'}];
  assert.deepEqual(dashboardBranches(options,'C',' jakARTA ').map(row=>row.branch_code),['A']);
  assert.deepEqual(dashboardBranches(options,'C','B').map(row=>row.branch_code),['B']);
  assert.equal(dashboardBranches(options,'EMPTY').length,0);
});

import {dashboardDelta,dashboardComparisonLabel,dashboardCompact} from '../src/utils/adminDashboard.js';

test('perubahan kartu dashboard memberi arah dan nada yang benar',()=>{
  assert.deepEqual(dashboardDelta(84.1,98.1,{jenis:'poin',arahBaik:'naik'}),{arah:'turun',teks:'−14 poin',nada:'buruk'});
  assert.deepEqual(dashboardDelta(12000,15000,{arahBaik:'turun'}),{arah:'turun',teks:'−20%',nada:'baik'});
  assert.deepEqual(dashboardDelta(3374,645),{arah:'naik',teks:'5,2× lipat',nada:'netral'});
  assert.equal(dashboardDelta(142200000,897340).teks,'158× lipat');
  assert.equal(dashboardDelta(190,100).teks,'+90%');
  assert.deepEqual(dashboardDelta(105,100),{arah:'naik',teks:'+5%',nada:'netral'});
  assert.deepEqual(dashboardDelta(0,0),{arah:'tetap',teks:'sama',nada:'netral'});
  assert.equal(dashboardDelta(5,0).teks,'sebelumnya nol');
  assert.equal(dashboardDelta(null,3),null);
  assert.equal(dashboardDelta(5,undefined),null);
});

test('label pembanding dashboard memakai tanggal WIB dan akhir eksklusif',()=>{
  assert.equal(dashboardComparisonLabel({start:'2026-10-31T17:00:00+00:00',end_exclusive:'2026-11-12T03:52:29+00:00'}),'dibanding 1–12 Nov');
  assert.equal(dashboardComparisonLabel({start:'2026-12-10T17:00:00+00:00',end_exclusive:'2026-12-11T03:52:31+00:00'}),'dibanding 11 Des');
  assert.equal(dashboardComparisonLabel({start:'2026-11-24T17:00:00+00:00',end_exclusive:'2026-12-01T17:00:00+00:00'}),'dibanding 25 Nov–1 Des');
  assert.equal(dashboardComparisonLabel(null),'');
});

test('angka besar dashboard diringkas',()=>{
  assert.equal(dashboardCompact(141721733).replace(/\s/g,' '),'141,7 jt');
});

import {dashboardSparkPoints,dashboardTopFailingBranch} from '../src/utils/adminDashboard.js';

test('grafik mini melewati nilai kosong dan memetakan min/maks ke tepi',()=>{
  assert.equal(dashboardSparkPoints([1,null,3],100,20),'0,18 100,2');
  assert.equal(dashboardSparkPoints([5],100,20),'');
  assert.equal(dashboardSparkPoints([2,2],100,20),'0,18 100,18');
});

test('cabang penyumbang kegagalan terbesar',()=>{
  assert.deepEqual(dashboardTopFailingBranch([{branch_code:'A',branch_name:'Alfa',failed:3},{branch_code:null,failed:9},{branch_code:'B',failed:0}]),{nama:'Aksi tanpa cabang',failed:9});
  assert.equal(dashboardTopFailingBranch([{branch_code:'B',failed:0}]),null);
});

import {dashboardComparable} from '../src/utils/adminDashboard.js';

test('pembanding butuh data periode lalu yang cukup',()=>{
  assert.equal(dashboardComparable(5000,25),false);   // 25 panggilan vs 5.000: terlalu sedikit
  assert.equal(dashboardComparable(3446,645),true);
  assert.equal(dashboardComparable(30,10),false);     // di bawah minimum mutlak
  assert.equal(dashboardComparable(100,null),false);
});

import {dashboardSuccessTrend,dashboardQuotaWatch} from '../src/utils/adminDashboard.js';

test('tren keberhasilan memberi titik terendah dan terakhir dari kelompok beraktivitas',()=>{
  const tren=dashboardSuccessTrend([{date:'a',total:10,success:9},{date:'b',total:0,success:0},{date:'c',total:20,success:10},{date:'d',total:4,success:4}]);
  assert.equal(tren.titik[1].rate,null);
  assert.equal(tren.terendah.date,'c');
  assert.equal(tren.terakhir.date,'d');
  assert.equal(tren.dasar,40);  // terendah 50% -> dasar 40
  assert.equal(dashboardSuccessTrend([{date:'a',total:10,success:10},{date:'b',total:10,success:2}]).dasar,10);
  assert.equal(dashboardSuccessTrend([{date:'a',total:10,success:10},{date:'b',total:100,success:73}]).dasar,50);
  assert.equal(dashboardSuccessTrend([{date:'a',total:3,success:3}]),null);
});

test('kuota hari ini mengurutkan cabang berbatas dan menandai ambang',()=>{
  const hasil=dashboardQuotaWatch([{branch_code:'A',quota:100,percentage:85},{branch_code:'B',quota:null,usd_quota:null,percentage:0},{branch_code:'C',quota:null,usd_quota:'2',percentage:120},{branch_code:'D',quota:10,percentage:5}]);
  assert.deepEqual(hasil.urut.map(row=>[row.branch_code,row.nada]),[['C','habis'],['A','awas'],['D','aman']]);
  assert.equal(hasil.awas,2);
  assert.equal(hasil.tanpaBatas,1);
});
