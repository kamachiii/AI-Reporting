import test from 'node:test';
import assert from 'node:assert/strict';
import {auditFilterChips,auditTimingRows,auditScope,auditChange} from '../src/utils/auditLog.js';

test('active filter chips expose exact applied values and clearing one keeps other scope',()=>{
  const scope=auditScope(new URLSearchParams('period=year&provider=Bynara&provider=OpenAI&category=data_query&category=admin&result_status=partial&result_status=error&branch_codes=TST_01&q=tester01'));
  const chips=auditFilterChips(scope);
  assert.deepEqual(chips.map(row=>row.label),['Hasil: Parsial','Hasil: Gagal','Kategori: Kueri data','Kategori: Aksi admin','Provider: Bynara','Provider: OpenAI']);
  const next=auditChange(scope,chips[4].clear);
  assert.deepEqual(next.providers,['OpenAI']);assert.deepEqual(next.result_statuses,['partial','error']);assert.equal(next.period,'year');
  assert.deepEqual(next.branch_codes,['TST_01']);assert.equal(next.q,'tester01');
  assert.equal(auditFilterChips({...scope,result_statuses:[],statuses:['failed']})[0].label,'Status asli: failed');
});

test('timing bars compare individual recorded stages without adding overlapping durations',()=>{
  const timing={total_ms:1000,llm_ms:800,sql_ms:800,verifier_ms:null,queue_ms:0,lainnya_ms:-1};
  const rows=auditTimingRows(timing);
  assert.deepEqual(rows.map(row=>row.key),['queue_ms','llm_ms','sql_ms']);
  assert.deepEqual(rows.map(row=>row.percent),[0,80,80]);
  assert.equal(timing.total_ms,1000);
  assert.equal(auditTimingRows({llm_ms:400})[0].percent,null);
  assert.equal(auditTimingRows({total_ms:0,llm_ms:0})[0].percent,null);
  assert.equal(auditTimingRows({total_ms:100,llm_ms:120})[0].percent,100);
});
