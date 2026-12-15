import test from 'node:test';
import assert from 'node:assert/strict';
import {
  nilaiFormKosong,
  nilaiFormDariItem,
  urutBerikut,
  urutkanItemKb,
  galatFormKb,
  payloadItemKb,
  rentangHalaman,
} from '../src/utils/globalKb.js';

test('form kosong berjenis teks dan tiap pemanggilan mengembalikan objek baru', () => {
  assert.deepEqual(nilaiFormKosong(), { kind: 'text', content: '', question: '', sql_example: '' });
  assert.notEqual(nilaiFormKosong(), nilaiFormKosong());
});

test('form dari item mengganti kolom kosong atau hilang dengan string kosong dan jenis bawaan teks', () => {
  assert.deepEqual(nilaiFormDariItem({ id: 4, content: 'Aturan', question: null }), {
    kind: 'text',
    content: 'Aturan',
    question: '',
    sql_example: '',
  });
  assert.deepEqual(
    nilaiFormDariItem({ kind: 'example', content: 'c', question: 'q', sql_example: 'SELECT 1' }),
    { kind: 'example', content: 'c', question: 'q', sql_example: 'SELECT 1' },
  );
});

test('klik kolom: kolom baru naik, kolom naik jadi turun, kolom turun kembali naik', () => {
  assert.deepEqual(urutBerikut({ key: 'id', direction: 'desc' }, 'content'), { key: 'content', direction: 'asc' });
  assert.deepEqual(urutBerikut({ key: 'content', direction: 'asc' }, 'content'), { key: 'content', direction: 'desc' });
  assert.deepEqual(urutBerikut({ key: 'content', direction: 'desc' }, 'content'), { key: 'content', direction: 'asc' });
  assert.deepEqual(urutBerikut({ key: 'id', direction: 'desc' }, 'id'), { key: 'id', direction: 'asc' });
});

test('urutan id memakai angka, bukan teks, dan tidak mengubah daftar asal', () => {
  const items = [{ id: 10 }, { id: 9 }, { id: '100' }, { id: null }];
  const salinan = JSON.stringify(items);
  assert.deepEqual(urutkanItemKb(items, { key: 'id', direction: 'asc' }).map((i) => i.id), [null, 9, 10, '100']);
  assert.deepEqual(urutkanItemKb(items, { key: 'id', direction: 'desc' }).map((i) => i.id), ['100', 10, 9, null]);
  assert.equal(JSON.stringify(items), salinan);
});

test('urutan teks tidak membedakan huruf besar dan kecil, nilai kosong dianggap string kosong', () => {
  const items = [{ id: 1, content: 'beta' }, { id: 2, content: 'Alfa' }, { id: 3 }, { id: 4, content: 'CHARLIE' }];
  assert.deepEqual(urutkanItemKb(items, { key: 'content', direction: 'asc' }).map((i) => i.id), [3, 2, 1, 4]);
  assert.deepEqual(urutkanItemKb(items, { key: 'content', direction: 'desc' }).map((i) => i.id), [4, 1, 2, 3]);
});

test('galat form: konten kosong dulu, lalu pertanyaan dan SQL hanya untuk jenis example', () => {
  assert.equal(galatFormKb({ kind: 'text', content: '   ', question: '', sql_example: '' }), 'Konten tidak boleh kosong');
  assert.equal(galatFormKb({ kind: 'text', content: 'ok', question: '', sql_example: '' }), null);
  assert.equal(
    galatFormKb({ kind: 'example', content: 'ok', question: ' ', sql_example: 'SELECT 1' }),
    'Pertanyaan wajib diisi untuk jenis Example',
  );
  assert.equal(
    galatFormKb({ kind: 'example', content: 'ok', question: 'q', sql_example: ' ' }),
    'Contoh SQL wajib diisi untuk jenis Example',
  );
  assert.equal(galatFormKb({ kind: 'example', content: '', question: '', sql_example: '' }), 'Konten tidak boleh kosong');
  assert.equal(galatFormKb({ kind: 'example', content: 'ok', question: 'q', sql_example: 's' }), null);
});

test('payload memangkas spasi dan membuang pertanyaan serta SQL untuk jenis teks', () => {
  assert.deepEqual(payloadItemKb({ kind: 'text', content: ' Aturan ', question: 'sisa', sql_example: 'sisa' }), {
    kind: 'text',
    content: 'Aturan',
    question: null,
    sql_example: null,
  });
  assert.deepEqual(payloadItemKb({ kind: 'example', content: ' c ', question: ' q ', sql_example: ' SELECT 1 ' }), {
    kind: 'example',
    content: 'c',
    question: 'q',
    sql_example: 'SELECT 1',
  });
});

test('rentang halaman: kosong, halaman tengah, halaman terakhir yang tidak penuh', () => {
  assert.deepEqual(rentangHalaman(1, 0, 15), { dari: 0, sampai: 0, totalHalaman: 1 });
  assert.deepEqual(rentangHalaman(2, 40, 15), { dari: 16, sampai: 30, totalHalaman: 3 });
  assert.deepEqual(rentangHalaman(3, 40, 15), { dari: 31, sampai: 40, totalHalaman: 3 });
  assert.deepEqual(rentangHalaman(1, 15, 15), { dari: 1, sampai: 15, totalHalaman: 1 });
});
