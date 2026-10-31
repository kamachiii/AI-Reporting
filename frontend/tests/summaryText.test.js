import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const source=fs.readFileSync(new URL('../src/components/User/AssistantAnswerCard.jsx',import.meta.url),'utf8');
const body=source.slice(source.indexOf('function bersihkanRingkasan('),source.indexOf('\n/**',source.indexOf('function bersihkanRingkasan(')));
const clean=vm.runInNewContext(body+';bersihkanRingkasan',{
  isKolomUang:label=>/selisih|omzet|nominal/i.test(label),
  parseAngkaLokal:value=>Number(value.replaceAll('.','').replace(',','.')),
  formatNominalSingkat:value=>'Rp '+new Intl.NumberFormat('id-ID').format(value),
});

test('audit annual summary: a year after Selisih is never invented Rupiah',()=>{
  const text='Selisih: 2025 lebih rendah 602 unit dibanding 2024 (sekitar 63% lebih sedikit).';
  assert.equal(clean(text),text);
});

test('free narrative numbers retain years, IDs, exact decimals and explicit units',()=>{
  for(const text of ['Tahun: 2025','Nomor: 001234567890123456','Margin: 0,1234567890123456789',
    'Total penjualan: 952 unit','Nominal: 123456789012345678.12345',
    'Rp 189.924.000.000,1234','Rp 310.578.000 hpunit'])assert.equal(clean(text),text);
});

test('only explicit currency abbreviations are expanded without changing their digits',()=>{
  assert.equal(clean('Rp 1,25 M; Rp 25 Jt; Rp 2 T'),'Rp 1,25 Miliar; Rp 25 Juta; Rp 2 Triliun');
});
