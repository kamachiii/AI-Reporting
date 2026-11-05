import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const source = readFileSync(
  new URL('../src/components/User/Dashboard/MetricCard.jsx', import.meta.url),
  'utf8',
);

test('dashboard explains omitted role-scoped metrics without claiming missing data', () => {
  assert.match(source, /metrik\?\.alasan === 'di_luar_scope_role'/);
  assert.match(source, /Bagian ini tidak ditampilkan karena berada di luar cakupan akses akun Anda\./);
});

test('dashboard state messages use the darker neutral text token', () => {
  assert.match(source, /<p className="text-xs text-body font-sans max-w-xs">\{pesan\}<\/p>/);
});

test('dashboard distinguishes an unverifiable scope from a missing metric', () => {
  assert.match(source, /metrik\?\.alasan === 'scope_metrik_tidak_dapat_diverifikasi'/);
  assert.match(source, /Bagian ini tidak ditampilkan karena cakupan data belum dapat diverifikasi\./);
  assert.match(source, /Metrik ini tidak tersedia di database cabang ini\./);
});
