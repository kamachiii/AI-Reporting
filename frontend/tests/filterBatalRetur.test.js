/**
 * Regresi HIGH-6 (T-6): disclosure filter batal/retur.
 *
 * Dijalankan dengan test runner bawaan Node (tanpa dependency baru):
 *   cd frontend && npm test
 *
 * Catatan: komponen `<CatatanFilterBatalRetur>` hidup di
 * User/jawaban/CatatanPresentasi.jsx (JSX) sehingga tidak diimpor `node --test`; yang
 * diuji di sini adalah kontrak data yang dirender komponen tersebut — status
 * `answer.filter_batal_retur` dari backend -> teks + level catatan.
 */
import test from 'node:test';
import assert from 'node:assert/strict';

import { catatanFilterBatalRetur } from '../src/utils/filterBatalRetur.js';

test('T-6: status "applied" menampilkan catatan bahwa batal/retur dikecualikan', () => {
  const catatan = catatanFilterBatalRetur('applied');
  assert.equal(catatan.level, 'info');
  assert.match(catatan.teks, /sudah mengecualikan transaksi batal\/retur/);
  assert.doesNotMatch(catatan.teks, /mungkin termasuk/);
});

test('T-6: status "missing" menampilkan peringatan, bukan klaim aman', () => {
  const catatan = catatanFilterBatalRetur('missing');
  assert.equal(catatan.level, 'peringatan');
  assert.match(catatan.teks, /mungkin termasuk transaksi batal\/retur/);
  assert.match(catatan.teks, /hati-hati/);
  // Tidak boleh mengklaim sudah mengecualikan saat repair gagal.
  assert.doesNotMatch(catatan.teks, /sudah mengecualikan/);
});

test('T-6: status "user_requested_include" menampilkan disclosure berbeda', () => {
  const catatan = catatanFilterBatalRetur('user_requested_include');
  assert.equal(catatan.level, 'info');
  assert.match(catatan.teks, /Sesuai permintaan/);
  assert.match(catatan.teks, /TERMASUK transaksi batal\/retur/);
  // Ketiga status wajib punya teks yang benar-benar berbeda.
  const teks = ['applied', 'missing', 'user_requested_include']
    .map((s) => catatanFilterBatalRetur(s).teks);
  assert.equal(new Set(teks).size, 3);
});

test('T-6: kueri tanpa tabel transaksi tidak menampilkan catatan apa pun', () => {
  assert.equal(catatanFilterBatalRetur(null), null);
  assert.equal(catatanFilterBatalRetur(undefined), null);
  assert.equal(catatanFilterBatalRetur(''), null);
});

test('T-6: status tak dikenal tidak diklaim sebagai apa pun', () => {
  assert.equal(catatanFilterBatalRetur('entah'), null);
  assert.equal(catatanFilterBatalRetur(123), null);
});
