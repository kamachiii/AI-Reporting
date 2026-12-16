import test from 'node:test';
import assert from 'node:assert/strict';
import { layananAiBermasalah, layananAiPulih, kegagalanProvider } from '../src/utils/layananAi.js';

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

test('pulih hanya bila server menyatakan bermasalah:false secara eksplisit', () => {
  assert.equal(layananAiPulih({ bermasalah: false, terakhir: null }), true);
  assert.equal(layananAiPulih({ bermasalah: true }), false);
  assert.equal(layananAiPulih({}), false);
  assert.equal(layananAiPulih({ bermasalah: 'false' }), false);
  assert.equal(layananAiPulih(null), false);
  assert.equal(layananAiPulih(undefined), false);
});
