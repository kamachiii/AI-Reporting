import test from 'node:test';
import assert from 'node:assert/strict';
import { filterQuestionTemplates, templateQuestionPreview } from '../src/utils/templateOptions.js';

test('template search matches titles and every question regardless of case, spacing or punctuation',()=>{
  const templates=[{id:1,name:'Revisi periode — tiga laporan (diedit)',questions:['Penjualan','Pembelian','Kunjungan servis 15.000 km']},{id:2,name:'Demo template token',questions:['Bandingkan 2024 dan 2025']}];
  for (const query of ['REVISI','  revisi    periode  ','revisi periode tiga laporan diedit','Revisi — periode','servis','15.000 km','revisi servis']) {
    assert.deepEqual(filterQuestionTemplates(templates,query).map(t=>t.id),[1]);
  }
  assert.deepEqual(filterQuestionTemplates(templates,'2025').map(t=>t.id),[2]);
  assert.deepEqual(filterQuestionTemplates(templates,'tidak ada'),[]);
  assert.deepEqual(filterQuestionTemplates(templates,'  '),templates);
  assert.deepEqual(filterQuestionTemplates(templates,'—'),templates);
  assert.equal(templates[0].questions.length,3);
});

test('template search includes the twentieth question and previews its original number',()=>{
  const template={name:'Laporan rutin',questions:Array.from({length:20},(_,i)=>i===19 ? 'Mekanik terbaik' : `Pertanyaan ${i+1}`)};
  assert.deepEqual(filterQuestionTemplates([template],'mekanik'),[template]);
  assert.deepEqual(templateQuestionPreview(template,'mekanik'),[{text:'Mekanik terbaik',index:19}]);
  assert.deepEqual(templateQuestionPreview(template,'laporan'),[{text:'Pertanyaan 1',index:0},{text:'Pertanyaan 2',index:1}]);
  assert.deepEqual(templateQuestionPreview(template,''),template.questions.slice(0,2).map((text,index)=>({text,index})));
});

test('template search handles legacy fields and unicode without merging ownership lists',()=>{
  assert.equal(filterQuestionTemplates([{name:'Café',questions:['Résumé bulanan']}],'cafe resume').length,1);
  assert.equal(filterQuestionTemplates([{name:'Lama'}],'lama').length,1);
  assert.deepEqual(templateQuestionPreview({name:'Lama'},''),[]);
  assert.deepEqual(filterQuestionTemplates([],'nama user lain'),[]);
});
import { bagiIsian, defaultTemplateSettings, templateError, createSubmissionGuard, moveTemplateQuestion, templateRunSummary, templatePeriodLabel, templateItemStatus } from '../src/utils/templateOptions.js';
test('new templates have no forced date or grain and independent state', () => {
  const a=defaultTemplateSettings(), b=defaultTemplateSettings();
  assert.deepEqual(a,{period:{kind:'question'},grain:'question',question_options:[]});
  a.question_options.push({grain:'day'}); assert.equal(b.question_options.length,0);
});
test('schema errors identify the invalid form field', () => {
  assert.equal(templateError([{loc:['body','settings','period','start'],type:'date_parsing',msg:'Invalid date'}]),'Tanggal mulai: Pilih tanggal yang sah.');
});
test('double click is blocked synchronously until execution is finished', () => {
  const guard=createSubmissionGuard();
  assert.equal(guard.enter(),true); assert.equal(guard.enter(),false);
  guard.leave(); assert.equal(guard.enter(),true);
});
test('moving questions keeps exceptions attached and does not mutate the saved draft', () => {
  const draft={id:2,name:'x',questions:['Penjualan\nper model','Servis','Pembelian'],settings:{period:{kind:'question'},grain:'month',question_options:[{}, {period:{kind:'custom',start:'2024-02-29',end:'2024-02-29'},grain:'day'},{}]}};
  const moved=moveTemplateQuestion(draft,1,-1);
  assert.deepEqual(moved.questions,['Servis','Penjualan\nper model','Pembelian']);
  assert.equal(moved.settings.question_options[0].grain,'day');
  assert.equal(moved.settings.question_options[0].period.start,'2024-02-29');
  assert.equal(moved.settings.grain,'month');
  assert.equal(draft.questions[0],'Penjualan\nper model');
  assert.deepEqual(moveTemplateQuestion(moved,0,1),draft);
});
test('question order bounds are stable and legacy missing options remain compatible', () => {
  const draft={questions:['A','B'],settings:{period:{kind:'question'}}};
  assert.equal(moveTemplateQuestion(draft,0,-1),draft);
  assert.equal(moveTemplateQuestion(draft,1,1),draft);
  assert.equal(moveTemplateQuestion(draft,0,2),draft);
  assert.deepEqual(moveTemplateQuestion(draft,0,1).settings.question_options,[{},{}]);
});
test('twenty questions keep text and exceptions while reordering the final step', () => {
  const draft={questions:Array.from({length:20},(_,i)=>`Q${i+1}\nmultiline`),settings:{...defaultTemplateSettings(),question_options:Array.from({length:20},(_,i)=>({grain:i===19 ? 'day' : 'question'}))}};
  const moved=moveTemplateQuestion(draft,19,-1);
  assert.equal(moved.questions.length,20);
  assert.equal(moved.questions[18],'Q20\nmultiline');
  assert.equal(moved.settings.question_options[18].grain,'day');
  assert.deepEqual(moveTemplateQuestion(moved,18,1),draft);
});
test('history never labels partial fanout completed and legacy unknown stays unknown', () => {
  const run={items:[{status:'completed',answer:{is_partial:true}},{status:'completed'},{status:'failed'}]};
  const summary=templateRunSummary(run);
  assert.equal(summary.label,'Hasil parsial');
  assert.equal(summary.completed,1);assert.equal(summary.partial,1);assert.equal(summary.failed,1);
  assert.equal(templateItemStatus({status:'completed',answer:{is_partial:'false'}}),'completed');
  assert.equal(templateItemStatus({status:'completed',answer:{failure:{code:'partial_result'}}}),'partial');
  assert.equal(templateRunSummary({id:1,name:'legacy'}).label,'Status belum tersedia');
});
test('history distinguishes pending, failed, clarification and fully completed', () => {
  for (const [status,label] of [['pending','Belum dijalankan'],['running','Diproses'],['failed','Gagal'],['clarification','Perlu klarifikasi'],['completed','Selesai']]) {
    assert.equal(templateRunSummary({items:[{status}]}).label,label);
  }
  assert.equal(templateRunSummary({items:[{status:'completed'},{status:'pending'}]}).label,'Belum selesai');
  const terhenti=templateRunSummary({items:[{status:'failed'},{status:'pending'}]});
  assert.equal(terhenti.label,'Terhenti setelah gagal');
  assert.equal(terhenti.category,'attention');
});
test('recurring period labels include duration and fixed choices retain identity', () => {
  assert.equal(templatePeriodLabel({kind:'relative',amount:2,unit:'month',complete:true}),'2 bulan lengkap terakhir');
  assert.equal(templatePeriodLabel({kind:'custom',start:'2024-01-01',end:'2024-02-29'}),'Tanggal tetap');
});

test('isian template dipisah dari teks agar tampil sebagai penanda', () => {
  assert.deepEqual(bagiIsian('Bandingkan {{tahun1}} vs {{tahun2}}.'), [
    { teks: 'Bandingkan ' }, { isian: 'tahun1' }, { teks: ' vs ' }, { isian: 'tahun2' }, { teks: '.' },
  ]);
  assert.deepEqual(bagiIsian('Tanpa isian'), [{ teks: 'Tanpa isian' }]);
});

import { pilihanPeriodeRun, kunciPeriodeRun, periodeLengkap, petunjukIsian, isianSah } from '../src/utils/templateOptions.js';

test('pilihan periode run: setelan template tampil lebih dulu, periode cepat tidak digandakan',()=>{
  const dariPertanyaan=pilihanPeriodeRun({kind:'question'});
  assert.deepEqual(dariPertanyaan.map(p=>p.label),['Sesuai pertanyaan','Bulan lalu','3 bulan terakhir','Tahun lalu']);
  const sudahBulanLalu=pilihanPeriodeRun({kind:'relative',amount:1,unit:'month',complete:true});
  assert.deepEqual(sudahBulanLalu.map(p=>p.kunci),['bulan_lalu','3_bulan','tahun_lalu']);
  const lain=pilihanPeriodeRun({kind:'6_months'});
  assert.equal(lain[0].label,'6 bulan');
  assert.equal(pilihanPeriodeRun({kind:'custom',start:'2024-01-01',end:'2024-02-01'}).some(p=>p.kunci==='asli'),false);
});

test('kunci periode run mengenali pilihan aktif, tanggal tetap, dan setelan template',()=>{
  const pilihan=pilihanPeriodeRun({kind:'question'});
  assert.equal(kunciPeriodeRun({kind:'question'},pilihan),'asli');
  assert.equal(kunciPeriodeRun({kind:'relative',amount:3,unit:'month',complete:true},pilihan),'3_bulan');
  assert.equal(kunciPeriodeRun({kind:'custom',start:'',end:''},pilihan),'tanggal');
});

test('tanggal tetap harus lengkap dan berurutan sebelum cakupan dihitung',()=>{
  assert.equal(periodeLengkap({kind:'question'}),true);
  assert.equal(periodeLengkap({kind:'custom',start:'2024-01-01',end:''}),false);
  assert.equal(periodeLengkap({kind:'custom',start:'2024-03-01',end:'2024-02-01'}),false);
  assert.equal(periodeLengkap({kind:'custom',start:'2024-01-01',end:'2024-02-01'}),true);
});

test('isian tahun harus 4 angka agar tidak ambigu, isian lain cukup terisi',()=>{
  assert.equal(petunjukIsian('tahun1').contoh,'2024');
  assert.equal(isianSah('tahun1','2025-1'),false);
  assert.equal(isianSah('tahun2',' 2025 '),true);
  assert.equal(isianSah('tahun1',''),false);
  assert.equal(isianSah('bulan1','Maret 2024'),true);
  assert.equal(isianSah('model','   '),false);
  assert.equal(isianSah('model','Avanza'),true);
});

test('judul cetak laporan aman sebagai nama berkas dan memuat cabang serta tanggal', async () => {
  const { namaBerkasLaporan } = await import('../src/utils/namaBerkasLaporan.js');
  assert.equal(namaBerkasLaporan({ nama: 'Demo: token / 2024', cabang: 'TST_02', tanggal: '2026-11-27T02:42:00Z' }), 'Laporan Demo token 2024 - TST_02 - 27 Nov 2026');
  assert.equal(namaBerkasLaporan({ nama: '  ', cabang: '', tanggal: 'bukan-tanggal' }), 'Laporan');
  assert.ok(!/[\\/:*?"<>|]/.test(namaBerkasLaporan({ nama: 'a\\b*c?"<>|', cabang: 'X' })));
  assert.ok(namaBerkasLaporan({ nama: 'x'.repeat(400) }).length <= 150);
});
