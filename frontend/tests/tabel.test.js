import test from 'node:test';
import assert from 'node:assert/strict';

import { bandingkan, ubahUrutan, urutkan, cocokCari, posisiMenu } from '../src/utils/tabel.js';

test('bandingkan: teks tanpa beda huruf, angka numerik, boolean sebagai angka, kosong di awal', () => {
  assert.equal(bandingkan('abc', 'ABD') < 0, true);
  assert.equal(bandingkan('Budi', 'budi'), 0);
  assert.equal(bandingkan(2, 10) < 0, true); // bukan urutan teks "10" < "2"
  assert.equal(bandingkan(true, false) > 0, true);
  assert.equal(bandingkan(null, 'a') < 0, true);
  assert.equal(bandingkan(undefined, ''), 0);
});

test('ubahUrutan: kolom baru naik, kolom sama berbalik, kolom turun kembali naik', () => {
  const awal = { key: 'code', direction: 'asc' };
  assert.deepEqual(ubahUrutan(awal, 'name'), { key: 'name', direction: 'asc' });
  assert.deepEqual(ubahUrutan(awal, 'code'), { key: 'code', direction: 'desc' });
  assert.deepEqual(ubahUrutan({ key: 'code', direction: 'desc' }, 'code'), { key: 'code', direction: 'asc' });
});

test('urutkan: tidak mengubah daftar asal, mendukung turun dan akses kolom turunan', () => {
  const data = [{ id: 1, n: 'b', aktif: true }, { id: 2, n: 'A', aktif: false }, { id: 3, n: 'c', aktif: true }];
  const salinan = [...data];
  assert.deepEqual(urutkan(data, { key: 'n', direction: 'asc' }).map((x) => x.id), [2, 1, 3]);
  assert.deepEqual(urutkan(data, { key: 'n', direction: 'desc' }).map((x) => x.id), [3, 1, 2]);
  assert.deepEqual(data, salinan);
  const akses = { status: (x) => (x.aktif ? 1 : 0) };
  assert.deepEqual(urutkan(data, { key: 'status', direction: 'asc' }, akses).map((x) => x.id), [2, 1, 3]);
});

test('urutkan: baris bernilai sama tetap pada urutan semula (stabil)', () => {
  const data = [{ id: 1, k: 'x' }, { id: 2, k: 'x' }, { id: 3, k: 'x' }];
  assert.deepEqual(urutkan(data, { key: 'k', direction: 'asc' }).map((x) => x.id), [1, 2, 3]);
});

test('cocokCari: kata kunci kosong cocok semua; nilai kosong diabaikan', () => {
  assert.equal(cocokCari('', ['a']), true);
  assert.equal(cocokCari('  ', []), true);
  assert.equal(cocokCari('tst', ['Cabang TST_01', null]), true);
  assert.equal(cocokCari('zzz', ['a', undefined, 5]), false);
  assert.equal(cocokCari('5', [5]), true);
});

test('posisiMenu: di bawah tombol, rapat kanan, membuka ke atas bila tidak muat', () => {
  const layar = { lebar: 1000, tinggi: 800 };
  const rect = { top: 100, bottom: 130, right: 500 };
  assert.deepEqual(posisiMenu({ rect, lebarMenu: 176, tinggiMenu: 104, layar }), { top: 132, left: 324 });
  const bawah = { top: 740, bottom: 770, right: 500 };
  assert.equal(posisiMenu({ rect: bawah, lebarMenu: 176, tinggiMenu: 104, layar }).top, 740 - 104 - 2);
  const kiri = { top: 100, bottom: 130, right: 50 };
  assert.equal(posisiMenu({ rect: kiri, lebarMenu: 176, tinggiMenu: 104, layar }).left, 8);
  const kanan = { top: 100, bottom: 130, right: 990 };
  assert.equal(posisiMenu({ rect: kanan, lebarMenu: 176, tinggiMenu: 104, layar }).left, 990 - 176);
});
