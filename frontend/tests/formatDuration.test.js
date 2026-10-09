import test from 'node:test';
import assert from 'node:assert/strict';

import { formatDurationMs } from '../src/utils/formatDuration.js';

test('menampilkan durasi API dalam detik dan menit yang terbaca', () => {
  assert.equal(formatDurationMs(50452), '50,5 detik');
  assert.equal(formatDurationMs(34530), '34,5 detik');
  assert.equal(formatDurationMs(15047.5), '15 detik');
  assert.equal(formatDurationMs(191718), '3 menit 11,7 detik');
});

test('durasi singkat tidak ditampilkan dengan satuan milidetik', () => {
  assert.equal(formatDurationMs(0), '0 detik');
  assert.equal(formatDurationMs(57), '0,1 detik');
  assert.equal(formatDurationMs(4), '< 0,1 detik');
});

test('nilai durasi kosong atau tidak valid menghasilkan null', () => {
  assert.equal(formatDurationMs(null), null);
  assert.equal(formatDurationMs(Number.NaN), null);
  assert.equal(formatDurationMs(-1), null);
});
