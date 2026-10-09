import test from 'node:test';
import assert from 'node:assert/strict';
import {historyScrollTarget} from '../src/utils/historyScroll.js';
test('history anchor is independent of native automatic anchoring',()=>{
  const target=historyScrollTarget(200,1000,1400);
  assert.equal(target,600);
  assert.notEqual(target,600+400); // Native anchoring already restored 600.
  assert.equal(historyScrollTarget(0,1000,980),0);
  assert.equal(historyScrollTarget(20.5,1000,1400),420.5);
});
