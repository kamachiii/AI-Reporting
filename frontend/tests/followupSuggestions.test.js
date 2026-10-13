import test from 'node:test';
import assert from 'node:assert/strict';
import { buatRekomendasiPertanyaan } from '../src/utils/smartInsights.js';

const saleMeta = {
  tahun: { kind: 'dimension', period_unit: 'year' },
  nilai: { kind: 'money', label: 'Omzet Penjualan' },
};

test('follow-up hasil 2024/2025 tidak beralih ke tahun sekarang atau memilih hanya satu tahun', () => {
  const questions = buatRekomendasiPertanyaan('daftar model kendaraan dan periode keduanya',
    ['tahun', 'model', 'nilai'], [[2024,'A',10],[2025,'A',5]], '',
    { columnMetadata: saleMeta, resultScope: { domain:'penjualan',periods:['2024','2025'] } });
  assert.equal(questions.length, 3);
  for (const question of questions) {
    assert.match(question, /2024/);
    assert.match(question, /2025/);
    assert.doesNotMatch(question, /2026|pembelian/);
  }
});

test('periode kontrak tetap dipakai saat hasil kosong atau satu periode tidak mempunyai baris', () => {
  const questions = buatRekomendasiPertanyaan('perbulan', ['tahun','nilai'], [], '',
    { columnMetadata: saleMeta, resultScope: { domain:'penjualan',periods:['2023','2024'] } });
  assert.ok(questions.every(q => q.includes('2023') && q.includes('2024')));
});

test('saran tab pembelian memakai periode tab dan tidak menggantinya dengan penjualan', () => {
  const questions = buatRekomendasiPertanyaan('bandingkan penjualan 2024 vs pembelian 2023', [], [], '',
    { resultScope: { domain:'pembelian',periods:['2023'] } });
  assert.ok(questions.every(q => q.includes('pembelian') && q.includes('2023')));
  assert.ok(questions.every(q => !q.includes('2024') && !q.includes('penjualan')));
});

test('tanpa tahun dan seluruh periode tidak menambah filter kalender', () => {
  for (const scope of [{domain:'servis',periods:[]}, {domain:'servis',periods:[],all_periods:true}]) {
    const questions = buatRekomendasiPertanyaan('servis', ['tahun','unit'], [[2024,20]], '', { resultScope:scope });
    assert.ok(questions.every(q => !/20\d{2}|tahun sebelumnya|saat ini/.test(q)));
    assert.ok(questions.every(q => q.includes('servis')));
  }
});

test('rentang bulan tidak diperluas menjadi seluruh tahun', () => {
  const questions = buatRekomendasiPertanyaan('per model', [], [], '',
    { resultScope: {domain:'penjualan', periods:['2024'],month_window:[4,6]} });
  assert.ok(questions.every(q => q.includes('April sampai Juni 2024')));
});

test('riwayat lama dapat memakai kolom periode long/pivot dan metadata tanpa raw SQL', () => {
  const cases = [
    [['tahun','nilai'], [[2024,1],[2025,2]], saleMeta],
    [['nilai_2024','nilai_2025'], [[1,2]], {nilai_2024:{label:'Omzet Penjualan 2024'},nilai_2025:{label:'Omzet Penjualan 2025'}}],
  ];
  for (const [cols,rows,meta] of cases) {
    const questions=buatRekomendasiPertanyaan('per model',cols,rows,'(SQL tidak ditampilkan untuk role Anda)',{columnMetadata:meta});
    assert.ok(questions.every(q => q.includes('2024') && q.includes('2025')));
  }
});

test('angka pada identitas dan tahun saat ini bukan periode laporan', () => {
  const questions=buatRekomendasiPertanyaan('data servis', ['nomor'], [['WO-2026-001']], '');
  assert.ok(questions.every(q => !/20\d{2}/.test(q)));
});

test('metadata tab aktif mengalahkan domain lain pada pertanyaan induk riwayat lama', () => {
  const questions = buatRekomendasiPertanyaan('servis 2024 vs penjualan 2024', ['nilai'], [[10]], '',
    {columnMetadata:{nilai:{kind:'money',label:'Omzet Penjualan'}}});
  assert.ok(questions.every(q => q.includes('penjualan') && !q.includes('servis')));
});

test('penjelasan lintas domain mempertahankan periode masing-masing sumber', () => {
  const questions=buatRekomendasiPertanyaan('kenapa berbeda?',[],[],'',{
    resultScopes:[{domain:'penjualan',periods:['2024']},{domain:'servis',periods:['2023']}],
  });
  assert.equal(questions.length,2);
  assert.match(questions[0],/penjualan.*2024/);
  assert.doesNotMatch(questions[0],/2023/);
  assert.match(questions[1],/servis.*2023/);
  assert.doesNotMatch(questions[1],/2024/);
});
