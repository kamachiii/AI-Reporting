import test from 'node:test';
import assert from 'node:assert/strict';
import { pilihanKlarifikasi } from '../src/utils/pilihanKlarifikasi.js';

const klarifikasi = (opsi) => ({ conversation_kind: 'clarification', clarification_options: opsi });

test('klarifikasi: pilihan teks dirapikan, duplikat dibuang', () => {
  assert.deepEqual(pilihanKlarifikasi(klarifikasi(['  Laporan  detail ', 'laporan detail', 'Dashboard'])),
    ['Laporan detail', 'Dashboard']);
});

test('maksimal enam pilihan dan nilai bukan teks diabaikan', () => {
  const opsi = ['a', 'b', 'c', 'd', 'e', 'f', 'g'];
  assert.deepEqual(pilihanKlarifikasi(klarifikasi(opsi)), ['a', 'b', 'c', 'd', 'e', 'f']);
  assert.deepEqual(pilihanKlarifikasi(klarifikasi([null, 3, { label: 'x' }, ' '])), []);
});

test('bukan klarifikasi atau tanpa pilihan: tidak ada tombol', () => {
  assert.deepEqual(pilihanKlarifikasi({ conversation_kind: 'data_answer', clarification_options: ['a'] }), []);
  assert.deepEqual(pilihanKlarifikasi({ conversation_kind: 'clarification' }), []);
  assert.deepEqual(pilihanKlarifikasi(null), []);
});
