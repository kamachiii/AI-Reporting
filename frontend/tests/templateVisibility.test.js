import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { Activity } from 'react';

test('collapsed result sections pause hidden effects without discarding their state', () => {
  const source = readFileSync(new URL('../src/components/User/TemplateResults.jsx', import.meta.url), 'utf8');
  assert.ok(Activity);
  // Hasil kini satu laporan utuh; bagian yang dilipat memakai Activity, bukan dilepas dari pohon.
  assert.match(source, /<Activity mode=\{terbuka\s*\?\s*'visible'\s*:\s*'hidden'\}/);
  assert.match(source, /aria-expanded=\{terbuka\}/);
  assert.doesNotMatch(source, /<section hidden=/);
});

test('modal content pauses hidden subscriptions while the batch controller stays mounted', () => {
  const modal = readFileSync(new URL('../src/components/User/WorkspaceModal.jsx', import.meta.url), 'utf8');
  const templates = readFileSync(new URL('../src/components/User/QuestionTemplates.jsx', import.meta.url), 'utf8');
  assert.match(modal, /<Activity mode=\{open\s*\?\s*'visible'\s*:\s*'hidden'\}>\{children\}<\/Activity>/);
  assert.match(templates, /for \(let index=0;index<current\.items\.length/);
  assert.doesNotMatch(templates, /if\s*\(!open\)\s*return\s+null/);
});

test('workspace modal stays mounted (hidden) through ModalFrame and focuses its heading on open', () => {
  const source = readFileSync(new URL('../src/components/User/WorkspaceModal.jsx', import.meta.url), 'utf8');
  // Isi tetap terpasang saat tertutup (pertahankan) agar keadaan formulir dan langganan data tidak hilang;
  // fokus awal ke judul supaya tombol tutup tidak menampilkan cincin fokus saat dibuka.
  assert.match(source, /<ModalFrame[^>]*\bpertahankan\b/);
  assert.match(source, /fokusAwal="\[data-judul-modal\]"/);
  assert.match(source, /<h2 data-judul-modal tabIndex=\{-1\}/);
  assert.doesNotMatch(source, /<dialog|showModal/);
});
