import test from 'node:test';
import assert from 'node:assert/strict';
import {auditSqlCount,auditLlmCount} from '../src/utils/auditLog.js';

test('auditSqlCount menghitung sql_attempts lalu generated_sql tunggal lalu nol',()=>{
  assert.equal(auditSqlCount({sql_attempts:[{},{},{}]},'SELECT 1'),3);
  assert.equal(auditSqlCount({sql_attempts:[]},'SELECT 1'),1);
  assert.equal(auditSqlCount({},'SELECT 1'),1);
  assert.equal(auditSqlCount({sql_attempts:[]},''),0);
  assert.equal(auditSqlCount({},null),0);
  assert.equal(auditSqlCount(null,undefined),0);
  assert.equal(auditSqlCount('{"sql_attempts":[{},{}]}','SELECT 1'),2);
});

test('auditSqlCount toleran bentuk salah',()=>{
  for(const metadata of [null,undefined,'bukan json','[]',42,{sql_attempts:null},{sql_attempts:'x'},{sql_attempts:{a:1}}]) {
    assert.equal(auditSqlCount(metadata,null),0,JSON.stringify(metadata));
    assert.equal(auditSqlCount(metadata,'SELECT 1'),1,JSON.stringify(metadata));
  }
  assert.equal(auditSqlCount({},'   '),0);
  assert.equal(auditSqlCount({},{x:1}),0);
});

test('auditLlmCount menghitung llm_call_trace',()=>{
  assert.equal(auditLlmCount({stage_timing:{llm_call_trace:[{},{}]}}),2);
  assert.equal(auditLlmCount({stage_timing:{llm_call_trace:[]}}),0);
  assert.equal(auditLlmCount('{"stage_timing":{"llm_call_trace":[{}]}}'),1);
});

test('auditLlmCount toleran bentuk salah',()=>{
  for(const metadata of [null,undefined,'bukan json','[]',42,{},{stage_timing:null},{stage_timing:'x'},{stage_timing:[]},{stage_timing:{llm_call_trace:null}},{stage_timing:{llm_call_trace:'x'}},{stage_timing:{llm_call_trace:{a:1}}}])
    assert.equal(auditLlmCount(metadata),0,JSON.stringify(metadata));
});
