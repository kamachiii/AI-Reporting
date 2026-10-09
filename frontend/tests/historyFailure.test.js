import test from 'node:test';
import assert from 'node:assert/strict';
import { historyFailureMessage } from '../src/utils/historyFailure.js';

test('failed request history is an error, never a successful empty dataset', () => {
  const message = historyFailureMessage({source:'vanna_error',question:'perbulan',
    ringkasan:'Permintaan belum berhasil diproses.',error_kind:'provider',
    request_context:{resolved_question:'mekanik terbaik 2024 pendapatan jasa'},sql:'secret SQL'},'h-1','now');
  assert.equal(message.status,'error');
  assert.equal(message.errorKind,'provider');
  assert.equal(message.question,'perbulan');
  assert.equal(message.text,'Permintaan belum berhasil diproses.');
  assert.equal(message.answer,undefined);
  assert.equal(JSON.stringify(message).includes('secret SQL'),false);
});

test('older normal responses retain their existing history reader', () => {
  assert.equal(historyFailureMessage({source:'vanna',rows:[]},'h-2','now'),null);
});
