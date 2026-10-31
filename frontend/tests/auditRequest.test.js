import test from 'node:test';
import assert from 'node:assert/strict';
import {auditRequest} from '../src/utils/auditRequest.js';

test('late response from cancelled scope cannot overwrite the new result',async()=>{
  let resolveOld,oldSignal;const values=[];
  const old=auditRequest(signal=>{oldSignal=signal;return new Promise(resolve=>{resolveOld=resolve;});},value=>values.push(value),()=>assert.fail('old error'));
  await Promise.resolve();old.cancel();
  const next=auditRequest(()=>Promise.resolve('new scope'),value=>values.push(value),()=>assert.fail('new error'));
  await next.done;resolveOld('old scope');await old.done;
  assert.deepEqual(values,['new scope']);assert.equal(oldSignal.aborted,true);
});

test('cancelled errors are ignored; current errors remain explicit failures',async()=>{
  let rejectOld;const errors=[];
  const old=auditRequest(()=>new Promise((_,reject)=>{rejectOld=reject;}),()=>assert.fail('success'),error=>errors.push(error.message));
  await Promise.resolve();old.cancel();rejectOld(new Error('stale'));await old.done;
  const current=auditRequest(()=>Promise.reject(new Error('provider unavailable')),()=>assert.fail('success'),error=>errors.push(error.message));
  await current.done;assert.deepEqual(errors,['provider unavailable']);
});

test('unmount before request starts sends no request',async()=>{
  let calls=0;
  const request=auditRequest(()=>{calls++;},()=>assert.fail('success'),()=>assert.fail('error'));
  request.cancel();await request.done;assert.equal(calls,0);
});
