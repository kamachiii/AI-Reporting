import test from 'node:test';
import assert from 'node:assert/strict';
import { idPercakapanDariEvent } from '../src/utils/activeConversation.js';

test('id percakapan dibaca dari event percakapan yang valid', () => {
  assert.equal(idPercakapanDariEvent({ jenis: 'percakapan', conversation_id: 42 }), 42);
});

test('event lain, id kosong, atau id tidak valid diabaikan', () => {
  assert.equal(idPercakapanDariEvent({ jenis: 'status', conversation_id: 42 }), null);
  assert.equal(idPercakapanDariEvent({ jenis: 'percakapan' }), null);
  assert.equal(idPercakapanDariEvent({ jenis: 'percakapan', conversation_id: 0 }), null);
  assert.equal(idPercakapanDariEvent({ jenis: 'percakapan', conversation_id: '42' }), null);
  assert.equal(idPercakapanDariEvent({ jenis: 'percakapan', conversation_id: 1.5 }), null);
  assert.equal(idPercakapanDariEvent(null), null);
  assert.equal(idPercakapanDariEvent(undefined), null);
});
