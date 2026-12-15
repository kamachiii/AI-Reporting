import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';

test('a historical audit badge never promises that all data is 100% correct', () => {
  const source = fs.readFileSync(new URL('../src/components/User/jawaban/KartuPercakapan.jsx', import.meta.url), 'utf8');
  assert.ok(!source.includes('Terverifikasi 100% Riil'));
  assert.ok(source.includes('Pemeriksaan tercatat'));
});
