import test from 'node:test';
import assert from 'node:assert/strict';
import { createResourceStore, requireList, connectionStatuses, selectedConnectionReady } from '../src/utils/resourceStore.js';

test('initial failure is an error, never a successful empty catalog', async () => {
  const store = createResourceStore(async () => { throw new Error('unavailable'); });
  await store.load();
  assert.equal(store.getSnapshot().data, null);
  assert.equal(store.getSnapshot().error.message, 'unavailable');
  assert.equal(store.getSnapshot().loading, false);
});

test('empty catalog is valid; failed refresh preserves the last successful data', async () => {
  let fail = false;
  const store = createResourceStore(async () => { if (fail) throw new Error('offline'); return []; });
  await store.load();
  const data = store.getSnapshot().data;
  assert.deepEqual(data, []);
  fail = true;
  await store.load();
  assert.equal(store.getSnapshot().data, data);
  assert.equal(store.getSnapshot().error.message, 'offline');
  assert.equal(store.getSnapshot().loading, false);
});

test('newest refresh wins even when the transport ignores cancellation', async () => {
  const pending = [];
  const store = createResourceStore(signal => new Promise(resolve => pending.push({signal, resolve})));
  const old = store.load(); await Promise.resolve();
  const current = store.load(); await Promise.resolve();
  assert.equal(pending[0].signal.aborted, true);
  pending[1].resolve(['current']); await current;
  pending[0].resolve(['old']); await old;
  assert.deepEqual(store.getSnapshot().data, ['current']);
});

test('unmount and strict effect cleanup cancel work before requests or notifications', async () => {
  let calls = 0, notices = 0;
  const store = createResourceStore(async () => { calls++; return ['ready']; });
  const unsubscribe = store.subscribe(() => notices++);
  const old = store.load(); store.cancel(); unsubscribe();
  await old;
  assert.equal(calls, 0);
  const noticeCount = notices;
  await store.load();
  assert.equal(calls, 1);
  assert.equal(notices, noticeCount);
  assert.deepEqual(store.getSnapshot().data, ['ready']);
});

test('malformed responses are failures; unknown connection status is not disconnected', () => {
  for (const value of [null, undefined, {}, '']) assert.throws(() => requireList(value));
  assert.deepEqual(requireList([]), []);
  assert.deepEqual(connectionStatuses([{id:1}, {id:2}], {'1':{status:'connected'}}, false), {
    1:{status:'connected'}, 2:{status:'unknown'},
  });
  assert.equal(connectionStatuses([{id:1}], null, true)['1'].status, 'checking');
  assert.equal(connectionStatuses([{id:1}], null, false)['1'].status, 'unknown');
});

test('a remembered database ID cannot be saved before it exists in the loaded catalog', () => {
  assert.equal(selectedConnectionReady([], 7), false);
  assert.equal(selectedConnectionReady([{id:8}], 7), false);
  assert.equal(selectedConnectionReady([{id:7}], null), false);
  assert.equal(selectedConnectionReady([{id:7}], '7'), true);
});
