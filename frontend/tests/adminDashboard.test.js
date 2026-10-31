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
  assert.equal(dashboardLogUrl({}),'/admin/audit-log');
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
