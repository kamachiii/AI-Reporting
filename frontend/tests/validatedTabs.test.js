import test from 'node:test';
import assert from 'node:assert/strict';
import { validatedTabs } from '../src/utils/validatedTabs.js';

test('tab kosong yang sah tetap tampil bersama tab berisi data', () => {
  const empty = { id: 'service', columns: ['month', 'visits'], rows: [], row_count: 0 };
  const filled = { id: 'sales', columns: ['month', 'units'], rows: [[1,100]], row_count: 1 };
  assert.deepEqual(validatedTabs({ is_multi_tab: true, tabs: [empty, filled] }), [empty, filled]);
});

test('tab gagal dan respons tanpa kontrak tabel tidak dianggap hasil sah', () => {
  const failed = { columns: ['month'], rows: [], error: 'timeout' };
  assert.deepEqual(validatedTabs({ is_multi_tab: true, tabs: [failed, {}] }), []);
  assert.deepEqual(validatedTabs({ tabs: [] }), []);
});
