import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { angkaID, nominalRingkas } from '../src/utils/formatAngka.js';
import { uangSingkat } from '../src/utils/formatBlok.js';
import { hitungSmartInsights } from '../src/utils/smartInsights.js';

// Review 3.10 (CR-H10/TD-14): satu formatter angka ringkas. Nilai yang sama punya bagian angka identik di blok,
// KPI, ringkasan otomatis, dan sumbu grafik; hanya gaya satuan yang mengikuti tempatnya.

const AKAR = join(dirname(fileURLToPath(import.meta.url)), '..', 'src');
const angkaSaja = (teks) => teks.replace(/^-?Rp /, '').replace(/ (jt|M|T|Juta|Miliar|Triliun|rb)$/, '');

test('nilai yang sama: angka identik di blok/KPI, ringkasan, dan sumbu', () => {
  for (const nilai of [109710881584, 2572447584, 1234567, 999995000, 2.5e12]) {
    const blok = uangSingkat(nilai);
    const ringkasan = hitungSmartInsights(['total_penjualan'], [[nilai]], {
      total_penjualan: { kind: 'money', aggregation: 'sum', additive: true },
    }).totalFormatted;
    const sumbu = nominalRingkas(nilai, { uang: true, ribuan: true });
    assert.equal(angkaSaja(ringkasan), angkaSaja(blok), `${nilai}: ${ringkasan} vs ${blok}`);
    // Sumbu memakai singkatan (ruang sempit), kartu memakai satuan panjang; angkanya tetap identik.
    assert.equal(angkaSaja(sumbu), angkaSaja(blok), `${nilai}: sumbu ${sumbu} vs blok ${blok}`);
  }
});

test('gaya satuan: pendek untuk blok/sumbu, panjang untuk kalimat', () => {
  assert.equal(nominalRingkas(109710881584, { uang: true }), 'Rp 109,71 M');
  assert.equal(nominalRingkas(109710881584, { uang: true, gaya: 'panjang' }), 'Rp 109,71 Miliar');
  assert.equal(nominalRingkas(2.5e12, { uang: true, gaya: 'panjang' }), 'Rp 2,5 Triliun');
  assert.equal(nominalRingkas(2500000, { uang: true }), 'Rp 2,5 jt');
});

test('satuan dipilih setelah pembulatan, tidak menghasilkan 1.000 jt', () => {
  assert.equal(nominalRingkas(999995000, { uang: true }), 'Rp 1 M');
  assert.equal(nominalRingkas(999994000, { uang: true }), 'Rp 999,99 jt');
  assert.equal(nominalRingkas(999999, { uang: true }), 'Rp 999.999');
  assert.equal(nominalRingkas(996000000, { uang: true }), 'Rp 996 jt');
  assert.equal(nominalRingkas(999, { ribuan: true }), '999');
  assert.equal(nominalRingkas(1500, { ribuan: true }), '1,5 rb');
});

test('minus selalu sebelum Rp, sama dengan sel tabel', () => {
  assert.equal(uangSingkat(-2500000), '-Rp 2,5 Juta');
  assert.equal(nominalRingkas(-950, { uang: true }), '-Rp 950');
  assert.equal(nominalRingkas(-1.2e9), '-1,2 M');
});

test('di bawah satu juta: uang bulat, angka lain maksimal 2 desimal, tanpa satuan', () => {
  assert.equal(nominalRingkas(950.6, { uang: true }), 'Rp 951');
  assert.equal(nominalRingkas(950.678), '950,68');
  assert.equal(nominalRingkas(null), '—');
  assert.equal(nominalRingkas('abc'), '—');
  assert.equal(angkaID(1234.5), '1.234,5');
});

test('tidak ada lagi rumus ringkas tersendiri di kartu jawaban, grafik blok, dan ringkasan', () => {
  // Review 4.4: pemformat kartu jawaban dipindah ke jawaban/formatJawaban.js (formatCompactAxis fungsi terakhir).
  const kartu = readFileSync(join(AKAR, 'components/User/jawaban/formatJawaban.js'), 'utf8');
  assert.ok(kartu.includes('function formatCompactAxis'));
  const sumbu = kartu.slice(kartu.indexOf('function formatCompactAxis'));
  assert.match(sumbu, /nominalRingkas\(/);
  assert.doesNotMatch(sumbu, /1_000_000/);
  const insight = readFileSync(join(AKAR, 'utils/smartInsights.js'), 'utf8');
  assert.doesNotMatch(insight, /toFixed\(2\)\.replace/);
  assert.match(readFileSync(join(AKAR, 'components/User/blok/GrafikBlok.jsx'), 'utf8'), /nominalRingkas\(/);
});

test('angkaPersis mempertahankan bilangan bulat panjang dan memakai teks pengganti untuk nilai kosong', async () => {
  const { angkaPersis, angkaKompak } = await import('../src/utils/formatAngka.js');
  assert.equal(angkaPersis('9007199254740993'), '9.007.199.254.740.993');
  assert.equal(angkaPersis(1234.6), '1.235');
  assert.equal(angkaPersis(null), '—');
  assert.equal(angkaPersis('abc', 'Belum tersedia'), 'Belum tersedia');
  assert.equal(angkaKompak(null), '0');
  assert.match(angkaKompak(1500000), /1,5/);
});
