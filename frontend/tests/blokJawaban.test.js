import test from 'node:test';
import assert from 'node:assert/strict';

import { blokSebagaiJawaban, labelJenisBlok, punyaBlok } from '../src/utils/blokJawaban.js';

const blok = (id, type = 'result') => ({
  id, type, title: `Judul ${id}`, columns: ['bulan', 'unit'], rows: [[1, 10]], row_count: 1,
  sql: 'SELECT 1', column_metadata: { unit: { kind: 'quantity' } }, ringkasan: `Ringkasan ${id}`,
});
const jawaban = {
  is_multi_block: true, blocks: [blok('b1'), blok('b2'), blok('b3', 'comparison')],
  columns: ['x'], rows: [[9]], ringkasan: 'Pembuka', query_id: 7, conversation_id: 3,
  tabs: [{ id: 't' }], is_multi_tab: true,
};

test('mengenali respons beberapa blok yang utuh saja', () => {
  assert.equal(punyaBlok(jawaban), true);
  assert.equal(punyaBlok({ ...jawaban, is_multi_block: false }), false);
  assert.equal(punyaBlok({ ...jawaban, blocks: [blok('b1')] }), false);
  assert.equal(punyaBlok({ ...jawaban, blocks: [blok('b1'), { id: 'b2' }] }), false);
  assert.equal(punyaBlok(null), false);
});

test('blok menjadi jawaban bergaya lama tanpa daftar blok atau tab induk', () => {
  const a = blokSebagaiJawaban(jawaban.blocks[1], jawaban);
  assert.equal(a.id, 'b2');
  assert.equal(a.title, 'Judul b2');
  assert.deepEqual(a.columns, ['bulan', 'unit']);
  assert.deepEqual(a.rows, [[1, 10]]);
  assert.equal(a.ringkasan, 'Ringkasan b2');
  assert.equal(a.blocks, undefined);
  assert.equal(a.tabs, undefined);
  assert.equal(a.is_multi_block, undefined);
  assert.equal(a.query_id, 7);
  assert.equal(a.conversation_id, 3);
});

test('blok perbandingan ditandai dan SQL kosong tidak bocor sebagai undefined', () => {
  const banding = { ...blok('b3', 'comparison'), sql: null };
  const a = blokSebagaiJawaban(banding, jawaban);
  assert.equal(a.is_comparison, true);
  assert.equal(a.sql, '');
  assert.equal(labelJenisBlok(banding), 'Perbandingan');
  assert.equal(labelJenisBlok(blok('b1')), 'Hasil');
});
