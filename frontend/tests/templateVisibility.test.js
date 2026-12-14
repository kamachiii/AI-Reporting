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

test('native dialog opens in layout before visible chart effects measure it', () => {
  const source = readFileSync(new URL('../src/components/User/WorkspaceModal.jsx', import.meta.url), 'utf8');
  assert.match(source, /useLayoutEffect\(\(\) => \{\s*const element = dialog\.current;/);
  // Pembukaan tetap di layout effect (grafik mengukur induknya saat efek), tetapi
  // bentuknya kini bertingkat karena penutupan ditunda untuk animasi keluar.
  // showModal boleh berada di blok karena sesudahnya fokus awal dipindah ke judul.
  assert.match(source, /if \(open\) \{[\s\S]{0,160}?if \(!element\.open\) \{?\s*element\.showModal\(\);/);
});
