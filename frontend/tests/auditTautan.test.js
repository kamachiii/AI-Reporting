import test from 'node:test';
import assert from 'node:assert/strict';
import {auditTautanTurunan,auditTautanLlm,auditTautanSql,auditTautanLog,auditScope} from '../src/utils/auditLog.js';
import {dashboardLogUrl} from '../src/utils/adminDashboard.js';
import {insidenDariParams,statusInsidenLabel} from '../src/utils/errorIncident.js';
import {TAB_ADMIN} from '../src/utils/tabAdmin.js';

const metadata=(llm,sql)=>({stage_timing:{llm_call_trace:Array.from({length:llm},(_,index)=>({index:index+1}))},sql_attempts:Array.from({length:sql},()=>({}))});

test('tautan LLM dan SQL memakai jumlah dari metadata dan bawa sumber semua',()=>{
  const tautan=auditTautanTurunan({id:41,generated_sql:'select 1'},metadata(3,2));
  assert.deepEqual(tautan.llm,{jumlah:3,url:'/admin/audit-log/llm?log=41&sumber=semua&period=all'});
  assert.deepEqual(tautan.sql,{jumlah:2,url:'/admin/audit-log/sql?log=41&sumber=semua&period=all'});
  assert.equal(tautan.insiden,null);
  // metadata boleh berupa string JSON mentah; log tanpa sql_attempts tetapi ber-generated_sql menjadi satu baris sintetis
  const mentah=auditTautanTurunan({id:'7',generated_sql:'select 1'},JSON.stringify({stage_timing:{llm_call_trace:[{}]}}));
  assert.equal(mentah.llm.jumlah,1);
  assert.deepEqual(mentah.sql,{jumlah:1,url:'/admin/audit-log/sql?log=7&sumber=semua&period=all'});
  // kontrak: tab tujuan membaca `log` sebagai induk dan membuka semua sumber/periode
  const scope=auditScope(new URLSearchParams(tautan.llm.url.split('?')[1]));
  assert.equal(scope.induk,'41');
  assert.equal(scope.sumber,'semua');
  assert.equal(scope.period,'all');
});

test('tautan hilang bila jumlah nol',()=>{
  const kosong=auditTautanTurunan({id:41,generated_sql:''},metadata(0,0));
  assert.deepEqual(kosong,{llm:null,sql:null,insiden:null});
  for(const buruk of [null,undefined,'bukan json','[]','{"stage_timing":{"llm_call_trace":"x"},"sql_attempts":{}}'])
    assert.deepEqual(auditTautanTurunan({id:41},buruk),{llm:null,sql:null,insiden:null},String(buruk));
  // tanpa id log yang sah tidak ada tautan sama sekali
  for(const buruk of [null,undefined,'',0,-3,'abc'])
    assert.deepEqual(auditTautanTurunan({id:buruk,generated_sql:'select 1'},metadata(2,2)),{llm:null,sql:null,insiden:null},String(buruk));
  assert.deepEqual(auditTautanTurunan(null,metadata(2,2)),{llm:null,sql:null,insiden:null});
});

test('chip insiden hanya bila log.insiden ada',()=>{
  const tautan=auditTautanTurunan({id:41,insiden:{id:9,status:'open'}},{});
  assert.deepEqual(tautan.insiden,{id:9,status:'open',url:'/admin/error-alert?insiden=9'});
  for(const insiden of [null,undefined,{},{id:'abc',status:'open'},{id:0,status:'open'},'9'])
    assert.equal(auditTautanTurunan({id:41,insiden},{}).insiden,null,JSON.stringify(insiden));
  // status tak dikenal tetap dibawa apa adanya sebagai teks; kosong menjadi null
  assert.equal(auditTautanTurunan({id:41,insiden:{id:9,status:'baru'}},{}).insiden.status,'baru');
  assert.equal(auditTautanTurunan({id:41,insiden:{id:9}},{}).insiden.status,null);
  // slug tab Error & Alert diambil dari TAB_ADMIN, bukan ditebak
  assert.equal(TAB_ADMIN.find(tab=>tab.id==='errors').path,'error-alert');
});

test('semua tautan silang log membawa log, sumber semua, dan periode semua',()=>{
  assert.equal(auditTautanLlm(12),'/admin/audit-log/llm?log=12&sumber=semua&period=all');
  assert.equal(auditTautanLlm('12'),'/admin/audit-log/llm?log=12&sumber=semua&period=all');
  assert.equal(auditTautanSql(12),'/admin/audit-log/sql?log=12&sumber=semua&period=all');
  assert.equal(auditTautanLog(12),'/admin/audit-log?log_id=12&sumber=semua&period=all');
  for(const buruk of [null,undefined,'',0,-3,'abc','1.5','12:0',NaN]) {
    assert.equal(auditTautanLlm(buruk),null,String(buruk));
    assert.equal(auditTautanSql(buruk),null,String(buruk));
  }
});

test('dashboardLogUrl memuat sumber=semua dan tetap membawa cabang dan tanggal',()=>{
  const url=new URL(dashboardLogUrl({branch_code:'TST_01',company_code:'C',branch_codes:['A','B'],start:'2026-09-30T17:00:00+00:00',end_exclusive:'2026-10-14T17:00:00+00:00'}),'http://localhost');
  assert.equal(url.pathname,'/admin/audit-log');
  assert.equal(url.searchParams.get('sumber'),'semua');
  assert.equal(url.searchParams.get('branch_code'),'TST_01');
  assert.equal(url.searchParams.get('company_code'),'C');
  assert.deepEqual(url.searchParams.getAll('branch_codes'),['A','B']);
  assert.equal(url.searchParams.get('date_from'),'2026-10-01');
  assert.equal(url.searchParams.get('date_to'),'2026-10-14');
  // tanpa cakupan pun, jalur masuk dari dashboard tidak jatuh ke sumber bawaan (pengguna)
  assert.equal(dashboardLogUrl({}),'/admin/audit-log?sumber=semua');
  assert.equal(dashboardLogUrl(undefined),'/admin/audit-log?sumber=semua');
  assert.equal(auditScope(new URL(dashboardLogUrl({}),'http://localhost').searchParams).sumber,'semua');
});

test('statusInsidenLabel memberi label Indonesia dan membiarkan status tak dikenal',()=>{
  assert.equal(statusInsidenLabel('open'),'Belum ditangani');
  assert.equal(statusInsidenLabel('acknowledged'),'Sedang ditangani');
  assert.equal(statusInsidenLabel('resolved'),'Selesai');
  assert.equal(statusInsidenLabel('baru'),'baru');
  for(const kosong of [null,undefined,'',3]) assert.equal(statusInsidenLabel(kosong),null,String(kosong));
  assert.equal(statusInsidenLabel('toString'),'toString');
});

test('insidenDariParams membaca id insiden dari URL dan menolak nilai tak sah',()=>{
  assert.equal(insidenDariParams(new URLSearchParams('insiden=9')),9);
  assert.equal(insidenDariParams(new URLSearchParams('x=1&insiden=123')),123);
  for(const buruk of ['','insiden=','insiden=0','insiden=-2','insiden=abc','insiden=1.5','insiden=9x','insiden=99999999999999999999','x=1'])
    assert.equal(insidenDariParams(new URLSearchParams(buruk)),null,buruk);
});
