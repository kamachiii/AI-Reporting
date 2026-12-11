import test from 'node:test';
import assert from 'node:assert/strict';
import { judulInsiden } from '../src/utils/errorIncident.js';

test('judul insiden memakai label kode sebab yang dikenal', () => {
  assert.equal(judulInsiden({ reason_code: 'access_denied', summary: 'Kegagalan aplikasi perlu ditinjau.' }), 'Akses Data Ditolak');
});

test('kode yang belum dikenal dibaca apa adanya', () => {
  assert.equal(judulInsiden({ reason_code: 'query_check_failed' }), 'Query check failed');
});

test('tanpa kode, judul jatuh ke ringkasan', () => {
  assert.equal(judulInsiden({ summary: 'Kegagalan aplikasi perlu ditinjau.' }), 'Kegagalan aplikasi perlu ditinjau.');
  assert.equal(judulInsiden(null), 'Kegagalan aplikasi');
});
