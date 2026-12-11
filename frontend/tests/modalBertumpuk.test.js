import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

// Pemilih data (PemilihData) dibuka di atas formulir modal. Dua syarat agar
// itu bekerja:
// 1. ModalFrame dirender lewat portal ke body. Panel modal memakai transform
//    untuk animasi, dan transform mengurung elemen `fixed` di dalamnya, sehingga
//    pemilih yang bersarang tidak terlihat menutupi layar.
// 2. Escape hanya menutup modal teratas. Semua modal mendengar keydown di
//    window; tanpa tumpukan, Escape di pemilih ikut menutup formulirnya.
const AKAR = join(dirname(fileURLToPath(import.meta.url)), '..', 'src');
const isi = readFileSync(join(AKAR, 'components/Admin/common/ModalFrame.jsx'), 'utf8');

test('ModalFrame dirender lewat portal ke document.body', () => {
  assert.match(isi, /import \{ createPortal \} from 'react-dom'/);
  assert.match(isi, /return createPortal\(/);
  // Bawaannya body. Bila ada <dialog> bawaan yang terbuka (lapisan teratas browser),
  // modal masuk ke dialog teratas itu; tanpa itu ia tertutup dan tidak bisa diklik.
  assert.match(isi, /const wadah = \[\.\.\.document\.querySelectorAll\('dialog\[open\]'\)\]\.pop\(\) \|\| document\.body;/);
  assert.match(isi, /wadah,\s*\n?\s*\);/);
});

test('Escape hanya ditangani modal teratas di tumpukan', () => {
  assert.match(isi, /tumpukan\.push\(/);
  assert.match(isi, /tumpukan\[tumpukan\.length - 1\] !== token\.current/);
});

test('Escape ditangani di fase capture dan ditandai defaultPrevented', () => {
  // useAdminShortcuts mendengar di document dan melewati event defaultPrevented.
  assert.match(isi, /window\.addEventListener\('keydown', onKey, true\)/);
  assert.match(isi, /event\.preventDefault\(\);/);
});
