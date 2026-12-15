import test from 'node:test';
import assert from 'node:assert/strict';
import {auditPeriodeBawaan,PERIODE_AUDIT,auditScope,auditParams,auditListKey,auditChange,auditStatus,auditUsage,auditMetadata,auditTrace,auditAppliedCount,auditFilterChips,auditRawJson} from '../src/utils/auditLog.js';
import {diagnoseAuditError} from '../src/utils/auditDiagnosis.js';

test('URL restores scope and detail independently; old Dashboard date links stay valid',()=>{
  const scope=auditScope(new URLSearchParams('company_code=C&branch_codes=A&branch_codes=B&date_from=2024-02-28&date_to=2024-02-29&log_id=17&page=2'));
  assert.equal(scope.period,'custom'); assert.equal(scope.log_id,'17'); assert.equal(scope.page,2);
  assert.deepEqual(scope.branch_codes,['A','B']);
  assert.equal(auditParams(scope).get('period'),null);
  assert.equal(auditListKey(scope),auditListKey({...scope,log_id:'99'}));
  assert.notEqual(auditListKey(scope),auditListKey({...scope,providers:['Bynara']}));
  assert.equal(auditScope(new URLSearchParams('page=-3&log_id=abc')).page,1);
  assert.equal(auditScope(new URLSearchParams('log_id=abc')).log_id,'');
});

test('multiple advanced choices survive URL parsing and serialization',()=>{
  const scope=auditScope(new URLSearchParams('result_status=success&result_status=partial&category=data_query&category=admin&provider=Groq&provider=OpenAI&status=failed&status=legacy'));
  assert.deepEqual(scope.result_statuses,['success','partial']);
  assert.deepEqual(scope.categories,['data_query','admin']);
  assert.deepEqual(scope.providers,['Groq','OpenAI']);
  assert.deepEqual(scope.statuses,['failed','legacy']);
  const roundTrip=auditScope(auditParams(scope));
  assert.deepEqual(roundTrip.result_statuses,scope.result_statuses);
  assert.deepEqual(roundTrip.categories,scope.categories);
  assert.deepEqual(roundTrip.providers,scope.providers);
  assert.deepEqual(roundTrip.statuses,scope.statuses);
  assert.equal(auditAppliedCount(scope),8);
});

test('filter chips remove only their own selected value',()=>{
  const scope=auditScope(new URLSearchParams('result_status=partial&result_status=error&category=admin&category=data_query&provider=Groq&provider=OpenAI'));
  const chip=auditFilterChips(scope).find(item=>item.key==='category:admin');
  assert.deepEqual(chip.clear.categories,['data_query']);
  assert.deepEqual(chip.clear.result_statuses,undefined);
  assert.equal(auditFilterChips(scope).length,6);
});

test('filter changes reset page and detail; selecting detail preserves filters and page',()=>{
  const old=auditScope(new URLSearchParams('period=custom&date_from=2024-01-01&date_to=2024-02-29&branch_codes=A&page=4&log_id=3'));
  const next=auditChange(old,{period:'today'});
  assert.equal(next.page,1); assert.equal(next.date_from,''); assert.equal(next.date_to,''); assert.equal(next.log_id,'');
  assert.deepEqual(next.branch_codes,['A']);
  const detail=auditChange(old,{log_id:'5'});
  assert.equal(detail.page,4); assert.equal(detail.date_from,old.date_from);
  assert.deepEqual(old.branch_codes,['A']);
});

test('canonical states keep partial evidence above success and retain legacy failures',()=>{
  assert.equal(auditStatus({status:'success',ai_json_filter:'{"failure":{"code":"partial_result"}}'}),'partial');
  assert.equal(auditStatus({status:'failed'}),'error');
  assert.equal(auditStatus({status:'legacy'}),'other');
  assert.equal(auditStatus({status:'success',result_status:'partial'}),'partial');
  assert.deepEqual(auditMetadata('bad json'),{});
});

test('usage must be linked audit evidence; cache absent is unknown not zero',()=>{
  assert.equal(auditUsage({}),null);
  const value=auditUsage({timing:{llm_prompt_tokens:10,llm_completion_tokens:2,llm_total_tokens:12,llm_calls:1}});
  assert.equal(value.input,10); assert.equal(value.cached,null); assert.equal(value.total,12); assert.deepEqual(value.costs,[]);
  assert.equal(auditUsage({timing:{llm_prompt_tokens:10,llm_completion_tokens:2,llm_total_tokens:99}}).total,null);
  assert.equal(auditUsage({timing:{llm_prompt_tokens:10,llm_completion_tokens:2,llm_total_tokens:12,llm_cached_tokens:20}}).cached,null);
  assert.equal(auditUsage({timing:{llm_prompt_tokens:10,llm_completion_tokens:2,llm_total_tokens:12,llm_cached_tokens:0}}).cached,0);
  const badCosts=auditUsage({usage:{cost_kind:'manual_estimate',cost_complete:true,costs:[{currency:'USD',estimated_cost:'bad'}]}});
  assert.deepEqual(badCosts.costs,[]);assert.equal(badCosts.costComplete,false);
});

test('raw trace stays available; transformed view changes only duration fields',()=>{
  const raw={sql:'SELECT 1',total_ms:1000,trace:{sql_ms:2500},counts:2};
  assert.deepEqual(auditTrace(raw),{sql:'SELECT 1',total_durasi:'1 detik',trace:{sql_durasi:'2,5 detik'},counts:2});
  assert.equal(raw.total_ms,1000);
  assert.equal(auditRawJson('broken legacy JSON'),'broken legacy JSON');
  assert.deepEqual(JSON.parse(auditRawJson(raw)),raw);
});

test('only active advanced filters count; legacy status is not silently dropped',()=>{
  const old=auditScope(new URLSearchParams('status=failed&provider=Bynara&category=data_query'));
  assert.equal(auditAppliedCount(old),3);
  assert.equal(auditParams(old).get('status'),'failed');
  assert.deepEqual(auditParams(auditChange(old,{result_statuses:['partial'],statuses:[]})).getAll('status'),[]);
});

test('initial zero counters without provider usage are not actual zero tokens',()=>{
  const missing=auditUsage({stage_timing:{llm_calls:2,llm_prompt_tokens:0,llm_completion_tokens:0,llm_total_tokens:0}});
  assert.equal(missing.total,null); assert.equal(missing.input,null);assert.equal(missing.cached,null);
  const partial=auditUsage({stage_timing:{token_usage_available:true,llm_calls:2,llm_prompt_tokens:10,llm_completion_tokens:2,llm_total_tokens:12,llm_per_call_usage:[{prompt_tokens:10,completion_tokens:2,total_tokens:12,cached_tokens:0}]}});
  assert.equal(partial.complete,false);assert.equal(partial.cacheUnknown,1);
  const zero=auditUsage({stage_timing:{token_usage_available:true,llm_calls:1,llm_prompt_tokens:0,llm_completion_tokens:0,llm_total_tokens:0,llm_per_call_usage:[{prompt_tokens:0,completion_tokens:0,total_tokens:0,cached_tokens:0}]}});
  assert.equal(zero.total,0);assert.equal(zero.cached,0);assert.equal(zero.complete,true);
});

test('detail diagnosis reads nested structured failure and partial status without generic text',()=>{
  const nested={status:'error',ai_json_filter:{trace:{failure:{code:'provider_failure',safe_reason:'Provider tidak merespons.',stage:'provider'}}}};
  assert.equal(diagnoseAuditError(null,nested).recommendation,'Provider tidak merespons.');
  const partial={status:'partial',ai_json_filter:{mode:'vanna_sdk_fanout'}};
  assert.equal(diagnoseAuditError(null,partial).type,'Hasil Fanout Parsial');
  assert.equal(diagnoseAuditError(null,{status:'success'}),null);
});

test('scope bawaan sumber pengguna dan tidak muncul di URL',()=>{
  const scope=auditScope(new URLSearchParams(''));
  assert.equal(scope.sumber,'pengguna'); assert.equal(scope.induk,'');
  for(const key of ['fases','hasils','gerbangs','aksis']) assert.deepEqual(scope[key],[]);
  const params=auditParams(scope);
  for(const key of ['sumber','log','fase','hasil','gerbang','aksi']) assert.equal(params.has(key),false);
});

test('sumber uji dan semua bertahan bolak-balik lewat URL',()=>{
  for(const sumber of ['uji','semua']) {
    const scope=auditScope(new URLSearchParams(`sumber=${sumber}`));
    assert.equal(scope.sumber,sumber);
    const params=auditParams(scope);
    assert.equal(params.get('sumber'),sumber);
    assert.equal(auditScope(params).sumber,sumber);
    assert.notEqual(auditListKey(scope),auditListKey({...scope,sumber:'pengguna'}));
  }
});

test('nilai sumber tidak dikenal jatuh ke pengguna',()=>{
  for(const raw of ['admin','UJI','',' semua','x']) {
    const scope=auditScope(new URLSearchParams({sumber:raw}));
    assert.equal(scope.sumber,'pengguna',raw);
    assert.equal(auditParams(scope).has('sumber'),false);
  }
});

test('induk dari param log bertahan dan tidak mengubah kunci detail',()=>{
  const scope=auditScope(new URLSearchParams('log=42&log_id=7&sumber=semua'));
  assert.equal(scope.induk,'42'); assert.equal(scope.log_id,'7');
  const params=auditParams(scope);
  assert.equal(params.get('log'),'42'); assert.equal(params.get('log_id'),'7');
  const back=auditScope(params);
  assert.equal(back.induk,'42'); assert.equal(back.log_id,'7'); assert.equal(back.sumber,'semua');
  assert.equal(auditParams(scope,false).get('log'),'42');
  assert.equal(auditParams(scope,false).has('log_id'),false);
  assert.equal(auditListKey(scope),auditListKey({...scope,log_id:'99'}));
  assert.notEqual(auditListKey(scope),auditListKey({...scope,induk:'43'}));
  assert.equal(auditScope(new URLSearchParams('log=abc')).induk,'');
  assert.equal(auditScope(new URLSearchParams('log=0')).induk,'');
});

test('facet fase, hasil, gerbang, dan aksi bertahan lewat URL dan masuk kunci daftar',()=>{
  const scope=auditScope(new URLSearchParams('fase=a&fase=b&hasil=lolos&gerbang=eksekusi&gerbang=makna&aksi=x&aksi=x&aksi=%20'));
  assert.deepEqual(scope.fases,['a','b']); assert.deepEqual(scope.hasils,['lolos']);
  assert.deepEqual(scope.gerbangs,['eksekusi','makna']); assert.deepEqual(scope.aksis,['x']);
  const back=auditScope(auditParams(scope));
  for(const key of ['fases','hasils','gerbangs','aksis']) assert.deepEqual(back[key],scope[key]);
  assert.deepEqual(auditParams(scope).getAll('fase'),['a','b']);
  for(const key of ['fases','hasils','gerbangs','aksis']) assert.notEqual(auditListKey(scope),auditListKey({...scope,[key]:[...scope[key],'baru']}));
});

test('perubahan sumber, induk, atau facet mengembalikan halaman ke 1 dan menutup detail',()=>{
  const old=auditScope(new URLSearchParams('page=4&log_id=3&sumber=uji&log=9'));
  for(const update of [{sumber:'semua'},{induk:''},{induk:'10'},{fases:['x']},{hasils:['lolos']},{gerbangs:['makna']},{aksis:['y']}]) {
    const next=auditChange(old,update);
    assert.equal(next.page,1,JSON.stringify(update)); assert.equal(next.log_id,'',JSON.stringify(update));
  }
  const detail=auditChange(old,{log_id:'5'});
  assert.equal(detail.page,4); assert.equal(detail.sumber,'uji'); assert.equal(detail.induk,'9');
});

test('periode bawaan: 7 hari untuk tab LLM dan SQL, semua untuk jenis lain',()=>{
  assert.equal(auditPeriodeBawaan('llm'),'7_days'); assert.equal(auditPeriodeBawaan('sql'),'7_days');
  for(const jenis of ['aktivitas','admin',undefined,'xyz']) assert.equal(auditPeriodeBawaan(jenis),'all',String(jenis));
  assert.equal(auditScope(new URLSearchParams(),'llm').period,'7_days');
  assert.equal(auditScope(new URLSearchParams(),'sql').period,'7_days');
  assert.equal(auditScope(new URLSearchParams(),'admin').period,'all');
  assert.equal(auditScope(new URLSearchParams()).period,'all');
});

test('periode eksplisit di URL mengalahkan bawaan tab, termasuk Semua',()=>{
  for(const jenis of ['llm','sql']) {
    assert.equal(auditScope(new URLSearchParams('period=all'),jenis).period,'all');
    assert.equal(auditScope(new URLSearchParams('period=month'),jenis).period,'month');
    assert.equal(auditScope(new URLSearchParams('period=7_days'),jenis).period,'7_days');
  }
  assert.equal(auditScope(new URLSearchParams('period=7_days')).period,'7_days');
  assert.equal(auditScope(new URLSearchParams('period=minggu'),'llm').period,'7_days');
});

test('rentang tanggal lama tanpa period tetap custom di tab LLM/SQL',()=>{
  const scope=auditScope(new URLSearchParams('date_from=2024-02-28&date_to=2024-02-29'),'llm');
  assert.equal(scope.period,'custom'); assert.equal(scope.legacy_range,true);
});

test('periode 7 hari bertahan bolak-balik lewat URL dan ikut ke API',()=>{
  const scope=auditScope(new URLSearchParams(),'sql');
  const params=auditParams(scope);
  assert.equal(params.get('period'),'7_days');
  assert.equal(auditScope(params,'sql').period,'7_days');
  const semua=auditChange(scope,{period:'all'});
  assert.equal(auditParams(semua).get('period'),'all');
  assert.equal(auditScope(auditParams(semua),'sql').period,'all');
});

test('PERIODE_AUDIT memuat 7 hari tepat setelah Hari ini dan tetap memuat periode dashboard',()=>{
  assert.deepEqual(PERIODE_AUDIT.map(([key])=>key),['today','7_days','month','year','all','custom']);
  assert.equal(PERIODE_AUDIT.find(([key])=>key==='7_days')[1],'7 hari');
});
