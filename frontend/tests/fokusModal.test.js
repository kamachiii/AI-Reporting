import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { bolehKembalikanFokus, elemenFokus, fokusAwal, tujuanTab } from '../src/utils/fokusModal.js';

// Review 3.11 (CR-M19): fokus terkurung di dialog modal dan kembali ke pemicu saat ditutup.

function el(nama, { tabIndex = 0, hidden = false, attrs = {}, terpasang = true, kotak = 1 } = {}) {
  return {
    nama, tabIndex, hidden, isConnected: terpasang,
    getAttribute: (k) => attrs[k] ?? null,
    hasAttribute: (k) => k in attrs,
    getClientRects: () => Array.from({ length: kotak }),
    focus() {},
  };
}

function panel(anak) {
  return {
    querySelectorAll: () => anak,
    contains: (x) => anak.includes(x),
    focus() {},
  };
}

test('elemen fokus melewati tabindex negatif, tersembunyi, dan yang tidak tampil', () => {
  const tombol = el('simpan');
  const daftar = elemenFokus(panel([
    el('a', { tabIndex: -1 }), tombol, el('b', { hidden: true }),
    el('c', { attrs: { 'aria-hidden': 'true' } }), el('d', { kotak: 0 }),
  ]));
  assert.deepEqual(daftar.map((x) => x.nama), ['simpan']);
});

test('fokus awal: data-autofocus didahulukan, lalu elemen pertama, lalu panel', () => {
  const nama = el('nama', { attrs: { 'data-autofocus': '' } });
  assert.equal(fokusAwal(panel([el('tutup'), nama])), nama);
  const tutup = el('tutup');
  assert.equal(fokusAwal(panel([tutup, el('simpan')])), tutup);
  const kosong = panel([]);
  assert.equal(fokusAwal(kosong), kosong);
});

test('Tab terkurung: dari elemen terakhir kembali ke pertama, Shift+Tab sebaliknya', () => {
  const [a, b, c] = [el('a'), el('b'), el('c')];
  const daftar = [a, b, c];
  assert.equal(tujuanTab(daftar, c, false), a);
  assert.equal(tujuanTab(daftar, a, true), c);
  assert.equal(tujuanTab(daftar, b, false), null); // di tengah: browser yang memindahkan
  // Fokus di luar dialog (mis. di body) ditarik masuk.
  assert.equal(tujuanTab(daftar, el('luar'), false), a);
  assert.equal(tujuanTab(daftar, el('luar'), true), c);
  assert.equal(tujuanTab([], null, false), 'panel');
});

test('fokus kembali ke pemicu hanya bila pemicu masih terpasang dan fokus tidak pindah ke luar dialog', () => {
  const pemicu = el('tombol buka');
  const isi = el('input');
  const p = panel([isi]);
  const body = el('body');
  assert.equal(bolehKembalikanFokus(pemicu, isi, p, body), true);
  assert.equal(bolehKembalikanFokus(pemicu, body, p, body), true);
  assert.equal(bolehKembalikanFokus(pemicu, null, p, body), true);
  assert.equal(bolehKembalikanFokus(pemicu, el('tempat lain'), p, body), false);
  assert.equal(bolehKembalikanFokus(el('dihapus', { terpasang: false }), isi, p, body), false);
  assert.equal(bolehKembalikanFokus(null, isi, p, body), false);
});

test('ModalFrame memasang fokus awal, kurungan Tab di modal teratas, dan pengembalian fokus', () => {
  const akar = join(dirname(fileURLToPath(import.meta.url)), '..', 'src');
  const isi = readFileSync(join(akar, 'components/Admin/common/ModalFrame.jsx'), 'utf8');
  assert.match(isi, /pemicu\.current = document\.activeElement/);
  assert.match(isi, /fokusAwal\(panel\.current\)/);
  assert.match(isi, /event\.key === 'Tab'/);
  // Pemeriksaan modal teratas terjadi sebelum Tab ditangani, jadi modal di bawah pemilih tidak ikut mengurung.
  assert.ok(isi.indexOf('tumpukan[tumpukan.length - 1] !== token.current') < isi.indexOf("event.key === 'Tab'"));
  assert.match(isi, /bolehKembalikanFokus\(/);
  assert.match(isi, /tabIndex=\{-1\}/);
});
