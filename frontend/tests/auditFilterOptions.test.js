import test from 'node:test';
import assert from 'node:assert/strict';
import {auditCategoryLabel,auditFilterOptions} from '../src/utils/auditLog.js';

test('historical category labels are readable while their exact values remain selectable',()=>{
  const values=['data_query','instrumented_native_agent_diagnostic','verification_probe','future_category_code'];
  const options=auditFilterOptions('category',values);
  assert.deepEqual(new Set(options.map(row=>row.value)),new Set(values));
  assert.equal(auditCategoryLabel(values[1]),'Diagnostik Agent Vanna');
  assert.equal(auditCategoryLabel(values[2]),'Uji verifikasi lokal');
  assert.equal(auditCategoryLabel(values[3]),'Future category code');
});

test('search matches friendly names and exact codes without changing the applied value',()=>{
  const values=['data_query','instrumented_native_agent_diagnostic','request_timeout'];
  assert.equal(auditFilterOptions('category',values,'','DIAGNOSTIK')[0].value,values[1]);
  assert.equal(auditFilterOptions('category',values,'','native_agent')[0].value,values[1]);
  assert.equal(auditFilterOptions('category',values,'','  waktu  ')[0].value,'request_timeout');
  assert.deepEqual(auditFilterOptions('category',values,'','not-present'),[]);
});

test('provider names keep casing and multiple historical selections survive absent options',()=>{
  assert.deepEqual(auditFilterOptions('provider',['ByNara','Bynara','Pak Jup','ByNara'],'Old Provider','bynara').map(row=>row.value),['ByNara','Bynara']);
  assert.deepEqual(auditFilterOptions('provider',undefined,['Old Provider','Retired Provider']).map(row=>row.value),['Old Provider','Retired Provider']);
  assert.deepEqual(auditFilterOptions('category',[]),[]);
});

test('large catalogs remain complete, deduplicated and searchable without mutating source',()=>{
  const values=Array.from({length:500},(_,index)=>`category_${index}`);
  const before=[...values];
  assert.equal(auditFilterOptions('category',[...values,values[0]],'category_499').length,500);
  assert.equal(auditFilterOptions('category',values,'','category_499')[0].value,'category_499');
  assert.deepEqual(values,before);
});
