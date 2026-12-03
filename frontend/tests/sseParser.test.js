import test from 'node:test';
import assert from 'node:assert/strict';
import {buatParserSse} from '../src/utils/sseParser.js';

const semua = (potongan) => {
  const parser = buatParserSse();
  return [...potongan.flatMap((p) => parser.dorong(p)), ...parser.akhiri()];
};

test('event LF biasa dan potongan terbelah di tengah', () => {
  assert.deepEqual(semua(['data: {"a":1}\n\ndata: {"b"', ':2}\n\n']), ['{"a":1}', '{"b":2}']);
});

test('CRLF dan CR sebagai pemisah baris', () => {
  assert.deepEqual(semua(['data: x\r\n\r\ndata: y\r\rdata: z\n\n']), ['x', 'y', 'z']);
});

test('CRLF terbelah di batas potongan tidak membuat event kosong ganda', () => {
  assert.deepEqual(semua(['data: x\r', '\n\r', '\ndata: y\r\n\r\n']), ['x', 'y']);
});

test('beberapa baris data digabung dengan LF', () => {
  assert.deepEqual(semua(['data: baris1\ndata: baris2\n\n']), ['baris1\nbaris2']);
});

test('tanpa spasi setelah titik dua, komentar, dan field lain diabaikan', () => {
  assert.deepEqual(semua([': ping\nevent: x\nid: 3\ndata:{"k":1}\n\n']), ['{"k":1}']);
});

test('event terakhir tanpa baris kosong penutup tetap dikirim saat stream selesai', () => {
  assert.deepEqual(semua(['data: a\n\ndata: akhir']), ['a', 'akhir']);
  assert.deepEqual(semua(['data: akhir\r']), ['akhir']);
});

test('blok tanpa data tidak menghasilkan event', () => {
  assert.deepEqual(semua([': keepalive\n\n\n\n']), []);
});
