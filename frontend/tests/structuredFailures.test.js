import test from 'node:test';
import assert from 'node:assert/strict';
import {pesanErrorChat,kategoriErrorChat} from '../src/utils/errorChat.js';
import {diagnoseAuditError} from '../src/utils/auditDiagnosis.js';
import {historyFailureMessage} from '../src/utils/historyFailure.js';

const cost={version:1,code:'query_cost_exceeded',stage:'preflight',component:'postgresql',sql_executed:false,
  safe_reason:'Permintaan belum dijalankan karena estimasi beban query melebihi batas server.',audit_id:100};
test('explicit cost identity wins over HTTP422 and misleading generic words',()=>{
  const error={response:{status:422,data:{detail:'verifier timeout',failure:cost}}};
  assert.equal(pesanErrorChat(error),cost.safe_reason);
  assert.equal(kategoriErrorChat(error),'query_cost_exceeded');
  const d=diagnoseAuditError('verifier timeout',{ai_json_filter:{failure:cost}});
  assert.match(d.type,/Estimasi/);assert.doesNotMatch(d.type,/Keamanan|Timeout/);
});
test('plain legacy422 is not proof of a security failure',()=>{
  assert.equal(kategoriErrorChat({response:{status:422,data:{detail:'unknown'}}}),'general');
});
test('restored error retains identity and audit reference',()=>{
  const m=historyFailureMessage({source:'vanna_error',question:'data',ringkasan:cost.safe_reason,failure:cost},'h1','now');
  assert.equal(m.failure.audit_id,100);assert.equal(m.errorKind,'query_cost_exceeded');
});
test('partial diagnosis lists actual failed parts and their causes',()=>{
  const failure={code:'partial_result',safe_reason:'Belum lengkap',parts:[{id:'servis',title:'Jasa Servis',failure:{...cost,code:'query_timeout',safe_reason:'Query dihentikan karena melewati batas waktu eksekusi.'}}]};
  const d=diagnoseAuditError('ditolak verifier',{ai_json_filter:{failure}});
  assert.match(d.type,/Parsial/);assert.equal(d.tabs[0].title,'Jasa Servis');assert.match(d.tabs[0].description,/waktu eksekusi/);
});
