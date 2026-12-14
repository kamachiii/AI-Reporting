import test from 'node:test';
import assert from 'node:assert/strict';
import { layananAiBermasalah, kegagalanProvider } from '../src/utils/layananAi.js';

test('hanya pernyataan eksplisit bermasalah=true yang memunculkan peringatan', () => {
  assert.equal(layananAiBermasalah({ bermasalah: true, terakhir: '2026-12-14T08:00:00+00:00' }), true);
  assert.equal(layananAiBermasalah({ bermasalah: false, terakhir: null }), false);
  assert.equal(layananAiBermasalah({ bermasalah: 'true' }), false);
  assert.equal(layananAiBermasalah({}), false);
  assert.equal(layananAiBermasalah(null), false);
  assert.equal(layananAiBermasalah(undefined), false);
});

test('kegagalan provider dikenali dari kode kegagalan', () => {
  assert.equal(kegagalanProvider({ code: 'provider_failure' }), true);
  assert.equal(kegagalanProvider({ code: 'query_check_failed' }), false);
  assert.equal(kegagalanProvider(null), false);
});
