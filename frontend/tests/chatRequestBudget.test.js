import test from 'node:test';
import assert from 'node:assert/strict';
import {clientBudgetMs,DEFAULT_CHAT_BUDGET,withChatBudget} from '../src/utils/chatRequestBudget.js';

test('client uses server budget plus transport grace',()=>{
  assert.equal(clientBudgetMs(DEFAULT_CHAT_BUDGET),330000);
  assert.equal(clientBudgetMs({request_timeout_seconds:600,client_timeout_seconds:630}),630000);
  for(const config of [{request_timeout_seconds:0,client_timeout_seconds:30},{request_timeout_seconds:300,client_timeout_seconds:180}])assert.throws(()=>clientBudgetMs(config));
});
test('success preserves result and clears deadline timer',async()=>{
  let cleared=false;
  const value=await withChatBudget(async()=>DEFAULT_CHAT_BUDGET,async(signal,ms)=>{assert.equal(ms,330000);assert.equal(signal.aborted,false);return 7;},{setTimer:()=>1,clearTimer:()=>{cleared=true;}});
  assert.equal(value,7);assert.ok(cleared);
});
test('deadline aborts active request and cannot trigger automatic REST fallback',async()=>{
  let cancelled=false;
  await assert.rejects(withChatBudget(async()=>DEFAULT_CHAT_BUDGET,signal=>new Promise(()=>{signal.addEventListener('abort',()=>{cancelled=true;});}),
    {setTimer:fn=>{queueMicrotask(fn);return 1;},clearTimer:()=>{}}),e=>e.response.status===504&&e.safeFallback===false);
  assert.ok(cancelled);
});
test('navigation abort propagates to the active transport',async()=>{
  const controller=new AbortController();let cancelled=false;
  await assert.rejects(withChatBudget(async()=>DEFAULT_CHAT_BUDGET,signal=>new Promise(()=>{signal.addEventListener('abort',()=>{cancelled=true;});queueMicrotask(()=>controller.abort());}),{signal:controller.signal}),e=>e.response.status===499);
  assert.ok(cancelled);
});
