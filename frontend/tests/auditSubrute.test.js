import test from 'node:test';
import assert from 'node:assert/strict';
import {JENIS_LOG,jenisLog,auditLogUrl,auditCarryParams,auditAppliedCount,auditScope} from '../src/utils/auditLog.js';
import {TAB_ADMIN} from '../src/utils/tabAdmin.js';

test('jenisLog memetakan slug kosong dan tak dikenal ke aktivitas',()=>{
  for(const slug of [undefined,null,'','aktivitas','xyz','LLM','llm/extra','__proto__','constructor']) assert.equal(jenisLog(slug),'aktivitas',String(slug));
  for(const slug of ['llm','sql','admin']) assert.equal(jenisLog(slug),slug);
});

test('auditLogUrl membangun path dan query',()=>{
  assert.equal(auditLogUrl('aktivitas'),'/admin/audit-log');
  assert.equal(auditLogUrl(),'/admin/audit-log');
  assert.equal(auditLogUrl('tak-dikenal'),'/admin/audit-log');
  assert.equal(auditLogUrl('llm'),'/admin/audit-log/llm');
  assert.equal(auditLogUrl('sql',{}),'/admin/audit-log/sql');
  assert.equal(auditLogUrl('admin',{period:'7d',branch_codes:['A','B'],kosong:''}),'/admin/audit-log/admin?period=7d&branch_codes=A&branch_codes=B');
  assert.equal(auditLogUrl('aktivitas',new URLSearchParams('period=30d')),'/admin/audit-log?period=30d');
  assert.equal(auditLogUrl('llm','period=all'),'/admin/audit-log/llm?period=all');
});

test('JENIS_LOG berisi empat jenis berurutan',()=>{
  assert.deepEqual(JENIS_LOG,[['aktivitas','Aktivitas'],['llm','Panggilan LLM'],['sql','Query SQL'],['admin','Tindakan Admin']]);
});

test('auditCarryParams hanya membawa period, branch_codes, dan company_code',()=>{
  const params=new URLSearchParams('period=7d&branch_codes=A&branch_codes=B&company_code=C1&q=halo&log_id=9&sumber=uji&page=3&category=x&log=5');
  assert.equal(auditCarryParams(params).toString(),'period=7d&branch_codes=A&branch_codes=B&company_code=C1');
  assert.equal(auditCarryParams(new URLSearchParams('q=a&page=2')).toString(),'');
});

test('auditAppliedCount tidak menghitung Sumber: segmennya ada di luar modal Filter',()=>{
  const dasar=auditScope(new URLSearchParams());
  const uji=auditScope(new URLSearchParams('sumber=uji'));
  assert.equal(uji.sumber,'uji');
  assert.equal(auditAppliedCount(uji),auditAppliedCount(dasar));
  assert.equal(auditAppliedCount(auditScope(new URLSearchParams('sumber=semua&category=data_query&provider=openai'))),2);
});

test('menu Log: id, path, dan subjek tab tetap; label menjadi Log',()=>{
  const tab=TAB_ADMIN.find(item=>item.id==='audit');
  assert.equal(tab.path,'audit-log');
  assert.equal(tab.subjek,'log-audit');
  assert.equal(tab.label,'Log');
});
