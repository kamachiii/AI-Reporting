import test from 'node:test';
import assert from 'node:assert/strict';
import {dashboardFilterScope,dashboardRangeError,initialDashboardRange,dashboardParams,dashboardScope,dashboardRangeLabel,dashboardHistoryEmptyLabel,dashboardDataScopeKey} from '../src/utils/adminDashboard.js';

test('period applies once and preserves company and branch scope',()=>{
  const before={period:'custom',company_code:'C',branch_codes:['A','B'],branch_code:'',date_from:'2024-02-01',date_to:'2024-02-29',offset:30};
  assert.deepEqual(dashboardFilterScope(before,{period:'today'}),{...before,period:'today',date_from:'',date_to:'',offset:0});
  assert.equal(before.period,'custom');
  const next=dashboardFilterScope(before,{branch_codes:['B']});
  assert.equal(next.date_from,'2024-02-01');assert.equal(next.date_to,'2024-02-29');
  assert.deepEqual(next.branch_codes,['B']);
  assert.equal(dashboardFilterScope(before,{offset:60}).offset,60);
});
test('custom range distinguishes missing, invalid, reversed and leap-day dates',()=>{
  assert.equal(dashboardRangeError('2024-02-28','2024-02-29'),'');
  assert.ok(dashboardRangeError('','2024-02-29'));
  assert.ok(dashboardRangeError('2024-02-30','2024-03-01'));
  assert.ok(dashboardRangeError('2024-03-01','2024-02-29'));
  assert.ok(dashboardRangeError('9999-01-01','9999-12-31'));
  assert.ok(dashboardRangeError('0000-01-01','2024-03-01'));
});

test('history pagination survives refresh and invalid offsets cannot reach API',()=>{
  const scope=dashboardScope(new URLSearchParams('period=custom&date_from=2024-02-01&date_to=2024-02-29&company_code=C&branch_codes=A&offset=60'));
  assert.deepEqual(dashboardScope(dashboardParams(scope)),scope);
  for(const offset of ['-30','NaN','2.5','9007199254740992']) assert.equal(dashboardScope(new URLSearchParams(`offset=${offset}`)).offset,0);
});

test('range captions are Indonesian dates and do not throw for invalid history',()=>{
  assert.match(dashboardRangeLabel('2024-02-29','2024-02-29'),/29 Feb 2024/);
  assert.match(dashboardRangeLabel('2023-12-01','2024-02-29'),/2023.*2024/);
  assert.equal(dashboardRangeLabel('','invalid'),'Rentang lain');
});

test('an empty history page does not claim that the entire scope has no usage',()=>{
  assert.equal(dashboardHistoryEmptyLabel(2),'Tidak ada baris pada halaman ini.');
  assert.equal(dashboardHistoryEmptyLabel(undefined),'Tidak ada baris pada halaman ini.');
  assert.equal(dashboardHistoryEmptyLabel(0),'Belum ada pemakaian dalam cakupan ini.');
});

test('only pagination may keep the same visible data scope during loading',()=>{
  const scope={period:'custom',company_code:'C',branch_codes:['A'],date_from:'2024-02-01',date_to:'2024-02-29',offset:0};
  assert.equal(dashboardDataScopeKey(scope),dashboardDataScopeKey({...scope,offset:30}));
  for(const update of [{period:'today'},{company_code:'OTHER'},{branch_codes:['B']},{date_to:'2024-03-01'}]) {
    assert.notEqual(dashboardDataScopeKey(scope),dashboardDataScopeKey({...scope,...update}));
  }
});
test('range editor follows WIB and preserves explicitly applied dates',()=>{
  const now=new Date('2026-10-13T18:00:00Z');
  assert.deepEqual(initialDashboardRange({period:'today'},now),{date_from:'2026-10-14',date_to:'2026-10-14'});
  assert.deepEqual(initialDashboardRange({period:'month'},now),{date_from:'2026-10-01',date_to:'2026-10-14'});
  assert.deepEqual(initialDashboardRange({period:'year'},now),{date_from:'2026-01-01',date_to:'2026-10-14'});
  const explicit={period:'custom',date_from:'2023-12-01',date_to:'2024-02-29'};
  assert.deepEqual(initialDashboardRange(explicit,now),{date_from:explicit.date_from,date_to:explicit.date_to});
});
