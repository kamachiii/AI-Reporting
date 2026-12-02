import test from 'node:test';
import assert from 'node:assert/strict';
import { isKolomKode, tampilSebagaiKode } from '../src/utils/kolomKode.js';

test('kolom kode dan nomor dikenali, kolom agregat tidak', () => {
  for (const col of ['kode_cabang', 'nomor', 'no_rangka', 'nomor_customer', 'id', 'NIK', 'no telp', 'nopol'])
    assert.equal(isKolomKode(col), true, col);
  for (const col of ['jumlah_nomor', 'total_id', 'omzet', 'nilai_faktur_servis_total', 'nilai_faktur', 'harga_no_diskon', 'unit', 'nominal', ''])
    assert.equal(isKolomKode(col), false, col);
});

test('string berawalan nol selalu teks, apa pun kolomnya', () => {
  assert.equal(tampilSebagaiKode('001234', 'apa_saja'), true);
  assert.equal(tampilSebagaiKode('0', 'nilai'), false);
});

test('nomor rangka panjang dan kode numerik tidak diberi pemisah ribuan', () => {
  assert.equal(tampilSebagaiKode('12345678901234567', 'no_rangka'), true);
  assert.equal(tampilSebagaiKode(20261, 'kode_cabang'), true);
});

test('besaran tetap angka: kind eksplisit, desimal, dan kolom non-kode', () => {
  assert.equal(tampilSebagaiKode(1500000, 'omzet'), false);
  assert.equal(tampilSebagaiKode('12.5', 'kode'), false);
  assert.equal(tampilSebagaiKode(10, 'nomor', 'quantity'), false);
  assert.equal(tampilSebagaiKode(10, 'kode', 'money'), false);
});
