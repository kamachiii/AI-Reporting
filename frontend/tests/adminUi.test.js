import test from 'node:test';
import assert from 'node:assert/strict';

import { segmenJeda, namaEngine } from '../src/utils/teksAdmin.js';
import { kelasPil, kelasTab } from '../src/components/ui/gaya.js';
import { formatBiaya } from '../src/utils/aiQuotaFormat.js';

test('pengenal teknis dipecah hanya setelah _ . - : /', () => {
  assert.deepEqual(segmenJeda('backup_demo_otobitzcloud'), ['backup_', 'demo_', 'otobitzcloud']);
  assert.deepEqual(segmenJeda('103.179.57.59:5432'), ['103.', '179.', '57.', '59:', '5432']);
  assert.equal(segmenJeda('OtoBITz').join(''), 'OtoBITz');
  assert.deepEqual(segmenJeda(''), []);
  assert.deepEqual(segmenJeda(null), []);
});

test('nama engine sama di semua halaman, bawaan PostgreSQL', () => {
  assert.equal(namaEngine('sqlserver'), 'SQL Server');
  assert.equal(namaEngine(''), 'PostgreSQL');
  assert.equal(namaEngine('oracle'), 'oracle');
});

test('biaya memakai format Indonesia tanpa pembulatan', () => {
  assert.equal(formatBiaya('2.4168532181', 'USD'), 'USD 2,4168532181');
  assert.equal(formatBiaya('1234.5', 'USD'), 'USD 1.234,50');
  assert.equal(formatBiaya('3', 'IDR'), 'IDR 3');
  assert.equal(formatBiaya('', 'USD'), null);
});

test('pil dan tab aktif dibedakan dari yang tidak aktif', () => {
  assert.notEqual(kelasPil(true), kelasPil(false));
  assert.match(kelasTab(true), /border-primary/);
  assert.match(kelasTab(false), /border-transparent/);
});
