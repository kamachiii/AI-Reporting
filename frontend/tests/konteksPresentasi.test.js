/**
 * Regresi MEDIUM-4 (T-13) Item 3 & 4 — transparency kartu jawaban:
 * echo modifikasi SQL (`modifikasi_diterapkan`) + disclosure column drift
 * (`kolom_berubah`).
 *
 * Dijalankan dengan test runner bawaan Node (tanpa dependency baru):
 *   cd frontend && npm test
 *
 * Catatan: komponen `<KonteksPresentasi>` hidup di User/jawaban/CatatanPresentasi.jsx
 * (JSX) sehingga tidak diimpor `node --test`; yang diuji di sini adalah
 * kontrak data yang dirender komponen tersebut lewat
 * `src/utils/konteksPresentasi.js`.
 */
import test from 'node:test';
import assert from 'node:assert/strict';

import {
  barisModifikasi,
  barisKolomBerubah,
  barisTransparency,
  adaTransparency,
} from '../src/utils/konteksPresentasi.js';

test('T-13 Item 3: modifikasi_diterapkan di-echo sebagai baris info', () => {
  const baris = barisModifikasi([
    'Diurutkan: tanggal ASC (sebelumnya tanpa ORDER BY)',
    'Dibatasi: LIMIT 10',
  ]);
  assert.equal(baris.length, 2);
  assert.equal(baris[0].level, 'info');
  assert.equal(baris[0].jenis, 'modifikasi');
  assert.match(baris[0].teks, /Diurutkan: tanggal ASC/);
  assert.match(baris[1].teks, /Dibatasi: LIMIT 10/);
});

test('T-13 Item 3: tanpa modifikasi -> tidak ada baris yang dirender', () => {
  assert.deepEqual(barisModifikasi(undefined), []);
  assert.deepEqual(barisModifikasi(null), []);
  assert.deepEqual(barisModifikasi([]), []);
  // Entri kosong/bukan string tidak boleh jadi baris kosong di UI.
  assert.deepEqual(barisModifikasi(['  ', '', 42, null]), []);
});

test('T-13 Item 4: kolom hilang -> peringatan, kolom baru -> info', () => {
  const baris = barisKolomBerubah({
    hilang: ['tanggal'],
    baru: ['bulan'],
    peringatan: '1 kolom hilang dari jawaban sebelumnya: tanggal',
  });
  assert.equal(baris.length, 2);

  const hilang = baris.find((b) => b.jenis === 'kolom_hilang');
  assert.equal(hilang.level, 'peringatan');
  assert.match(hilang.teks, /1 kolom hilang/);
  assert.match(hilang.teks, /tanggal/);

  const baru = baris.find((b) => b.jenis === 'kolom_baru');
  assert.equal(baru.level, 'info');
  assert.match(baru.teks, /1 kolom baru muncul: bulan/);
});

test('T-13 Item 4: tanpa peringatan dari backend, teks disusun dari daftar hilang', () => {
  const baris = barisKolomBerubah({ hilang: ['hjakhir', 'tipe'], baru: [] });
  assert.equal(baris.length, 1);
  assert.equal(baris[0].level, 'peringatan');
  assert.match(baris[0].teks, /2 kolom hilang/);
  assert.match(baris[0].teks, /hjakhir, tipe/);
});

test('T-13 Item 4: kolom yang sama persis -> senyap (tanpa peringatan palsu)', () => {
  assert.deepEqual(barisKolomBerubah({ hilang: [], baru: [] }), []);
  assert.deepEqual(barisKolomBerubah(null), []);
  assert.deepEqual(barisKolomBerubah(undefined), []);
  assert.deepEqual(barisKolomBerubah('entah'), []);
});

test('T-13: barisTransparency menggabungkan Item 3 + Item 4 berurutan', () => {
  const baris = barisTransparency({
    gema_filter: '2025 · cabang semua',
    modifikasi_diterapkan: ['Filter ditambahkan: tahun = 2025'],
    kolom_berubah: { hilang: ['tanggal'], baru: [] },
  });
  assert.equal(baris.length, 2);
  assert.equal(baris[0].jenis, 'modifikasi');
  assert.equal(baris[1].jenis, 'kolom_hilang');
  assert.equal(adaTransparency({ kolom_berubah: { hilang: ['x'], baru: [] } }), true);
});

test('T-13: tanpa modifikasi/drift -> bar yang lama tetap senyap', () => {
  assert.equal(adaTransparency({ gema_filter: '2025 · cabang semua' }), false);
  assert.equal(adaTransparency(null), false);
  assert.equal(adaTransparency(undefined), false);
  assert.deepEqual(barisTransparency({ catatan_rumus: ['rumus'] }), []);
});
