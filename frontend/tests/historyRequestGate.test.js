import test from 'node:test';
import assert from 'node:assert/strict';
import { createHistoryRequestGate } from '../src/utils/historyRequestGate.js';

test('late history response cannot replace a newer selection or clear its loading state', () => {
  const gate = createHistoryRequestGate();
  const old = gate.begin();
  const latest = gate.begin();
  assert.equal(gate.isCurrent(old), false);
  assert.equal(gate.finish(old), false);
  assert.equal(gate.isPending(), true);
  assert.equal(gate.isCurrent(latest), true);
  assert.equal(gate.finish(latest), true);
  assert.equal(gate.isPending(), false);
});

test('new chat invalidates pending history and permits a new question', () => {
  const gate = createHistoryRequestGate();
  const old = gate.begin();
  assert.equal(gate.isPending(), true);
  gate.cancel();
  assert.equal(gate.isCurrent(old), false);
  assert.equal(gate.finish(old), false);
  assert.equal(gate.isPending(), false);
});
